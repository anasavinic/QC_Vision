"""Testes das métricas das dashboards (etapa 3)."""

from datetime import datetime

import pandas as pd

from columns import (
    COL_ANALISTA_BRQC,
    COL_DIA_HORARIO_ANALISE,
    COL_QTD_ACEITOS,
    COL_QTD_NA,
    COL_QTD_PENDENCIAS,
    COL_QTD_REJEITADOS,
    COL_SITE_ID,
    COL_TEMPO,
    COL_TEMPLATE_NAME,
    COL_TIPO_ATIVIDADE,
    COL_TIPO_QC,
)
from dashboard_metrics import (
    apply_filters,
    distribuicao_atividades,
    distribuicao_templates,
    metrics_by_analista,
    metrics_by_site,
    series_itens_analisados,
    top_analistas_por_itens,
    top_sites_por_analises,
)
from validation import convert_tempo_column


def _row(**overrides):
    base = {
        COL_ANALISTA_BRQC: "Ana",
        COL_TIPO_QC: "QC-TE",
        COL_TEMPLATE_NAME: "Template A",
        COL_TIPO_ATIVIDADE: "Análise",
        COL_SITE_ID: "SITE-001",
        COL_DIA_HORARIO_ANALISE: datetime(2026, 8, 1, 10, 0, 0),
        COL_TEMPO: "00:10:00",
        COL_QTD_PENDENCIAS: 2,
        COL_QTD_ACEITOS: 5,
        COL_QTD_REJEITADOS: 1,
        COL_QTD_NA: 2,
    }
    base.update(overrides)
    return base


def build_df() -> pd.DataFrame:
    rows = [
        _row(),
        _row(
            **{
                COL_ANALISTA_BRQC: "Ana",
                COL_TEMPO: "00:20:00",
                COL_QTD_PENDENCIAS: 4,
                COL_QTD_ACEITOS: 7,
                COL_QTD_REJEITADOS: 0,
                COL_QTD_NA: 1,
                COL_DIA_HORARIO_ANALISE: datetime(2026, 8, 5, 14, 0, 0),
            }
        ),
        _row(
            **{
                COL_ANALISTA_BRQC: "Bob",
                COL_TEMPLATE_NAME: "Template B",
                COL_TIPO_ATIVIDADE: "Reanálise",
                COL_SITE_ID: "SITE-002",
                COL_TEMPO: "00:30:00",
                COL_QTD_PENDENCIAS: 1,
                COL_QTD_ACEITOS: 10,
                COL_QTD_REJEITADOS: 2,
                COL_QTD_NA: 0,
                COL_DIA_HORARIO_ANALISE: datetime(2026, 8, 1, 9, 0, 0),
            }
        ),
        _row(
            **{
                COL_ANALISTA_BRQC: "Bob",
                COL_TEMPLATE_NAME: "Template B",
                COL_SITE_ID: "SITE-001",
                COL_TEMPO: "00:15:00",
                COL_QTD_PENDENCIAS: 3,
                COL_QTD_ACEITOS: 4,
                COL_QTD_REJEITADOS: 1,
                COL_QTD_NA: 1,
                COL_DIA_HORARIO_ANALISE: datetime(2026, 8, 10, 11, 0, 0),
            }
        ),
        _row(
            **{
                COL_ANALISTA_BRQC: "Cia",
                COL_TIPO_QC: "QC-Acceptance",
                COL_TEMPLATE_NAME: "Template A",
                COL_SITE_ID: "SITE-001",
                COL_TEMPO: "00:12:00",
                COL_QTD_PENDENCIAS: 0,
                COL_QTD_ACEITOS: 8,
                COL_QTD_REJEITADOS: 0,
                COL_QTD_NA: 0,
                COL_DIA_HORARIO_ANALISE: datetime(2026, 8, 1, 16, 0, 0),
            }
        ),
    ]
    return convert_tempo_column(pd.DataFrame(rows))


def test_itens_analisados():
    df = build_df()
    # Ana linha 1: 5+1+2+2 = 10
    assert float(series_itens_analisados(df).iloc[0]) == 10.0


def test_metrics_by_analista():
    df = build_df()
    metrics = metrics_by_analista(df)
    ana = metrics.loc[metrics["analista"] == "Ana"].iloc[0]

    # Pendências Ana: (2+4)/2 = 3
    assert abs(ana["media_pendencias"] - 3.0) < 1e-9
    # Itens Ana: (10 + 12)/2 = 11  →  segunda linha 7+0+1+4=12
    assert abs(ana["media_itens"] - 11.0) < 1e-9
    # Tempo médio Ana: (10+20)/2 = 15
    assert abs(ana["tempo_medio"] - 15.0) < 1e-9
    # Tempo por item: (10+20) / (10+12) = 30/22
    assert abs(ana["tempo_por_item"] - (30.0 / 22.0)) < 1e-9


def test_top_analistas_ordenado():
    ranking = top_analistas_por_itens(build_df(), n=10)
    assert list(ranking["analista"])[0] in {"Ana", "Bob", "Cia"}
    # Maior média de itens primeiro
    assert ranking["media_itens"].is_monotonic_decreasing


def test_distribuicao_template_e_atividade():
    df = build_df()
    templates = distribuicao_templates(df)
    assert int(templates.loc[templates["nome_template"] == "Template A", "quantidade"].iloc[0]) == 3
    assert int(templates.loc[templates["nome_template"] == "Template B", "quantidade"].iloc[0]) == 2

    # Confirma que NÃO depende de "Nome do template"
    assert COL_TEMPLATE_NAME == "Template Name"
    df_wrong = pd.DataFrame({"Nome do template": ["A", "B"]})
    assert distribuicao_templates(df_wrong).empty
    df_ok = pd.DataFrame({COL_TEMPLATE_NAME: ["A", "A", "B"]})
    assert int(distribuicao_templates(df_ok).loc[lambda d: d["nome_template"] == "A", "quantidade"].iloc[0]) == 2

    atividades = distribuicao_atividades(df)
    assert int(atividades.loc[atividades["tipo_atividade"] == "Análise", "quantidade"].iloc[0]) == 4
    assert int(atividades.loc[atividades["tipo_atividade"] == "Reanálise", "quantidade"].iloc[0]) == 1


def test_metrics_by_site_dias_diferentes():
    df = build_df()
    sites = metrics_by_site(df)
    site1 = sites.loc[sites["site_id"] == "SITE-001"].iloc[0]

    # SITE-001 aparece em 4 linhas (Ana x2, Bob x1, Cia x1) em datas 01, 05, 10, 01 → 3 dias
    assert int(site1["qtd_analises"]) == 4
    assert int(site1["qtd_dias_diferentes"]) == 3
    assert int(site1["qtd_mes"]) == 4
    assert "Ana" in site1["analistas"]
    assert "Bob" in site1["analistas"]
    assert "Cia" in site1["analistas"]


def test_top_sites():
    top = top_sites_por_analises(build_df(), n=10)
    assert top.iloc[0]["site_id"] == "SITE-001"
    assert int(top.iloc[0]["qtd_analises"]) == 4


def test_apply_filters():
    df = build_df()
    filtered = apply_filters(df, {"analista": "Bob", "template": "Template B"})
    assert len(filtered) == 2
    assert set(filtered[COL_ANALISTA_BRQC]) == {"Bob"}


def test_charts_generate():
    from dashboard_charts import build_analistas_charts, build_sites_charts

    df = build_df()
    charts_a = build_analistas_charts(
        {
            "ranking_df": top_analistas_por_itens(df),
            "templates_df": distribuicao_templates(df),
            "atividades_df": distribuicao_atividades(df),
        }
    )
    assert charts_a["ranking"] and charts_a["ranking"].startswith("data:image/png;base64,")
    assert charts_a["templates"]
    assert charts_a["atividades"]

    charts_s = build_sites_charts({"top_sites_df": top_sites_por_analises(df)})
    assert charts_s["top_sites"] and charts_s["top_sites"].startswith("data:image/png;base64,")


def test_distribuicao_atividade_resolve_cabecalho_divergente():
    """Cabeçalho com capitalização/espaço diferente ainda usa a coluna existente."""
    from columns import find_existing_column

    df_cap = pd.DataFrame(
        {
            "Tipo de Atividade": ["Agendamento", "Acionamento", "Agendamento", "Acionamento"],
        }
    )
    assert find_existing_column(df_cap.columns, COL_TIPO_ATIVIDADE) == "Tipo de Atividade"
    dist = distribuicao_atividades(df_cap)
    assert int(dist.loc[dist["tipo_atividade"] == "Agendamento", "quantidade"].iloc[0]) == 2
    assert int(dist.loc[dist["tipo_atividade"] == "Acionamento", "quantidade"].iloc[0]) == 2

    df_space = pd.DataFrame({"Tipo de atividade ": ["Agendamento", "Agendamento", "Acionamento"]})
    assert find_existing_column(df_space.columns, COL_TIPO_ATIVIDADE) == "Tipo de atividade "
    dist2 = distribuicao_atividades(df_space)
    assert int(dist2.loc[dist2["tipo_atividade"] == "Agendamento", "quantidade"].iloc[0]) == 2


if __name__ == "__main__":
    test_itens_analisados()
    test_metrics_by_analista()
    test_top_analistas_ordenado()
    test_distribuicao_template_e_atividade()
    test_distribuicao_atividade_resolve_cabecalho_divergente()
    test_metrics_by_site_dias_diferentes()
    test_top_sites()
    test_apply_filters()
    test_charts_generate()
    print("\nOK — métricas e gráficos do dashboard.")

