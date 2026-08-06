"""Testes da validação (Quality Gate) e correções automáticas."""

from datetime import datetime, timedelta, time

import pandas as pd

from cleaning import clean_dataframe
from columns import (
    COL_ANALISTA_BRQC,
    COL_DU_CODE,
    COL_QTD_PENDENCIA_CORRIGIDA,
    COL_QTD_PENDENCIAS,
    COL_QTD_REJEITADOS,
    COL_SITE_ID,
    COL_TEMPO,
    COL_TRIGGER_CANCELAMENTO,
    COL_WORKFLOW_STATUS,
)
from validation import (
    build_result_payload,
    parse_tempo,
    validate_and_enrich,
)


def _base_row(**overrides):
    yesterday = datetime.now() - timedelta(days=1)
    row = {
        "KA": "TIM",
        COL_TRIGGER_CANCELAMENTO: "",
        COL_WORKFLOW_STATUS: "Completed",
        "Tipo de QC": "QC-TE",
        "Dia/Horário da análise": yesterday,
        "Status da Análise": "OK",
        COL_ANALISTA_BRQC: "Ana",
        COL_TEMPO: "00:10:00",
        COL_QTD_PENDENCIAS: 2,
        COL_QTD_REJEITADOS: 1,
        COL_QTD_PENDENCIA_CORRIGIDA: 1,
        COL_SITE_ID: "SITE-100",
        COL_DU_CODE: "DU-100",
    }
    row.update(overrides)
    return row


def test_parse_tempo():
    assert parse_tempo("00:05:00") == timedelta(minutes=5)
    assert parse_tempo("0:02:30") == timedelta(minutes=2, seconds=30)
    assert parse_tempo(time(0, 4, 0)) == timedelta(minutes=4)
    assert parse_tempo("") is None
    assert parse_tempo(None) is None
    assert parse_tempo(pd.NaT) is None
    # fração de dia Excel (~5 minutos)
    assert abs(parse_tempo(5 / (24 * 60)).total_seconds() - 300) < 1


def test_auto_fix_pendencias_and_gate_ok():
    df = pd.DataFrame(
        [
            _base_row(
                **{
                    COL_ANALISTA_BRQC: "Ana",
                    COL_QTD_PENDENCIAS: "",  # vazio → auto-fill 3+2=5
                    COL_QTD_REJEITADOS: 3,
                    COL_QTD_PENDENCIA_CORRIGIDA: 2,
                    COL_TEMPO: "00:15:00",
                }
            ),
            _base_row(
                **{
                    COL_ANALISTA_BRQC: "Bob",
                    COL_TEMPO: "00:08:00",
                    COL_QTD_PENDENCIAS: 1,
                }
            ),
        ]
    )

    cleaned, creport = clean_dataframe(df)
    enriched, gate = validate_and_enrich(cleaned, creport)

    assert gate.auto_fixed_count == 1
    assert enriched.loc[enriched[COL_ANALISTA_BRQC] == "Ana", COL_QTD_PENDENCIAS].iloc[0] == 5
    assert gate.is_valid is True
    assert gate.processing_count == 0
    assert gate.tempo_empty_count == 0
    assert gate.tempo_below_min_count == 0


def test_gate_blocks_tempo_and_processing():
    df = pd.DataFrame(
        [
            _base_row(**{COL_ANALISTA_BRQC: "Ana", COL_TEMPO: "00:01:00"}),  # < 1:30
            _base_row(**{COL_ANALISTA_BRQC: "Bob", COL_TEMPO: ""}),  # vazio
            _base_row(
                **{
                    COL_ANALISTA_BRQC: "Cia",
                    COL_WORKFLOW_STATUS: "Processing",
                    COL_TEMPO: "00:10:00",
                }
            ),
        ]
    )
    cleaned, creport = clean_dataframe(df)
    _, gate = validate_and_enrich(cleaned, creport)

    assert gate.is_valid is False
    assert gate.tempo_below_min_count == 1
    assert gate.tempo_empty_count == 1
    assert gate.processing_count == 1
    assert len(gate.blocking_reasons) >= 3
    # Colunas pedidas nos alertas
    assert COL_SITE_ID in gate.tempo_empty_items[0]
    assert COL_ANALISTA_BRQC in gate.tempo_empty_items[0]
    assert COL_DU_CODE in gate.tempo_empty_items[0]
    assert COL_DU_CODE in gate.tempo_below_min_items[0]
    assert COL_DU_CODE in creport.processing_items[0]

    payload = build_result_payload(creport, gate)
    assert payload["is_valid"] is False
    assert payload["auto_fixed_count"] == 0


def test_tempo_minimo_threshold_1m30s():
    """Tempo < 1:30 bloqueia; 1:30 e acima passam (regra inclusiva no mínimo)."""
    df = pd.DataFrame(
        [
            _base_row(**{COL_ANALISTA_BRQC: "A", COL_TEMPO: "00:01:29"}),  # rejeita
            _base_row(**{COL_ANALISTA_BRQC: "B", COL_TEMPO: "00:01:30"}),  # aceita
            _base_row(**{COL_ANALISTA_BRQC: "C", COL_TEMPO: "00:02:00"}),  # aceita
        ]
    )
    cleaned, creport = clean_dataframe(df)
    _, gate = validate_and_enrich(cleaned, creport)

    assert gate.tempo_below_min_count == 1
    assert gate.is_valid is False
    assert COL_ANALISTA_BRQC in gate.tempo_below_min_items[0]
    assert gate.tempo_below_min_items[0][COL_ANALISTA_BRQC] == "A"


def test_trigger_unknown_does_not_block():
    """Trigger '--' permanece no DF e NÃO bloqueia (sem alerta de desconhecido)."""
    df = pd.DataFrame(
        [
            _base_row(
                **{
                    COL_ANALISTA_BRQC: "Eva",
                    COL_TRIGGER_CANCELAMENTO: "--",
                    COL_TEMPO: "00:10:00",
                }
            ),
        ]
    )
    cleaned, creport = clean_dataframe(df)
    _, gate = validate_and_enrich(cleaned, creport)
    assert len(cleaned) == 1
    assert creport.unrecognized == {}
    assert gate.is_valid is True


def test_tipo_qc_invalid_only_counts_as_removal():
    df = pd.DataFrame(
        [
            _base_row(**{COL_ANALISTA_BRQC: "Ok", "Tipo de QC": "QC-TE"}),
            _base_row(**{COL_ANALISTA_BRQC: "Ok2", "Tipo de QC": "QC-Acceptance"}),
            _base_row(**{COL_ANALISTA_BRQC: "Bad", "Tipo de QC": "Acceptance"}),
            _base_row(**{COL_ANALISTA_BRQC: "Bad2", "Tipo de QC": "QC-EHS"}),
            _base_row(**{COL_ANALISTA_BRQC: "Bad3", "Tipo de QC": "QC_TE"}),
            _base_row(**{COL_ANALISTA_BRQC: "Bad4", "Tipo de QC": ""}),
        ]
    )
    cleaned, creport = clean_dataframe(df)
    _, gate = validate_and_enrich(cleaned, creport)
    assert set(cleaned[COL_ANALISTA_BRQC]) == {"Ok", "Ok2"}
    assert creport.unrecognized == {}
    assert gate.is_valid is True
    tipo_rule = next(
        x for x in creport.removals_by_rule if "Tipo de QC inválido" in x["name"]
    )
    assert tipo_rule["removed"] == 4
    assert creport.tipo_qc_counts == {"QC-TE": 1, "QC-Acceptance": 1}


def main() -> None:
    test_parse_tempo()
    print("parse_tempo OK")
    test_auto_fix_pendencias_and_gate_ok()
    print("auto_fix + gate OK")
    test_gate_blocks_tempo_and_processing()
    print("bloqueios tempo/processing OK")
    test_tempo_minimo_threshold_1m30s()
    print("threshold tempo 1:30 OK")
    test_trigger_unknown_does_not_block()
    print("trigger unknown não bloqueia OK")
    test_tipo_qc_invalid_only_counts_as_removal()
    print("tipo QC inválido só remoção OK")
    print("\nOK — validação completa.")


if __name__ == "__main__":
    main()
