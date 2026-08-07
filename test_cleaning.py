"""Teste rápido do pipeline de limpeza (sem Flask)."""

from datetime import datetime, timedelta

import pandas as pd

from cleaning import clean_dataframe, validate_columns


from columns import (
    COL_DU_CODE,
    COL_QTD_PENDENCIA_CORRIGIDA,
    COL_QTD_PENDENCIAS,
    COL_QTD_REJEITADOS,
    COL_SITE_ID,
    COL_TEMPO,
)


def _extra() -> dict:
    """Colunas exigidas pela validação (não afetam as regras de limpeza)."""
    return {
        COL_TEMPO: "00:10:00",
        COL_QTD_PENDENCIAS: 1,
        COL_QTD_REJEITADOS: 1,
        COL_QTD_PENDENCIA_CORRIGIDA: 0,
        COL_SITE_ID: "SITE-001",
        COL_DU_CODE: "DU-001",
    }


def build_sample() -> pd.DataFrame:
    today = datetime.now()
    yesterday = today - timedelta(days=1)
    rows = [
        # OK TIM + QC-TE + Completed + vazio trigger
        {
            "KA": " TIM ",
            "Trigger Cancelamento": "",
            "Workflow status": "Completed",
            "Tipo de QC": "QC-TE",
            "Dia/Horário da análise": yesterday,
            "Status da Análise": "OK",
            "Analista BRQC": "Ana",
            **_extra(),
        },
        # KA != TIM → remove
        {
            "KA": "VIVO",
            "Trigger Cancelamento": "",
            "Workflow status": "Completed",
            "Tipo de QC": "QC-TE",
            "Dia/Horário da análise": yesterday,
            "Status da Análise": "OK",
            "Analista BRQC": "Bob",
            **_extra(),
        },
        # Cancelado → remove
        {
            "KA": "TIM",
            "Trigger Cancelamento": "Cancelado",
            "Workflow status": "Completed",
            "Tipo de QC": "QC-Acceptance",
            "Dia/Horário da análise": yesterday,
            "Status da Análise": "OK",
            "Analista BRQC": "Cia",
            **_extra(),
        },
        # Cancelar → remove
        {
            "KA": "TIM",
            "Trigger Cancelamento": "Cancelar",
            "Workflow status": "Completed",
            "Tipo de QC": "QC-TE",
            "Dia/Horário da análise": yesterday,
            "Status da Análise": "OK",
            "Analista BRQC": "Dan",
            **_extra(),
        },
        # Trigger não reconhecido "--" → mantém + log
        {
            "KA": "TIM",
            "Trigger Cancelamento": "--",
            "Workflow status": "Completed",
            "Tipo de QC": "Acceptance",
            "Dia/Horário da análise": yesterday,
            "Status da Análise": "OK",
            "Analista BRQC": "Eva",
            **_extra(),
        },
        # Workflow vazio → remove
        {
            "KA": "TIM",
            "Trigger Cancelamento": "",
            "Workflow status": "",
            "Tipo de QC": "QC-TE",
            "Dia/Horário da análise": yesterday,
            "Status da Análise": "OK",
            "Analista BRQC": "Fay",
            **_extra(),
        },
        # Processing → mantém + alerta
        {
            "KA": "TIM",
            "Trigger Cancelamento": "",
            "Workflow status": "Processing",
            "Tipo de QC": "QC-Acceptance",
            "Dia/Horário da análise": yesterday,
            "Status da Análise": "Pendente",
            "Analista BRQC": "Gus",
            **_extra(),
        },
        # Closed → mantém + log
        {
            "KA": "TIM",
            "Trigger Cancelamento": "",
            "Workflow status": "Closed",
            "Tipo de QC": "QC-TE",
            "Dia/Horário da análise": yesterday,
            "Status da Análise": "OK",
            "Analista BRQC": "Hal",
            **_extra(),
        },
        # Data de hoje → remove
        {
            "KA": "TIM",
            "Trigger Cancelamento": "",
            "Workflow status": "Completed",
            "Tipo de QC": "QC-TE",
            "Dia/Horário da análise": today,
            "Status da Análise": "OK",
            "Analista BRQC": "Ivy",
            **_extra(),
        },
        # Tipo QC inválido → remove + unrecognized
        {
            "KA": "TIM",
            "Trigger Cancelamento": "",
            "Workflow status": "Completed",
            "Tipo de QC": "QC-EHS",
            "Dia/Horário da análise": yesterday,
            "Status da Análise": "OK",
            "Analista BRQC": "Jay",
            **_extra(),
        },
    ]
    return pd.DataFrame(rows)


def main() -> None:
    df = build_sample()
    assert validate_columns(df) == []

    cleaned, report = clean_dataframe(df)
    r = report.to_dict()

    print("rows_in:", r["rows_in"])
    print("rows_out:", r["rows_out"])
    print("removals:", r["removals_by_rule"])
    print("processing:", len(r["processing_items"]))
    print("unrecognized:", r["unrecognized"])
    print("tipo_qc:", r["tipo_qc_counts"])
    print("closed:", r["workflow_closed_count"], "completed:", r["workflow_completed_count"])
    print("analistas no resultado:", cleaned["Analista BRQC"].tolist())

    assert r["rows_in"] == 10
    # Removidos: VIVO, Cancelado, Cancelar, workflow vazio, hoje, QC-EHS, Acceptance = 7
    # Mantidos: Ana (QC-TE), Gus (QC-Acceptance), Hal (QC-TE) = 3
    assert r["rows_out"] == 3
    assert set(cleaned["Analista BRQC"]) == {"Ana", "Gus", "Hal"}
    assert len(r["processing_items"]) == 1
    assert r["processing_items"][0]["Analista BRQC"] == "Gus"
    assert "DU Code" in r["processing_items"][0]
    assert r["unrecognized"] == {}
    tipo_rule = next(
        x for x in r["removals_by_rule"] if "Tipo de QC inválido" in x["name"]
    )
    assert tipo_rule["removed"] == 2  # QC-EHS + Acceptance
    assert r["tipo_qc_counts"].get("QC-TE") == 2
    assert r["tipo_qc_counts"].get("QC-Acceptance") == 1
    assert "Acceptance" not in r["tipo_qc_counts"]
    assert r["workflow_closed_count"] == 1

    # Dados Excluídos — mesma quantidade total removida, com motivo e id
    assert r["excluded_total_count"] == r["total_removed"] == 7
    assert r["excluded_active_count"] == 7
    assert r["excluded_restored_count"] == 0
    assert len(r["excluded_rows"]) == 7
    for item in r["excluded_rows"]:
        assert item["id"]
        assert item["reason"]
        assert item["restored"] is False
        assert "row" in item and isinstance(item["row"], dict)
        assert "Analista BRQC" in item["display"] or "Analista BRQC" in item["row"]

    print("\nOK — todos os asserts passaram.")


if __name__ == "__main__":
    main()
