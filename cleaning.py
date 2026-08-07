"""
Pipeline de limpeza de planilhas QC.

Cada regra é um dicionário configurável (nome, coluna, ação, parâmetros).
Para ligar/desligar ou ajustar: edite CLEANING_RULES abaixo.
"""

from __future__ import annotations

import logging
import os
import uuid
import zipfile
from collections import Counter
from copy import deepcopy
from datetime import date, datetime
from typing import Any, Callable

import pandas as pd

from columns import (
    ALERT_COLS_PROCESSING,
    COL_DIA_HORARIO_ANALISE,
    COL_KA,
    COL_TIPO_QC,
    COL_TRIGGER_CANCELAMENTO,
    COL_WORKFLOW_STATUS,
    EXPECTED_COLUMNS,
    EXCLUDED_DISPLAY_COLUMNS,
    REQUIRED_COLUMNS,
    SHEET_NAME,
)

logger = logging.getLogger(__name__)

# Reexporta para quem ainda importa destes nomes via cleaning
__all__ = [
    "SHEET_NAME",
    "EXPECTED_COLUMNS",
    "REQUIRED_COLUMNS",
    "clean_dataframe",
    "read_qc_spreadsheet",
    "validate_columns",
    "CleaningReport",
    "CLEANING_RULES",
]

# Valores válidos de Tipo de QC (chave = strip+lower; valor = rótulo canônico)
TIPO_QC_ACEITOS = {
    "qc-te": "QC-TE",
    "qc-acceptance": "QC-Acceptance",
}


def normalize_text(value: Any) -> str:
    """Normaliza texto para comparação: strip + lower. Vazio/NaN -> ''."""
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return ""
    if pd.isna(value):
        return ""
    return str(value).strip().lower()


def is_empty(value: Any) -> bool:
    return normalize_text(value) == ""


def _json_safe_value(value: Any) -> Any:
    """
    Converte valores pandas/numpy para tipos JSON/sessão-safe.
    Timestamp -> str ISO; NaT/NaN/NA -> None; escalares numpy -> Python nativo.
    """
    if value is None:
        return None
    # NaT, NA, NaN (pd.isna cobre Timestamp NaT e float nan)
    try:
        if pd.isna(value):
            return None
    except (ValueError, TypeError):
        pass
    if isinstance(value, pd.Timestamp):
        return value.isoformat(sep=" ", timespec="seconds")
    if isinstance(value, datetime):
        return value.isoformat(sep=" ", timespec="seconds")
    if isinstance(value, date):
        return value.isoformat()
    # numpy.int64 / numpy.float64 etc.
    if hasattr(value, "item") and not isinstance(value, (bytes, str)):
        try:
            return value.item()
        except (ValueError, AttributeError):
            pass
    return value


def _json_safe_records(records: list[dict]) -> list[dict]:
    """Sanitiza lista de dicts (ex.: processing_items) para serialização."""
    return [
        {key: _json_safe_value(val) for key, val in row.items()}
        for row in records
    ]


# Motivos amigáveis (rastreabilidade na UI) — mesmos critérios de remoção
REMOVAL_REASON_LABELS: dict[str, str] = {
    "Filtrar KA = TIM": "KA diferente de TIM",
    "Trigger Cancelamento (remove Cancelado/Cancelar)": "Trigger Cancelamento (Cancelado/Cancelar)",
    "Workflow status (remove vazios)": "Workflow status vazio",
    "Remover análises de hoje": "Análise de hoje",
    "Linhas removidas por Tipo de QC inválido": "Tipo de QC inválido",
}


def friendly_removal_reason(rule_name: str) -> str:
    return REMOVAL_REASON_LABELS.get(rule_name, rule_name)


# ---------------------------------------------------------------------------
# Relatório acumulado durante a limpeza
# ---------------------------------------------------------------------------

class CleaningReport:
    """Relatório gerado pelo pipeline — usado na tela de resultado."""

    def __init__(self, rows_in: int):
        self.rows_in = rows_in
        self.rows_out = 0
        # [{ "name": str, "removed": int, "details": str|None }]
        self.removals_by_rule: list[dict] = []
        # Linhas removidas com rastreabilidade (para Dados Excluídos / Restaurar)
        # [{ id, reason, restored, row: dict }]
        self.excluded_rows: list[dict] = []
        # Linhas em Processing (cópia para alerta; permanecem no DF limpo)
        # Pode conter Timestamp/NaT crus do pandas — to_dict() sanitiza.
        self.processing_items: list[dict] = []
        # { coluna: { valor_original_ou_norm: contagem } }
        self.unrecognized: dict[str, dict[str, int]] = {}
        # Contagem de cada variação de Tipo de QC mantida
        self.tipo_qc_counts: dict[str, int] = Counter()
        # Closed tratado como Completed, mas logado à parte
        self.workflow_closed_count: int = 0
        self.workflow_completed_count: int = 0

    def add_removal(self, name: str, removed: int, details: str | None = None) -> None:
        self.removals_by_rule.append(
            {"name": name, "removed": removed, "details": details}
        )

    def add_unrecognized(self, column: str, value: str, count: int = 1) -> None:
        bucket = self.unrecognized.setdefault(column, {})
        bucket[value] = bucket.get(value, 0) + count

    def add_excluded_rows(
        self,
        df: pd.DataFrame,
        mask: pd.Series,
        rule_name: str,
    ) -> None:
        """Persiste linhas removidas (não altera quais linhas são removidas)."""
        if mask is None or not bool(mask.any()):
            return
        reason = friendly_removal_reason(rule_name)
        display_cols = [c for c in EXCLUDED_DISPLAY_COLUMNS if c in df.columns]
        # Guarda o máximo possível da linha para restaurar com fidelidade
        subset = df.loc[mask]
        for _, series in subset.iterrows():
            full = {str(k): _json_safe_value(series.get(k)) for k in df.columns}
            display = {c: full.get(c) for c in display_cols}
            self.excluded_rows.append(
                {
                    "id": uuid.uuid4().hex[:12],
                    "reason": reason,
                    "rule_name": rule_name,
                    "restored": False,
                    "row": full,
                    "display": display,
                }
            )

    def to_dict(self) -> dict:
        """Dict só com tipos simples (str/int/bool/None) — seguro para flask.session."""
        excluded = []
        for item in self.excluded_rows:
            excluded.append(
                {
                    "id": item["id"],
                    "reason": item["reason"],
                    "rule_name": item.get("rule_name", item["reason"]),
                    "restored": bool(item.get("restored", False)),
                    "row": {
                        k: _json_safe_value(v) for k, v in (item.get("row") or {}).items()
                    },
                    "display": {
                        k: _json_safe_value(v)
                        for k, v in (item.get("display") or {}).items()
                    },
                }
            )
        restored_count = sum(1 for x in excluded if x["restored"])
        removed_active = sum(1 for x in excluded if not x["restored"])
        return {
            "rows_in": int(self.rows_in),
            "rows_out": int(self.rows_out),
            "total_removed": int(self.rows_in - self.rows_out),
            "removals_by_rule": self.removals_by_rule,
            "excluded_rows": excluded,
            "excluded_active_count": int(removed_active),
            "excluded_restored_count": int(restored_count),
            "excluded_total_count": int(len(excluded)),
            # Timestamp/NaT de "Dia/Horário da análise" viram str/None aqui
            "processing_items": _json_safe_records(self.processing_items),
            "unrecognized": self.unrecognized,
            "tipo_qc_counts": {k: int(v) for k, v in self.tipo_qc_counts.items()},
            "workflow_closed_count": int(self.workflow_closed_count),
            "workflow_completed_count": int(self.workflow_completed_count),
        }


# ---------------------------------------------------------------------------
# Handlers das regras (ação)
# Cada um recebe (df, rule, report) e devolve o DataFrame resultante.
# ---------------------------------------------------------------------------

def _action_keep_only(df: pd.DataFrame, rule: dict, report: CleaningReport) -> pd.DataFrame:
    """Mantém apenas linhas cujo valor (normalizado) está em rule['values']."""
    col = rule["column"]
    allowed = {normalize_text(v) for v in rule["values"]}
    mask = df[col].map(normalize_text).isin(allowed)
    removed_mask = ~mask
    report.add_excluded_rows(df, removed_mask, rule["name"])
    removed = int(removed_mask.sum())
    report.add_removal(rule["name"], removed)
    return df.loc[mask].copy()


def _action_trigger_cancelamento(
    df: pd.DataFrame, rule: dict, report: CleaningReport
) -> pd.DataFrame:
    """
    Trigger Cancelamento:
    - vazio → mantém
    - cancelado / cancelar → remove
    - qualquer outro valor não vazio → mantém (sem alerta de desconhecido)
    """
    col = rule["column"]
    remove_values = {normalize_text(v) for v in rule.get("remove_values", [])}

    norm = df[col].map(normalize_text)
    to_remove = norm.isin(remove_values)

    report.add_excluded_rows(df, to_remove, rule["name"])
    removed = int(to_remove.sum())
    report.add_removal(rule["name"], removed)
    return df.loc[~to_remove].copy()


def _action_workflow_status(
    df: pd.DataFrame, rule: dict, report: CleaningReport
) -> pd.DataFrame:
    """
    Workflow status:
    - vazio → remove
    - Processing → mantém no DF e copia para lista de alerta
    - Closed → mantém (igual Completed), mas loga contagem separada
    - Completed → mantém
    - outros → mantém (sem alerta de desconhecido)
    """
    col = rule["column"]
    norm = df[col].map(normalize_text)

    # Remove vazios
    empty_mask = norm == ""
    report.add_excluded_rows(df, empty_mask, rule["name"])
    removed_empty = int(empty_mask.sum())
    df = df.loc[~empty_mask].copy()
    norm = df[col].map(normalize_text)

    # Processing → alerta (não remove do resultado principal)
    processing_mask = norm == "processing"
    if processing_mask.any():
        cols_alerta = [c for c in ALERT_COLS_PROCESSING if c in df.columns]
        report.processing_items = df.loc[processing_mask, cols_alerta].to_dict(
            orient="records"
        )

    # Closed / Completed — contagens separadas
    report.workflow_closed_count = int((norm == "closed").sum())
    report.workflow_completed_count = int((norm == "completed").sum())

    report.add_removal(
        rule["name"],
        removed_empty,
        details=(
            f"Closed mantidos (log): {report.workflow_closed_count}; "
            f"Completed: {report.workflow_completed_count}; "
            f"Processing em alerta: {len(report.processing_items)}"
        ),
    )
    return df


def _action_remove_today(
    df: pd.DataFrame, rule: dict, report: CleaningReport
) -> pd.DataFrame:
    """Remove linhas cuja data (parte date) é igual à data de hoje."""
    col = rule["column"]
    today = date.today()

    parsed = pd.to_datetime(df[col], errors="coerce", dayfirst=True)
    # Compara só a data (ignora horário)
    is_today = parsed.dt.date == today
    # NaT não é "hoje" → mantém (não remove por data inválida aqui)
    is_today = is_today.fillna(False)

    report.add_excluded_rows(df, is_today, rule["name"])
    removed = int(is_today.sum())
    report.add_removal(rule["name"], removed, details=f"Data de referência: {today.isoformat()}")
    return df.loc[~is_today].copy()


def _action_tipo_qc(df: pd.DataFrame, rule: dict, report: CleaningReport) -> pd.DataFrame:
    """
    Tipo de QC (filtro obrigatório no DF final):
    - Mantém apenas QC-TE e QC-Acceptance (após strip + lower: qc-te, qc-acceptance)
    - Acceptance (sem prefixo), QA, QC-EHS, QC_TE, vazios e typos → exclui
    - Conta só no relatório de limpeza; sem alerta de desconhecido
    """
    col = rule["column"]
    mapping: dict[str, str] = rule.get("accepted_map", TIPO_QC_ACEITOS)

    norm = df[col].map(normalize_text)
    keep_mask = norm.isin(mapping.keys())

    # Conta variações mantidas (rótulo canônico)
    kept_labels = norm[keep_mask].map(mapping)
    report.tipo_qc_counts = Counter(kept_labels.tolist())

    removed_mask = ~keep_mask
    report.add_excluded_rows(df, removed_mask, rule["name"])
    removed = int(removed_mask.sum())
    details = ", ".join(f"{k}: {v}" for k, v in sorted(report.tipo_qc_counts.items()))
    report.add_removal(
        rule["name"],
        removed,
        details=f"Mantidos — {details}" if details else "Nenhum Tipo de QC mantido",
    )
    return df.loc[keep_mask].copy()


# Registro de ações disponíveis (fácil de estender)
ACTIONS: dict[str, Callable[[pd.DataFrame, dict, CleaningReport], pd.DataFrame]] = {
    "keep_only": _action_keep_only,
    "trigger_cancelamento": _action_trigger_cancelamento,
    "workflow_status": _action_workflow_status,
    "remove_today": _action_remove_today,
    "tipo_qc": _action_tipo_qc,
}


# ---------------------------------------------------------------------------
# Lista de regras configuráveis
# Ajuste enabled / values / remove_values aqui conforme validação do negócio.
# ---------------------------------------------------------------------------

CLEANING_RULES: list[dict] = [
    {
        "name": "Filtrar KA = TIM",
        "column": COL_KA,
        "enabled": True,
        "action": "keep_only",
        "values": ["TIM"],
    },
    {
        "name": "Trigger Cancelamento (remove Cancelado/Cancelar)",
        "column": COL_TRIGGER_CANCELAMENTO,
        "enabled": True,
        "action": "trigger_cancelamento",
        # Sinônimos de cancelamento — facilmente ajustáveis
        "remove_values": ["Cancelado", "Cancelar"],
    },
    {
        "name": "Workflow status (remove vazios)",
        "column": COL_WORKFLOW_STATUS,
        "enabled": True,
        "action": "workflow_status",
    },
    {
        "name": "Remover análises de hoje",
        "column": COL_DIA_HORARIO_ANALISE,
        "enabled": True,
        "action": "remove_today",
    },
    {
        "name": "Linhas removidas por Tipo de QC inválido",
        "column": COL_TIPO_QC,
        "enabled": True,
        "action": "tipo_qc",
        "accepted_map": deepcopy(TIPO_QC_ACEITOS),
    },
]


# ---------------------------------------------------------------------------
# API pública
# ---------------------------------------------------------------------------

def validate_columns(df: pd.DataFrame) -> list[str]:
    """Retorna lista de colunas esperadas que estão faltando."""
    return [c for c in REQUIRED_COLUMNS if c not in df.columns]


def log_dataframe_columns(df: pd.DataFrame, sheet_name: str) -> None:
    """Loga cada coluna com repr() para detectar espaços/acentos invisíveis."""
    logger.info(
        "Aba carregada: %s | total de colunas: %s",
        repr(sheet_name),
        len(df.columns),
    )
    for i, col in enumerate(df.columns):
        logger.info("  col[%s] = %s", i, repr(col))


def _list_sheet_names(path: str) -> list[str]:
    """Lista abas do .xlsx sem alterar o fluxo de leitura principal."""
    try:
        with pd.ExcelFile(path, engine="openpyxl") as xl:
            return list(xl.sheet_names)
    except Exception:  # noqa: BLE001
        return []


def format_missing_columns_error(
    missing: list[str],
    found_columns: list[Any],
) -> str:
    """
    Monta mensagem de diagnóstico para colunas ausentes.
    Não altera quais colunas são obrigatórias — só o texto do erro.
    """
    expected = len(REQUIRED_COLUMNS)
    found = len(found_columns)
    lines: list[str] = []

    # Cabeçalho muito diferente do modelo
    if len(missing) >= max(3, expected // 2):
        lines.append(
            "A planilha não corresponde ao modelo esperado "
            "(cabeçalho diferente do padrão)."
        )
        lines.append(
            f"Colunas encontradas: {found}. Colunas esperadas: {expected}."
        )
        lines.append("Colunas obrigatórias não encontradas:")
        for col in missing:
            lines.append(f'• Coluna "{col}" não encontrada.')
    else:
        for col in missing:
            lines.append(f'Coluna "{col}" não encontrada.')
        lines.append(
            f"Colunas encontradas: {found}. Colunas esperadas: {expected}."
        )

    return "\n".join(lines)


def diagnose_spreadsheet_open_error(path: str, exc: BaseException) -> str:
    """
    Converte exceções de abertura/leitura em mensagens amigáveis.
    Não muda regras de negócio — apenas diagnóstico.
    """
    msg = str(exc) or exc.__class__.__name__
    msg_l = msg.lower()

    if isinstance(exc, zipfile.BadZipFile) or "not a zip" in msg_l or "bad zip" in msg_l:
        return (
            "Arquivo corrompido ou inválido. "
            "Envie novamente um .xlsx gerado pelo Excel/DataLink."
        )

    if "password" in msg_l or "encrypted" in msg_l or "protect" in msg_l:
        return (
            "Planilha protegida ou criptografada. "
            "Remova a proteção e envie o arquivo novamente."
        )

    # Aba inexistente — pandas/openpyxl costuma levantar ValueError
    if (
        isinstance(exc, ValueError)
        or "worksheet" in msg_l
        or "sheet" in msg_l
        or SHEET_NAME.lower() in msg_l
    ):
        sheets = _list_sheet_names(path)
        base = (
            f'Aba "{SHEET_NAME}" não encontrada no arquivo. '
            "A planilha não corresponde ao modelo esperado."
        )
        if sheets:
            listed = ", ".join(repr(s) for s in sheets)
            return f"{base} Abas encontradas ({len(sheets)}): {listed}."
        return base

    return (
        "Não foi possível ler o arquivo. "
        "Verifique se é um .xlsx válido e não está corrompido."
    )


def read_qc_spreadsheet(path: str) -> pd.DataFrame:
    """
    Lê a aba 'BRQC Analises' do .xlsx.
    Levanta ValueError com mensagem clara se a aba ou colunas faltarem.
    Não renomeia nem normaliza cabeçalhos — usa os nomes crus do pandas.
    """
    if not path or not os.path.isfile(path):
        raise ValueError("Arquivo inválido: caminho não encontrado.")

    size = os.path.getsize(path)
    if size == 0:
        raise ValueError(
            "Arquivo vazio. Envie uma planilha .xlsx com dados."
        )

    try:
        df = pd.read_excel(path, sheet_name=SHEET_NAME, engine="openpyxl")
    except zipfile.BadZipFile as exc:
        raise ValueError(diagnose_spreadsheet_open_error(path, exc)) from exc
    except ValueError as exc:
        raise ValueError(diagnose_spreadsheet_open_error(path, exc)) from exc
    except Exception as exc:  # noqa: BLE001
        raise ValueError(diagnose_spreadsheet_open_error(path, exc)) from exc

    # Diagnóstico: nomes exatamente como o pandas leu (sem strip/lower/rename)
    log_dataframe_columns(df, SHEET_NAME)

    if df.shape[1] == 0:
        raise ValueError(
            f'A aba "{SHEET_NAME}" não possui colunas. '
            "Cabeçalho diferente do padrão ou planilha sem dados."
        )

    if len(df) == 0:
        raise ValueError(
            f'A aba "{SHEET_NAME}" está sem dados '
            "(nenhuma linha de análise encontrada)."
        )

    missing = validate_columns(df)
    if missing:
        raise ValueError(
            format_missing_columns_error(missing, list(df.columns))
        )
    return df


def clean_dataframe(
    df: pd.DataFrame,
    rules: list[dict] | None = None,
) -> tuple[pd.DataFrame, CleaningReport]:
    """
    Aplica o pipeline de limpeza.

    Retorna:
        df_limpo: DataFrame após todas as regras habilitadas
        report: CleaningReport com remoções, alertas e valores não reconhecidos
    """
    if rules is None:
        rules = CLEANING_RULES

    working = df.copy()
    report = CleaningReport(rows_in=len(working))

    for rule in rules:
        if not rule.get("enabled", True):
            continue

        action_name = rule["action"]
        handler = ACTIONS.get(action_name)
        if handler is None:
            raise ValueError(f"Ação de limpeza desconhecida: {action_name}")

        # Garante que a coluna existe (já validado na leitura, mas defensivo)
        col = rule.get("column")
        if col and col not in working.columns:
            raise ValueError(
                f'Coluna "{col}" não encontrada. '
                f'(Necessária para a regra "{rule["name"]}".)'
            )

        working = handler(working, rule, report)

    report.rows_out = len(working)
    return working.reset_index(drop=True), report
