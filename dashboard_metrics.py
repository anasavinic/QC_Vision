"""
Cálculos de métricas para as dashboards QC Vision (etapa 3).

Consome apenas o DataFrame já limpo/validado. Não reaplica limpeza nem
cria regras de negócio novas — só agregações e filtros para visualização.
"""

from __future__ import annotations

import logging
from typing import Any

import pandas as pd

from columns import (
    COL_ANALISTA_BRQC,
    COL_DIA_HORARIO_ANALISE,
    COL_QTD_ACEITOS,
    COL_QTD_NA,
    COL_QTD_PENDENCIAS,
    COL_QTD_REJEITADOS,
    COL_SITE_ID,
    COL_TEMPLATE_NAME,
    COL_TIPO_ATIVIDADE,
    COL_TIPO_QC,
    find_existing_column,
)
from validation import _to_number, convert_tempo_column

logger = logging.getLogger(__name__)

# Filtros suportados pelas duas dashboards (chave → nome lógico esperado)
FILTER_COLUMNS: dict[str, str] = {
    "analista": COL_ANALISTA_BRQC,
    "tipo_qc": COL_TIPO_QC,
    "template": COL_TEMPLATE_NAME,
    "atividade": COL_TIPO_ATIVIDADE,
}


def _col(df: pd.DataFrame, expected: str) -> str | None:
    """Resolve o rótulo real da coluna no DF (não cria coluna nova)."""
    return find_existing_column(df.columns, expected)


def _ensure_tempo_td(df: pd.DataFrame) -> pd.DataFrame:
    """Garante coluna Tempo_td a partir do Tempo já tratado na etapa anterior."""
    if "Tempo_td" in df.columns:
        return df
    return convert_tempo_column(df)


def _numeric_series(df: pd.DataFrame, expected_column: str) -> pd.Series:
    """Série numérica; coluna ausente → zeros (não inventa limpeza)."""
    column = _col(df, expected_column)
    if column is None:
        return pd.Series(0.0, index=df.index, dtype=float)
    return df[column].map(_to_number)


def series_itens_analisados(df: pd.DataFrame) -> pd.Series:
    """
    Itens analisados por linha:
    Aceitos + Rejeitados + N/A + Pendências
    """
    return (
        _numeric_series(df, COL_QTD_ACEITOS)
        + _numeric_series(df, COL_QTD_REJEITADOS)
        + _numeric_series(df, COL_QTD_NA)
        + _numeric_series(df, COL_QTD_PENDENCIAS)
    )


def series_tempo_minutos(df: pd.DataFrame) -> pd.Series:
    """Tempo da análise em minutos (float), NaN se Tempo inválido."""
    work = _ensure_tempo_td(df)
    td = work["Tempo_td"]
    return td.map(
        lambda x: (x.total_seconds() / 60.0) if x is not None and pd.notna(x) else float("nan")
    )


def apply_filters(df: pd.DataFrame, filters: dict[str, Any] | None = None) -> pd.DataFrame:
    """
    Aplica filtros interativos (valores vazios / 'todos' são ignorados).
    Não altera linhas além do recorte solicitado.
    """
    if not filters:
        return df.copy()

    out = df.copy()
    for key, expected in FILTER_COLUMNS.items():
        value = filters.get(key)
        if value is None:
            continue
        text = str(value).strip()
        if not text or text.lower() in {"todos", "all", "*"}:
            continue
        column = _col(out, expected)
        if column is None:
            continue
        out = out[out[column].astype(str).str.strip() == text]
    return out.reset_index(drop=True)


def filter_options(df: pd.DataFrame) -> dict[str, list[str]]:
    """Valores distintos ordenados para popular os selects de filtro."""
    options: dict[str, list[str]] = {}
    for key, expected in FILTER_COLUMNS.items():
        column = _col(df, expected)
        if column is None:
            options[key] = []
            continue
        values = (
            df[column]
            .dropna()
            .astype(str)
            .str.strip()
            .replace("", pd.NA)
            .dropna()
            .unique()
            .tolist()
        )
        options[key] = sorted(values, key=lambda x: x.casefold())
    return options


def _agg_metrics(group: pd.DataFrame) -> pd.Series:
    """Agrega as 4 métricas sobre um subconjunto de linhas."""
    pend = _numeric_series(group, COL_QTD_PENDENCIAS)
    itens = series_itens_analisados(group)
    tempo_min = series_tempo_minutos(group)

    tempo_total = float(tempo_min.sum(skipna=True))
    itens_total = float(itens.sum())
    tempo_por_item = (tempo_total / itens_total) if itens_total > 0 else float("nan")

    return pd.Series(
        {
            "media_pendencias": float(pend.mean()) if len(pend) else float("nan"),
            "media_itens": float(itens.mean()) if len(itens) else float("nan"),
            "tempo_medio": float(tempo_min.mean(skipna=True)),
            "tempo_por_item": tempo_por_item,
            "qtd_registros": int(len(group)),
        }
    )


def metrics_by_analista(df: pd.DataFrame) -> pd.DataFrame:
    """Métricas agrupadas por Analista BRQC."""
    empty_cols = [
        "analista",
        "media_pendencias",
        "media_itens",
        "tempo_medio",
        "tempo_por_item",
        "qtd_registros",
    ]
    col_analista = _col(df, COL_ANALISTA_BRQC)
    if df.empty or col_analista is None:
        return pd.DataFrame(columns=empty_cols)

    work = _ensure_tempo_td(df)
    rows: list[dict[str, Any]] = []
    for analista, group in work.groupby(col_analista, dropna=False, sort=False):
        metrics = _agg_metrics(group).to_dict()
        metrics["analista"] = analista if pd.notna(analista) else "(vazio)"
        rows.append(metrics)

    grouped = pd.DataFrame(rows, columns=empty_cols)
    return grouped.sort_values("media_itens", ascending=False).reset_index(drop=True)


def top_analistas_por_itens(df: pd.DataFrame, n: int = 10) -> pd.DataFrame:
    """Top N analistas pela quantidade média de itens analisados."""
    ranking = metrics_by_analista(df)
    return ranking.head(n).reset_index(drop=True)


def metrics_detalhadas_analistas(df: pd.DataFrame) -> pd.DataFrame:
    """
    Tabela detalhada: Analista × Tipo de QC × Template Name × Tipo de atividade.
    """
    empty = pd.DataFrame(
        columns=[
            "analista",
            "tipo_qc",
            "nome_template",
            "tipo_atividade",
            "media_pendencias",
            "media_itens",
            "tempo_medio",
            "tempo_por_item",
        ]
    )
    col_analista = _col(df, COL_ANALISTA_BRQC)
    if df.empty or col_analista is None:
        return empty

    # Usa o rótulo real de cada dimensão quando existir; senão preenche auxiliar
    # só para o groupby (não altera o arquivo / não cria coluna de negócio nova).
    resolved = {
        "analista": col_analista,
        "tipo_qc": _col(df, COL_TIPO_QC),
        "nome_template": _col(df, COL_TEMPLATE_NAME),
        "tipo_atividade": _col(df, COL_TIPO_ATIVIDADE),
    }

    work = _ensure_tempo_td(df).copy()
    dim_cols: list[str] = []
    for logical, real in resolved.items():
        if real is None:
            aux = f"__dash_{logical}"
            work[aux] = ""
            dim_cols.append(aux)
        else:
            dim_cols.append(real)

    rows: list[dict[str, Any]] = []
    for keys, group in work.groupby(dim_cols, dropna=False, sort=False):
        if not isinstance(keys, tuple):
            keys = (keys,)
        metrics = _agg_metrics(group).to_dict()
        metrics["analista"] = keys[0] if pd.notna(keys[0]) else "(vazio)"
        metrics["tipo_qc"] = keys[1] if pd.notna(keys[1]) else ""
        metrics["nome_template"] = keys[2] if pd.notna(keys[2]) else ""
        metrics["tipo_atividade"] = keys[3] if pd.notna(keys[3]) else ""
        rows.append(metrics)

    grouped = pd.DataFrame(rows)
    return grouped.sort_values(
        ["analista", "media_itens"], ascending=[True, False]
    ).reset_index(drop=True)


def distribuicao_templates(df: pd.DataFrame) -> pd.DataFrame:
    """Contagem de ocorrências por Template Name."""
    column = _col(df, COL_TEMPLATE_NAME)
    if df.empty or column is None:
        logger.warning(
            "Coluna Template Name não encontrada. Esperado=%s | Colunas=%s",
            repr(COL_TEMPLATE_NAME),
            [repr(c) for c in df.columns],
        )
        return pd.DataFrame(columns=["nome_template", "quantidade"])

    if column != COL_TEMPLATE_NAME:
        logger.info(
            "Coluna Template Name resolvida: esperado=%s → real=%s",
            repr(COL_TEMPLATE_NAME),
            repr(column),
        )

    series = df[column]
    logger.info(
        "Distribuição Template Name (antes do gráfico) — coluna=%s | total=%s | contagem:\n%s",
        repr(column),
        len(series),
        series.fillna("(vazio)")
        .astype(str)
        .str.strip()
        .replace("", "(vazio)")
        .value_counts()
        .to_string(),
    )

    counts = (
        series.fillna("(vazio)")
        .astype(str)
        .str.strip()
        .replace("", "(vazio)")
        .value_counts()
        .rename_axis("nome_template")
        .reset_index(name="quantidade")
    )
    return counts


def distribuicao_atividades(df: pd.DataFrame) -> pd.DataFrame:
    """Contagem de ocorrências pela coluna existente 'Tipo de atividade'."""
    column = _col(df, COL_TIPO_ATIVIDADE)
    if df.empty or column is None:
        logger.warning(
            "Coluna de atividade não encontrada. Esperado=%s | Colunas=%s",
            repr(COL_TIPO_ATIVIDADE),
            [repr(c) for c in df.columns],
        )
        return pd.DataFrame(columns=["tipo_atividade", "quantidade"])

    if column != COL_TIPO_ATIVIDADE:
        logger.info(
            "Coluna de atividade resolvida: esperado=%s → real=%s",
            repr(COL_TIPO_ATIVIDADE),
            repr(column),
        )

    series = df[column]
    logger.info(
        "Distribuição Tipo de atividade (antes do gráfico) — coluna=%s | total=%s | contagem:\n%s",
        repr(column),
        len(series),
        series.fillna("(vazio)")
        .astype(str)
        .str.strip()
        .replace("", "(vazio)")
        .value_counts()
        .to_string(),
    )

    counts = (
        series.fillna("(vazio)")
        .astype(str)
        .str.strip()
        .replace("", "(vazio)")
        .value_counts()
        .rename_axis("tipo_atividade")
        .reset_index(name="quantidade")
    )
    return counts


def _analysis_dates(series: pd.Series) -> pd.Series:
    """Extrai só a data de Dia/Horário da análise (ignora horário)."""
    parsed = pd.to_datetime(series, errors="coerce")
    return parsed.dt.normalize()


def metrics_by_site(df: pd.DataFrame) -> pd.DataFrame:
    """
    Métricas por Site ID:
    - quantidade de análises (frequência no período)
    - quantidade de dias diferentes
    - quantidade no mês (= frequência no período analisado no MVP)
    - analistas envolvidos
    """
    col_site = _col(df, COL_SITE_ID)
    if df.empty or col_site is None:
        return pd.DataFrame(
            columns=[
                "site_id",
                "qtd_analises",
                "qtd_dias_diferentes",
                "qtd_mes",
                "analistas",
            ]
        )

    work = df.copy()
    col_data = _col(work, COL_DIA_HORARIO_ANALISE)
    if col_data is not None:
        work["_data_analise"] = _analysis_dates(work[col_data])
    else:
        work["_data_analise"] = pd.NaT

    col_analista = _col(work, COL_ANALISTA_BRQC)

    rows: list[dict[str, Any]] = []
    for site_id, group in work.groupby(col_site, dropna=False, sort=False):
        qtd = int(len(group))
        dias = int(group["_data_analise"].nunique(dropna=True))
        if col_analista is not None:
            analistas = (
                group[col_analista]
                .dropna()
                .astype(str)
                .str.strip()
                .replace("", pd.NA)
                .dropna()
                .unique()
                .tolist()
            )
            analistas_txt = ", ".join(sorted(analistas, key=lambda x: x.casefold()))
        else:
            analistas_txt = ""

        rows.append(
            {
                "site_id": site_id if pd.notna(site_id) else "(vazio)",
                "qtd_analises": qtd,
                "qtd_dias_diferentes": dias,
                "qtd_mes": qtd,  # período = dados do upload (sem histórico de meses)
                "analistas": analistas_txt,
            }
        )

    result = pd.DataFrame(rows)
    return result.sort_values("qtd_analises", ascending=False).reset_index(drop=True)


def top_sites_por_analises(df: pd.DataFrame, n: int = 10) -> pd.DataFrame:
    """Top N sites pela quantidade de análises."""
    return metrics_by_site(df).head(n).reset_index(drop=True)


def round_metrics_records(
    frame: pd.DataFrame, float_cols: list[str] | None = None, digits: int = 2
) -> list[dict[str, Any]]:
    """Converte DataFrame de métricas em lista de dicts JSON-safe para templates."""
    if frame.empty:
        return []

    out = frame.copy()
    cols = float_cols or [
        c
        for c in out.columns
        if c
        in {
            "media_pendencias",
            "media_itens",
            "tempo_medio",
            "tempo_por_item",
        }
    ]
    for col in cols:
        if col in out.columns:
            out[col] = out[col].map(
                lambda x: None
                if x is None or (isinstance(x, float) and pd.isna(x))
                else round(float(x), digits)
            )

    records: list[dict[str, Any]] = []
    for row in out.to_dict(orient="records"):
        clean: dict[str, Any] = {}
        for key, value in row.items():
            if value is None or (isinstance(value, float) and pd.isna(value)):
                clean[key] = None
            elif hasattr(value, "item"):
                clean[key] = value.item()
            else:
                clean[key] = value
        records.append(clean)
    return records


def log_dataframe_columns_for_dashboard(df: pd.DataFrame) -> None:
    """Imprime com repr() as colunas do DF aprovado (diagnóstico de mapeamento)."""
    logger.info("Dashboard DF — total de colunas: %s", len(df.columns))
    for i, col in enumerate(df.columns):
        logger.info("  dash_col[%s] = %s", i, repr(col))

    resolved_template = _col(df, COL_TEMPLATE_NAME)
    resolved_atividade = _col(df, COL_TIPO_ATIVIDADE)
    logger.info(
        "Mapeamento Template Name: esperado=%s | encontrado=%s | presente=%s",
        repr(COL_TEMPLATE_NAME),
        repr(resolved_template),
        resolved_template is not None,
    )
    logger.info(
        "Mapeamento 'Tipo de atividade': esperado=%s | encontrado=%s | presente=%s",
        repr(COL_TIPO_ATIVIDADE),
        repr(resolved_atividade),
        resolved_atividade is not None,
    )


__all__ = [
    "FILTER_COLUMNS",
    "apply_filters",
    "distribuicao_atividades",
    "distribuicao_templates",
    "filter_options",
    "log_dataframe_columns_for_dashboard",
    "metrics_by_analista",
    "metrics_by_site",
    "metrics_detalhadas_analistas",
    "round_metrics_records",
    "series_itens_analisados",
    "series_tempo_minutos",
    "top_analistas_por_itens",
    "top_sites_por_analises",
]
