"""
Validação pós-limpeza (Quality Gate) e correções automáticas seguras.

Não remove linhas. Problemas bloqueantes impedem avanço ao Dashboard.
Correções automáticas (ex.: Qtd de Pendências) apenas registram quantas linhas
foram ajustadas.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, time, timedelta
from typing import Any

import pandas as pd

from cleaning import CleaningReport, _json_safe_records, is_empty, normalize_text
from columns import (
    COL_ANALISTA_BRQC,
    COL_DIA_HORARIO_ANALISE,
    COL_QTD_PENDENCIA_CORRIGIDA,
    COL_QTD_PENDENCIAS,
    COL_QTD_REJEITADOS,
    COL_STATUS_ANALISE,
    COL_TEMPO,
    COL_TIPO_QC,
    COL_TRIGGER_CANCELAMENTO,
    COL_WORKFLOW_STATUS,
)

# Aliases locais (apontam para o mapeamento único em columns.py)
COL_PENDENCIAS = COL_QTD_PENDENCIAS
COL_REJEITADOS = COL_QTD_REJEITADOS
COL_PEND_CORRIGIDA = COL_QTD_PENDENCIA_CORRIGIDA

# Tempo mínimo aceitável para análise
TEMPO_MINIMO = timedelta(minutes=3)

# Colunas cujo "não reconhecido" na limpeza bloqueia o Quality Gate
BLOCKING_UNRECOGNIZED_COLUMNS = (
    COL_TRIGGER_CANCELAMENTO,
    COL_WORKFLOW_STATUS,
    COL_TIPO_QC,
)


# ---------------------------------------------------------------------------
# Conversão de Tempo → timedelta
# ---------------------------------------------------------------------------

def parse_tempo(value: Any) -> timedelta | None:
    """
    Converte o campo Tempo (texto, time, datetime, número Excel, etc.)
    para timedelta. Retorna None se vazio ou inválido.
    """
    if value is None:
        return None
    try:
        if pd.isna(value):
            return None
    except (ValueError, TypeError):
        pass

    if isinstance(value, timedelta):
        return value

    if isinstance(value, time):
        return timedelta(
            hours=value.hour,
            minutes=value.minute,
            seconds=value.second,
            microseconds=value.microsecond,
        )

    if isinstance(value, datetime):
        # datetime puro (ex.: 1899-12-30 00:05:00 do Excel) → só o horário
        return timedelta(
            hours=value.hour,
            minutes=value.minute,
            seconds=value.second,
            microseconds=value.microsecond,
        )

    if isinstance(value, pd.Timestamp):
        return timedelta(
            hours=int(value.hour),
            minutes=int(value.minute),
            seconds=int(value.second),
            microseconds=int(value.microsecond),
        )

    # Número: fração de dia (Excel) ou segundos se for grande
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        num = float(value)
        if num < 0:
            return None
        # Valores típicos de duração em fração de dia (< 1) ou horas (< 24)
        if num < 1:
            return timedelta(days=num)
        if num < 24:
            return timedelta(hours=num)
        # Assume segundos
        return timedelta(seconds=num)

    text = str(value).strip()
    if not text or text.lower() in {"nan", "nat", "none", "-", "--", "- -"}:
        return None

    # "HH:MM:SS" ou "H:MM:SS" ou "MM:SS"
    parts = text.replace(",", ".").split(":")
    try:
        if len(parts) == 3:
            h, m, s = float(parts[0]), float(parts[1]), float(parts[2])
            return timedelta(hours=h, minutes=m, seconds=s)
        if len(parts) == 2:
            m, s = float(parts[0]), float(parts[1])
            return timedelta(minutes=m, seconds=s)
        # número em texto
        num = float(parts[0])
        if num < 1:
            return timedelta(days=num)
        return timedelta(minutes=num)
    except ValueError:
        return None


def convert_tempo_column(df: pd.DataFrame) -> pd.DataFrame:
    """Adiciona coluna interna Tempo_td (timedelta) para comparações."""
    out = df.copy()
    if COL_TEMPO not in out.columns:
        raise ValueError(f'Coluna "{COL_TEMPO}" não encontrada.')
    out["Tempo_td"] = out[COL_TEMPO].map(parse_tempo)
    return out


# ---------------------------------------------------------------------------
# Correção automática: Qtd de Pendências
# ---------------------------------------------------------------------------

def _to_number(value: Any) -> float:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return 0.0
    if pd.isna(value):
        return 0.0
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    text = str(value).strip().replace(",", ".")
    if not text:
        return 0.0
    try:
        return float(text)
    except ValueError:
        return 0.0


def apply_auto_fixes(df: pd.DataFrame) -> tuple[pd.DataFrame, int]:
    """
    Preenche Qtd de Pendências vazia com:
    Qtd de itens Rejeitados + Qtd de itens com pendência corrigida.

    Retorna (df, quantidade de linhas corrigidas). Não bloqueia o fluxo.
    """
    out = df.copy()
    for col in (COL_PENDENCIAS, COL_REJEITADOS, COL_PEND_CORRIGIDA):
        if col not in out.columns:
            raise ValueError(f'Coluna "{col}" não encontrada.')

    empty_mask = out[COL_PENDENCIAS].map(is_empty)
    fixed = 0
    if empty_mask.any():
        calculated = (
            out.loc[empty_mask, COL_REJEITADOS].map(_to_number)
            + out.loc[empty_mask, COL_PEND_CORRIGIDA].map(_to_number)
        )
        # Mantém inteiro quando possível
        out.loc[empty_mask, COL_PENDENCIAS] = calculated.map(
            lambda x: int(x) if float(x).is_integer() else x
        )
        fixed = int(empty_mask.sum())

    return out, fixed


# ---------------------------------------------------------------------------
# Quality Gate
# ---------------------------------------------------------------------------

@dataclass
class ValidationResult:
    """Resultado da validação — alimenta a tela de resultado e o gate."""

    auto_fixed_count: int = 0
    processing_count: int = 0
    tempo_below_min_count: int = 0
    tempo_empty_count: int = 0
    unrecognized: dict[str, dict[str, int]] = field(default_factory=dict)
    # Detalhes opcionais para a tela (registros afetados, sanitizados)
    tempo_below_min_items: list[dict] = field(default_factory=list)
    tempo_empty_items: list[dict] = field(default_factory=list)
    blocking_reasons: list[str] = field(default_factory=list)

    @property
    def is_valid(self) -> bool:
        return len(self.blocking_reasons) == 0

    def to_dict(self) -> dict:
        return {
            "auto_fixed_count": int(self.auto_fixed_count),
            "processing_count": int(self.processing_count),
            "tempo_below_min_count": int(self.tempo_below_min_count),
            "tempo_empty_count": int(self.tempo_empty_count),
            "unrecognized": self.unrecognized,
            "tempo_below_min_items": _json_safe_records(self.tempo_below_min_items),
            "tempo_empty_items": _json_safe_records(self.tempo_empty_items),
            "blocking_reasons": list(self.blocking_reasons),
            "is_valid": self.is_valid,
        }


def _sample_rows(df: pd.DataFrame, mask: pd.Series, limit: int = 50) -> list[dict]:
    """Amostra de linhas problemáticas para exibir na tela (sem Timedelta)."""
    cols = [
        c
        for c in (
            COL_ANALISTA_BRQC,
            COL_TIPO_QC,
            COL_WORKFLOW_STATUS,
            COL_TEMPO,
            COL_DIA_HORARIO_ANALISE,
            COL_STATUS_ANALISE,
        )
        if c in df.columns
    ]
    subset = df.loc[mask, cols].head(limit)
    # Não inclui Tempo_td (timedelta) na serialização
    return subset.to_dict(orient="records")


def run_quality_gate(
    df: pd.DataFrame,
    cleaning_report: CleaningReport,
    auto_fixed_count: int = 0,
) -> ValidationResult:
    """
    Avalia inconsistências bloqueantes sobre o DataFrame já limpo.

    Bloqueia se houver:
    - Processing
    - Tempo < 3 minutos
    - Tempo vazio
    - Valores desconhecidos (Trigger, Workflow, Tipo de QC)
    """
    result = ValidationResult(auto_fixed_count=auto_fixed_count)

    # --- Processing (já coletado na limpeza; confere também no DF) ---
    result.processing_count = len(cleaning_report.processing_items)
    if COL_WORKFLOW_STATUS in df.columns:
        proc_mask = df[COL_WORKFLOW_STATUS].map(normalize_text) == "processing"
        result.processing_count = max(result.processing_count, int(proc_mask.sum()))

    if result.processing_count > 0:
        result.blocking_reasons.append(
            f"{result.processing_count} registro(s) com Workflow status = Processing"
        )

    # --- Tempo vazio / abaixo do mínimo (não remove) ---
    if "Tempo_td" not in df.columns:
        df = convert_tempo_column(df)

    empty_tempo = df["Tempo_td"].isna()
    # Também trata texto original vazio como vazio (parse já retorna None)
    result.tempo_empty_count = int(empty_tempo.sum())
    if result.tempo_empty_count > 0:
        result.tempo_empty_items = _sample_rows(df, empty_tempo)
        result.blocking_reasons.append(
            f"{result.tempo_empty_count} análise(s) com Tempo vazio"
        )

    below = (~empty_tempo) & (df["Tempo_td"] < TEMPO_MINIMO)
    result.tempo_below_min_count = int(below.sum())
    if result.tempo_below_min_count > 0:
        result.tempo_below_min_items = _sample_rows(df, below)
        result.blocking_reasons.append(
            f"{result.tempo_below_min_count} análise(s) com Tempo menor que 3 minutos"
        )

    # --- Valores desconhecidos da limpeza (bloqueantes) ---
    for col in BLOCKING_UNRECOGNIZED_COLUMNS:
        values = cleaning_report.unrecognized.get(col) or {}
        if values:
            result.unrecognized[col] = dict(values)
            total = sum(values.values())
            result.blocking_reasons.append(
                f"{total} valor(es) desconhecido(s) em {col}"
            )

    return result


def prepare_for_excel(df: pd.DataFrame) -> pd.DataFrame:
    """Remove colunas internas antes de salvar .xlsx."""
    out = df.copy()
    if "Tempo_td" in out.columns:
        out = out.drop(columns=["Tempo_td"])
    return out


def validate_and_enrich(
    df_clean: pd.DataFrame,
    cleaning_report: CleaningReport,
) -> tuple[pd.DataFrame, ValidationResult]:
    """
    Pipeline pós-limpeza: correções automáticas → conversão de Tempo → Quality Gate.

    Retorna o DataFrame enriquecido (com Tempo_td e pendências preenchidas)
    e o ValidationResult.
    """
    df, auto_fixed = apply_auto_fixes(df_clean)
    df = convert_tempo_column(df)
    gate = run_quality_gate(df, cleaning_report, auto_fixed_count=auto_fixed)
    return df, gate


def build_result_payload(
    cleaning_report: CleaningReport,
    validation: ValidationResult,
) -> dict:
    """Monta o dict completo (sessão/template) — apenas tipos simples."""
    clean = cleaning_report.to_dict()
    gate = validation.to_dict()
    return {
        **clean,
        "auto_fixed_count": gate["auto_fixed_count"],
        "processing_count": gate["processing_count"],
        "tempo_below_min_count": gate["tempo_below_min_count"],
        "tempo_empty_count": gate["tempo_empty_count"],
        "tempo_below_min_items": gate["tempo_below_min_items"],
        "tempo_empty_items": gate["tempo_empty_items"],
        # unrecognized do gate (só colunas bloqueantes); limpeza já traz o mapa completo
        "unrecognized": gate["unrecognized"] or clean.get("unrecognized", {}),
        "blocking_reasons": gate["blocking_reasons"],
        "is_valid": gate["is_valid"],
    }
