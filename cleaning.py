"""
Pipeline de limpeza de planilhas QC.

Cada regra é um dicionário configurável (nome, coluna, ação, parâmetros).
Para ligar/desligar ou ajustar: edite CLEANING_RULES abaixo.
"""

from __future__ import annotations

import logging
from collections import Counter
from copy import deepcopy
from datetime import date, datetime
from typing import Any, Callable

import pandas as pd

from columns import (
    COL_ANALISTA_BRQC,
    COL_DIA_HORARIO_ANALISE,
    COL_KA,
    COL_STATUS_ANALISE,
    COL_TIPO_QC,
    COL_TRIGGER_CANCELAMENTO,
    COL_WORKFLOW_STATUS,
    EXPECTED_COLUMNS,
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

# Sinônimos de Tipo de QC que entram no resultado final
# (chave normalizada -> rótulo canônico no relatório)
TIPO_QC_ACEITOS = {
    "qc-te": "QC-TE",
    "qc-acceptance": "QC-Acceptance",
    "acceptance": "Acceptance",  # equivalente a QC-Acceptance, contado à parte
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

    def to_dict(self) -> dict:
        """Dict só com tipos simples (str/int/bool/None) — seguro para flask.session."""
        return {
            "rows_in": int(self.rows_in),
            "rows_out": int(self.rows_out),
            "total_removed": int(self.rows_in - self.rows_out),
            "removals_by_rule": self.removals_by_rule,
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
    removed = int((~mask).sum())
    report.add_removal(rule["name"], removed)
    return df.loc[mask].copy()


def _action_trigger_cancelamento(
    df: pd.DataFrame, rule: dict, report: CleaningReport
) -> pd.DataFrame:
    """
    Trigger Cancelamento:
    - vazio → mantém
    - cancelado / cancelar → remove
    - qualquer outro valor → mantém e registra em 'não reconhecidos'
    """
    col = rule["column"]
    remove_values = {normalize_text(v) for v in rule.get("remove_values", [])}

    norm = df[col].map(normalize_text)
    to_remove = norm.isin(remove_values)

    # Valores não vazios e não reconhecidos (não estão na lista de remoção)
    unrecognized_mask = (~to_remove) & (norm != "")
    if unrecognized_mask.any():
        # Conta pelo texto original (strip) para facilitar revisão
        originals = df.loc[unrecognized_mask, col].map(
            lambda v: "" if pd.isna(v) else str(v).strip()
        )
        for val, cnt in originals.value_counts().items():
            report.add_unrecognized(col, val if val else "(vazio após strip)", int(cnt))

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
    - outros → mantém e registra em 'não reconhecidos' (para revisão)
    """
    col = rule["column"]
    norm = df[col].map(normalize_text)

    # Remove vazios
    empty_mask = norm == ""
    removed_empty = int(empty_mask.sum())
    df = df.loc[~empty_mask].copy()
    norm = df[col].map(normalize_text)

    # Processing → alerta (não remove do resultado principal)
    processing_mask = norm == "processing"
    if processing_mask.any():
        cols_alerta = [
            c
            for c in (
                COL_KA,
                COL_TRIGGER_CANCELAMENTO,
                COL_WORKFLOW_STATUS,
                COL_TIPO_QC,
                COL_DIA_HORARIO_ANALISE,
                COL_STATUS_ANALISE,
                COL_ANALISTA_BRQC,
            )
            if c in df.columns
        ]
        report.processing_items = df.loc[processing_mask, cols_alerta].to_dict(
            orient="records"
        )

    # Closed / Completed — contagens separadas
    report.workflow_closed_count = int((norm == "closed").sum())
    report.workflow_completed_count = int((norm == "completed").sum())

    # Valores fora do conjunto conhecido → logar (não remover por enquanto)
    known = {"processing", "closed", "completed"}
    other_mask = ~norm.isin(known)
    if other_mask.any():
        originals = df.loc[other_mask, col].map(
            lambda v: "" if pd.isna(v) else str(v).strip()
        )
        for val, cnt in originals.value_counts().items():
            report.add_unrecognized(col, val, int(cnt))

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

    removed = int(is_today.sum())
    report.add_removal(rule["name"], removed, details=f"Data de referência: {today.isoformat()}")
    return df.loc[~is_today].copy()


def _action_tipo_qc(df: pd.DataFrame, rule: dict, report: CleaningReport) -> pd.DataFrame:
    """
    Tipo de QC:
    - Mantém QC-TE, QC-Acceptance e Acceptance (contado cada um à parte)
    - Qualquer outro valor → remove e registra em 'não reconhecidos'
    """
    col = rule["column"]
    mapping: dict[str, str] = rule.get("accepted_map", TIPO_QC_ACEITOS)

    norm = df[col].map(normalize_text)
    keep_mask = norm.isin(mapping.keys())

    # Conta variações mantidas (rótulo canônico)
    kept_labels = norm[keep_mask].map(mapping)
    report.tipo_qc_counts = Counter(kept_labels.tolist())

    # Outros → unrecognized + remoção
    drop_mask = ~keep_mask
    if drop_mask.any():
        originals = df.loc[drop_mask, col].map(
            lambda v: "(vazio)" if is_empty(v) else str(v).strip()
        )
        for val, cnt in originals.value_counts().items():
            report.add_unrecognized(col, val, int(cnt))

    removed = int(drop_mask.sum())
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
        "name": "Filtrar Tipo de QC",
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


def read_qc_spreadsheet(path: str) -> pd.DataFrame:
    """
    Lê a aba 'BRQC Analises' do .xlsx.
    Levanta ValueError com mensagem clara se a aba ou colunas faltarem.
    Não renomeia nem normaliza cabeçalhos — usa os nomes crus do pandas.
    """
    try:
        df = pd.read_excel(path, sheet_name=SHEET_NAME, engine="openpyxl")
    except ValueError as exc:
        # openpyxl/pandas: aba inexistente
        raise ValueError(
            f'Aba "{SHEET_NAME}" não encontrada no arquivo. '
            "Verifique se enviou a planilha correta."
        ) from exc

    # Diagnóstico: nomes exatamente como o pandas leu (sem strip/lower/rename)
    log_dataframe_columns(df, SHEET_NAME)

    missing = validate_columns(df)
    if missing:
        # Inclui repr das colunas lidas na mensagem para facilitar o suporte
        lidas = ", ".join(repr(c) for c in df.columns)
        raise ValueError(
            "Colunas obrigatórias ausentes: "
            + ", ".join(repr(c) for c in missing)
            + f". Colunas lidas ({len(df.columns)}): {lidas}"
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
            raise ValueError(f'Coluna "{col}" não encontrada para a regra "{rule["name"]}".')

        working = handler(working, rule, report)

    report.rows_out = len(working)
    return working.reset_index(drop=True), report
