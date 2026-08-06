"""
QC Vision — aplicação Flask para limpeza e validação de planilhas de QC.
"""

import logging
import os
import uuid
from datetime import timedelta

import pandas as pd
from flask import (
    Flask,
    flash,
    redirect,
    render_template,
    request,
    send_file,
    session,
    url_for,
)
from flask_login import (
    LoginManager,
    UserMixin,
    current_user,
    login_required,
    login_user,
    logout_user,
)
from werkzeug.utils import secure_filename

from cleaning import clean_dataframe, read_qc_spreadsheet
from dashboard_charts import build_analistas_charts, build_sites_charts
from dashboard_metrics import (
    apply_filters,
    distribuicao_atividades,
    distribuicao_templates,
    filter_options,
    log_dataframe_columns_for_dashboard,
    metrics_by_site,
    metrics_detalhadas_analistas,
    round_metrics_records,
    top_analistas_por_itens,
    top_sites_por_analises,
)
from validation import (
    build_result_payload,
    convert_tempo_column,
    prepare_for_excel,
    validate_and_enrich,
)

# ---------------------------------------------------------------------------
# Configuração da aplicação
# ---------------------------------------------------------------------------

basedir = os.path.abspath(os.path.dirname(__file__))

FLASK_ENV = os.environ.get("FLASK_ENV", "production").strip().lower()
LOG_LEVEL_NAME = os.environ.get("LOG_LEVEL", "INFO").upper()
LOG_LEVEL = getattr(logging, LOG_LEVEL_NAME, logging.INFO)

logging.basicConfig(
    level=LOG_LEVEL,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("qc_vision")

secret_key = os.environ.get("SECRET_KEY", "").strip()
if not secret_key:
    if FLASK_ENV in {"development", "dev"}:
        secret_key = "dev-secret-apenas-local"
        logger.warning("SECRET_KEY ausente — usando valor de desenvolvimento.")
    else:
        raise RuntimeError(
            "SECRET_KEY não definida. Configure a variável de ambiente SECRET_KEY."
        )

upload_folder = os.environ.get(
    "UPLOAD_FOLDER", os.path.join(basedir, "uploads")
)
upload_folder = os.path.abspath(upload_folder)
os.makedirs(upload_folder, exist_ok=True)

max_upload_mb = int(os.environ.get("MAX_UPLOAD_MB", "32"))

# Credenciais de login (sem banco de dados)
AUTH_USERNAME = os.environ.get("QC_USERNAME", "admin").strip() or "admin"
AUTH_PASSWORD = os.environ.get("QC_PASSWORD", "QCVision2026!")

app = Flask(__name__)
app.config["SECRET_KEY"] = secret_key
app.config["UPLOAD_FOLDER"] = upload_folder
app.config["MAX_CONTENT_LENGTH"] = max_upload_mb * 1024 * 1024
app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(hours=8)

logger.info(
    "QC Vision iniciado | FLASK_ENV=%s | UPLOAD_FOLDER=%s | auth=env(QC_USERNAME)",
    FLASK_ENV,
    upload_folder,
)

login_manager = LoginManager(app)
login_manager.login_view = "login"
login_manager.login_message = "Faça login para continuar."
login_manager.login_message_category = "warning"

ALLOWED_EXTENSIONS = {"xlsx"}


# ---------------------------------------------------------------------------
# Usuário em memória (Flask-Login) — credenciais via env
# ---------------------------------------------------------------------------

class User(UserMixin):
    """Usuário autenticado via QC_USERNAME / QC_PASSWORD."""

    def __init__(self, username: str):
        self.id = username
        self.username = username


@login_manager.user_loader
def load_user(user_id):
    if user_id == AUTH_USERNAME:
        return User(AUTH_USERNAME)
    return None


def _credentials_ok(username: str, password: str) -> bool:
    return username == AUTH_USERNAME and password == AUTH_PASSWORD


def _allowed_file(filename: str) -> bool:
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def _user_upload_dir() -> str:
    """Pasta temporária por usuário para arquivos processados."""
    folder = os.path.join(app.config["UPLOAD_FOLDER"], f"user_{current_user.id}")
    os.makedirs(folder, exist_ok=True)
    return folder


def _dashboard_gate_ok() -> bool:
    return bool(session.get("validation_ok"))


def _load_approved_dataframe() -> pd.DataFrame | None:
    """
    Carrega o DataFrame final aprovado pela etapa 2 (planilha limpa em sessão).
    Reaplica apenas a conversão Tempo → Tempo_td (já feita na validação).
    Não executa limpeza nem quality gate novamente.
    """
    path = session.get("clean_file")
    if not path or not os.path.isfile(path):
        return None
    df = pd.read_excel(path, engine="openpyxl")
    df = convert_tempo_column(df)
    log_dataframe_columns_for_dashboard(df)
    return df


def _read_dashboard_filters() -> dict[str, str]:
    return {
        "analista": request.args.get("analista", "").strip(),
        "tipo_qc": request.args.get("tipo_qc", "").strip(),
        "template": request.args.get("template", "").strip(),
        "atividade": request.args.get("atividade", "").strip(),
    }


# ---------------------------------------------------------------------------
# Rotas de autenticação
# ---------------------------------------------------------------------------

@app.route("/")
def index():
    if current_user.is_authenticated:
        return redirect(url_for("home"))
    return redirect(url_for("login"))


@app.route("/health")
def health():
    """Healthcheck para Railway / orquestradores (sem autenticação)."""
    return {"status": "ok", "service": "qc-vision"}, 200


@app.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("home"))

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")

        if _credentials_ok(username, password):
            login_user(User(username), remember=True)
            next_page = request.args.get("next")
            return redirect(next_page or url_for("home"))

        flash("Usuário ou senha inválidos.", "danger")

    return render_template("login.html")


@app.route("/logout")
@login_required
def logout():
    logout_user()
    flash("Você saiu do sistema.", "info")
    return redirect(url_for("login"))


# ---------------------------------------------------------------------------
# Etapa 1: Upload  →  Etapa 2: Limpeza + Validação (Quality Gate)
# ---------------------------------------------------------------------------

@app.route("/home")
@login_required
def home():
    """Upload da planilha .xlsx."""
    return render_template("home.html")


@app.route("/upload", methods=["POST"])
@login_required
def upload():
    """Importa, limpa, valida e exibe o Quality Gate."""
    file = request.files.get("file")
    if not file or not file.filename:
        flash("Selecione um arquivo .xlsx.", "warning")
        return redirect(url_for("home"))

    if not _allowed_file(file.filename):
        flash("Formato inválido. Envie um arquivo .xlsx.", "danger")
        return redirect(url_for("home"))

    original = secure_filename(file.filename)
    token = uuid.uuid4().hex[:12]
    upload_dir = _user_upload_dir()
    raw_path = os.path.join(upload_dir, f"raw_{token}_{original}")
    file.save(raw_path)

    try:
        df = read_qc_spreadsheet(raw_path)
        df_clean, cleaning_report = clean_dataframe(df)
        df_ready, validation = validate_and_enrich(df_clean, cleaning_report)
    except ValueError as exc:
        flash(str(exc), "danger")
        return redirect(url_for("home"))
    except Exception as exc:  # noqa: BLE001
        flash(f"Falha ao processar a planilha: {exc}", "danger")
        return redirect(url_for("home"))

    # Persiste planilha limpa/corrigida (sem colunas internas)
    clean_path = os.path.join(upload_dir, f"limpo_{token}.xlsx")
    prepare_for_excel(df_ready).to_excel(clean_path, index=False, engine="openpyxl")

    report_data = build_result_payload(cleaning_report, validation)

    # Sessão: apenas dados simples (str / bool / dict JSON-safe)
    session["clean_file"] = clean_path
    session["report"] = report_data
    session["validation_ok"] = bool(validation.is_valid)

    return render_template(
        "result.html",
        report=report_data,
        has_download=os.path.isfile(clean_path),
        validation_ok=validation.is_valid,
    )


@app.route("/result")
@login_required
def result():
    """Recarrega a tela de validação do último processamento."""
    report = session.get("report")
    if not report:
        flash("Nenhum processamento encontrado. Envie uma planilha.", "warning")
        return redirect(url_for("home"))

    validation_ok = bool(session.get("validation_ok", False))
    has_download = bool(session.get("clean_file")) and os.path.isfile(
        session.get("clean_file", "")
    )
    return render_template(
        "result.html",
        report=report,
        has_download=has_download,
        validation_ok=validation_ok,
    )


@app.route("/download")
@login_required
def download():
    """Baixa a planilha limpa do último processamento."""
    path = session.get("clean_file")
    if not path or not os.path.isfile(path):
        flash("Arquivo limpo não encontrado. Processe novamente.", "warning")
        return redirect(url_for("home"))

    return send_file(
        path,
        as_attachment=True,
        download_name="planilha_qc_limpa.xlsx",
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


# ---------------------------------------------------------------------------
# Etapa 3: Dashboards (somente após Quality Gate aprovado)
# ---------------------------------------------------------------------------

@app.route("/dashboard")
@login_required
def dashboard():
    """Hub das dashboards — liberado só com planilha validada."""
    if not _dashboard_gate_ok():
        flash(
            "A planilha ainda não foi validada. Corrija os dados no DataLink "
            "e faça um novo upload.",
            "warning",
        )
        return redirect(url_for("result") if session.get("report") else url_for("home"))

    df = _load_approved_dataframe()
    if df is None:
        flash("Arquivo validado não encontrado. Processe a planilha novamente.", "warning")
        return redirect(url_for("home"))

    return render_template(
        "dashboard.html",
        rows_total=len(df),
    )


@app.route("/dashboard/analistas")
@login_required
def dashboard_analistas():
    """Dashboard 1 — Performance dos analistas BRQC."""
    if not _dashboard_gate_ok():
        flash("A planilha ainda não foi validada.", "warning")
        return redirect(url_for("home"))

    df = _load_approved_dataframe()
    if df is None:
        flash("Arquivo validado não encontrado. Processe a planilha novamente.", "warning")
        return redirect(url_for("home"))

    filters = _read_dashboard_filters()
    options = filter_options(df)
    filtered = apply_filters(df, filters)

    ranking_df = top_analistas_por_itens(filtered, n=10)
    detalhado_df = metrics_detalhadas_analistas(filtered)
    templates_df = distribuicao_templates(filtered)
    atividades_df = distribuicao_atividades(filtered)

    charts = build_analistas_charts(
        {
            "ranking_df": ranking_df,
            "templates_df": templates_df,
            "atividades_df": atividades_df,
        }
    )

    return render_template(
        "dashboard_analistas.html",
        filters=filters,
        options=options,
        rows_total=len(df),
        rows_filtered=len(filtered),
        ranking=round_metrics_records(ranking_df),
        detalhado=round_metrics_records(detalhado_df),
        templates=round_metrics_records(templates_df, float_cols=[]),
        atividades=round_metrics_records(atividades_df, float_cols=[]),
        charts=charts,
    )


@app.route("/dashboard/sites")
@login_required
def dashboard_sites():
    """Dashboard 2 — Análise por Site ID."""
    if not _dashboard_gate_ok():
        flash("A planilha ainda não foi validada.", "warning")
        return redirect(url_for("home"))

    df = _load_approved_dataframe()
    if df is None:
        flash("Arquivo validado não encontrado. Processe a planilha novamente.", "warning")
        return redirect(url_for("home"))

    filters = _read_dashboard_filters()
    options = filter_options(df)
    filtered = apply_filters(df, filters)

    sites_df = metrics_by_site(filtered)
    top_sites_df = top_sites_por_analises(filtered, n=10)
    charts = build_sites_charts({"top_sites_df": top_sites_df})

    return render_template(
        "dashboard_sites.html",
        filters=filters,
        options=options,
        rows_total=len(df),
        rows_filtered=len(filtered),
        sites=round_metrics_records(sites_df, float_cols=[]),
        top_sites=round_metrics_records(top_sites_df, float_cols=[]),
        charts=charts,
    )


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5000"))
    debug = FLASK_ENV in {"development", "dev"}
    logger.info("Modo desenvolvimento Flask embutido | host=0.0.0.0 port=%s debug=%s", port, debug)
    app.run(host="0.0.0.0", port=port, debug=debug)
