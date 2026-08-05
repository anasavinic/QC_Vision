"""
Geração de gráficos das dashboards (matplotlib → PNG base64).

As imagens podem ser reutilizadas depois na exportação para PowerPoint.
Cálculos ficam em dashboard_metrics; este módulo só desenha.
"""

from __future__ import annotations

import base64
import io
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd

# Paleta sóbria para apresentação (evita tema “IA default”)
COLOR_PRIMARY = "#1B4F72"
COLOR_SECONDARY = "#148F77"
COLOR_ACCENT = "#B9770E"
COLOR_MUTED = "#5D6D7E"
COLOR_GRID = "#D5D8DC"


def fig_to_base64(fig: plt.Figure, dpi: int = 140) -> str:
    """Serializa figura matplotlib em PNG base64 (data URI sem prefixo)."""
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=dpi, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    buf.seek(0)
    return base64.b64encode(buf.read()).decode("ascii")


def data_uri(png_b64: str) -> str:
    return f"data:image/png;base64,{png_b64}"


def chart_ranking_analistas(ranking: pd.DataFrame) -> str | None:
    """
    Ranking top analistas: média de itens (barras) + pendências e tempo médio
    como linhas/marcadores no eixo secundário.
    """
    if ranking is None or ranking.empty:
        return None

    labels = ranking["analista"].astype(str).tolist()
    # Truncar nomes longos para o eixo
    short = [lab if len(lab) <= 18 else lab[:16] + "…" for lab in labels]

    fig, ax1 = plt.subplots(figsize=(11, 5.2))
    x = range(len(short))
    bars = ax1.bar(
        x,
        ranking["media_itens"].fillna(0),
        color=COLOR_PRIMARY,
        width=0.55,
        label="Média de itens",
        zorder=2,
    )
    ax1.set_ylabel("Média de itens analisados", color=COLOR_PRIMARY)
    ax1.tick_params(axis="y", labelcolor=COLOR_PRIMARY)
    ax1.set_xticks(list(x))
    ax1.set_xticklabels(short, rotation=35, ha="right")
    ax1.grid(axis="y", color=COLOR_GRID, linestyle="--", linewidth=0.7, zorder=0)
    ax1.set_axisbelow(True)

    ax2 = ax1.twinx()
    ax2.plot(
        list(x),
        ranking["media_pendencias"].fillna(0),
        color=COLOR_SECONDARY,
        marker="o",
        linewidth=2,
        label="Média de pendências",
    )
    ax2.plot(
        list(x),
        ranking["tempo_medio"].fillna(0),
        color=COLOR_ACCENT,
        marker="s",
        linewidth=2,
        label="Tempo médio (min)",
    )
    ax2.set_ylabel("Pendências / Tempo médio (min)", color=COLOR_MUTED)

    # Legenda combinada
    handles1, labels1 = ax1.get_legend_handles_labels()
    handles2, labels2 = ax2.get_legend_handles_labels()
    ax1.legend(handles1 + handles2, labels1 + labels2, loc="upper right", frameon=False)

    ax1.set_title("Top 10 analistas — média de itens analisados")
    fig.tight_layout()

    # Evita warning de variável não usada
    _ = bars
    return data_uri(fig_to_base64(fig))


def chart_top_sites(top_sites: pd.DataFrame) -> str | None:
    """Barras horizontais: Top 10 sites por quantidade de análises."""
    if top_sites is None or top_sites.empty:
        return None

    data = top_sites.iloc[::-1].copy()  # menor em cima → maior embaixo na barra H
    labels = data["site_id"].astype(str).tolist()
    short = [lab if len(lab) <= 22 else lab[:20] + "…" for lab in labels]

    fig, ax = plt.subplots(figsize=(10, 5.2))
    ax.barh(short, data["qtd_analises"], color=COLOR_PRIMARY, height=0.6)
    ax.set_xlabel("Quantidade de análises")
    ax.set_title("Top 10 sites — quantidade de análises")
    ax.grid(axis="x", color=COLOR_GRID, linestyle="--", linewidth=0.7)
    ax.set_axisbelow(True)
    fig.tight_layout()
    return data_uri(fig_to_base64(fig))


def chart_distribuicao_templates(dist: pd.DataFrame, max_items: int = 12) -> str | None:
    """Barras horizontais dos templates mais utilizados."""
    if dist is None or dist.empty:
        return None

    data = dist.head(max_items).iloc[::-1]
    labels = data["nome_template"].astype(str).tolist()
    short = [lab if len(lab) <= 28 else lab[:26] + "…" for lab in labels]

    fig, ax = plt.subplots(figsize=(10, 4.8))
    ax.barh(short, data["quantidade"], color=COLOR_SECONDARY, height=0.6)
    ax.set_xlabel("Quantidade de ocorrências")
    ax.set_title("Templates mais utilizados (Nome do template)")
    ax.grid(axis="x", color=COLOR_GRID, linestyle="--", linewidth=0.7)
    ax.set_axisbelow(True)
    fig.tight_layout()
    return data_uri(fig_to_base64(fig))


def chart_distribuicao_atividades(dist: pd.DataFrame) -> str | None:
    """Barras verticais por tipo de atividade."""
    if dist is None or dist.empty:
        return None

    labels = dist["tipo_atividade"].astype(str).tolist()
    short = [lab if len(lab) <= 20 else lab[:18] + "…" for lab in labels]

    fig, ax = plt.subplots(figsize=(9, 4.5))
    ax.bar(short, dist["quantidade"], color=COLOR_ACCENT, width=0.55)
    ax.set_ylabel("Ocorrências")
    ax.set_title("Distribuição por tipo de atividade")
    ax.tick_params(axis="x", rotation=30)
    ax.grid(axis="y", color=COLOR_GRID, linestyle="--", linewidth=0.7)
    ax.set_axisbelow(True)
    fig.tight_layout()
    return data_uri(fig_to_base64(fig))


def build_analistas_charts(payload: dict[str, Any]) -> dict[str, str | None]:
    """Monta o pacote de imagens da Dashboard 1 a partir dos DataFrames já calculados."""
    return {
        "ranking": chart_ranking_analistas(payload.get("ranking_df")),
        "templates": chart_distribuicao_templates(payload.get("templates_df")),
        "atividades": chart_distribuicao_atividades(payload.get("atividades_df")),
    }


def build_sites_charts(payload: dict[str, Any]) -> dict[str, str | None]:
    """Monta o pacote de imagens da Dashboard 2."""
    return {
        "top_sites": chart_top_sites(payload.get("top_sites_df")),
    }
