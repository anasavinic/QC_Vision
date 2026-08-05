"""
QC Vision — aplicação Flask para limpeza e validação de planilhas de QC.
"""

import logging
import os
import uuid
from datetime import timedelta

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
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import check_password_hash
from werkzeug.utils import secure_filename

from cleaning import clean_dataframe, read_qc_spreadsheet
from validation import build_result_payload, prepare_for_excel, validate_and_enrich

# ---------------------------------------------------------------------------
# Configuração da aplicação
# ---------------------------------------------------------------------------

basedir = os.path.abspath(os.path.dirname(__file__))

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "dev-secret-altere-em-producao")
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///" + os.path.join(basedir, "database.db")
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.config["UPLOAD_FOLDER"] = os.path.join(basedir, "uploads")
app.config["MAX_CONTENT_LENGTH"] = 32 * 1024 * 1024  # 32 MB
app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(hours=8)

os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)

# Log de diagnóstico de colunas (repr) no console quando a planilha é lida
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)

db = SQLAlchemy(app)
login_manager = LoginManager(app)
login_manager.login_view = "login"
login_manager.login_message = "Faça login para continuar."
login_manager.login_message_category = "warning"

ALLOWED_EXTENSIONS = {"xlsx"}


# ---------------------------------------------------------------------------
# Modelo de usuário
# ---------------------------------------------------------------------------

class User(UserMixin, db.Model):
    """Usuário do sistema (autenticação simples)."""

    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)

    def check_password(self, password: str) -> bool:
        return check_password_hash(self.password_hash, password)


@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))


def _allowed_file(filename: str) -> bool:
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def _user_upload_dir() -> str:
    """Pasta temporária por usuário para arquivos processados."""
    folder = os.path.join(app.config["UPLOAD_FOLDER"], f"user_{current_user.id}")
    os.makedirs(folder, exist_ok=True)
    return folder


# ---------------------------------------------------------------------------
# Rotas de autenticação
# ---------------------------------------------------------------------------

@app.route("/")
def index():
    if current_user.is_authenticated:
        return redirect(url_for("home"))
    return redirect(url_for("login"))


@app.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("home"))

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")

        user = User.query.filter_by(username=username).first()
        if user and user.check_password(password):
            login_user(user, remember=True)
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


@app.route("/dashboard")
@login_required
def dashboard():
    """
    Etapa 3 (placeholder). Só libera se o Quality Gate passou.
    Gráficos serão implementados na próxima tarefa.
    """
    if not session.get("validation_ok"):
        flash(
            "A planilha ainda não foi validada. Corrija os dados no DataLink "
            "e faça um novo upload.",
            "warning",
        )
        return redirect(url_for("result") if session.get("report") else url_for("home"))

    # Placeholder — dashboard real vem na próxima etapa
    return render_template("dashboard_placeholder.html")


# ---------------------------------------------------------------------------
# Inicialização do banco
# ---------------------------------------------------------------------------

with app.app_context():
    db.create_all()


if __name__ == "__main__":
    app.run(debug=True)
