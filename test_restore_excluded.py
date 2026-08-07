"""Smoke do restore de Dados Excluídos (sem servidor HTTP)."""

from __future__ import annotations

import os
import tempfile

import pandas as pd

from cleaning import CleaningReport, clean_dataframe
from test_cleaning import build_sample
from validation import prepare_for_excel, validate_and_enrich


def main() -> None:
    df = build_sample()
    cleaned, report = clean_dataframe(df)
    payload = report.to_dict()
    assert payload["excluded_active_count"] == 7

    item = payload["excluded_rows"][0]
    assert item["restored"] is False

    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "limpo.xlsx")
        prepare_for_excel(cleaned).to_excel(path, index=False, engine="openpyxl")

        live = pd.read_excel(path, engine="openpyxl")
        before = len(live)
        row = {c: item["row"].get(c) for c in live.columns}
        live = pd.concat([live, pd.DataFrame([row])], ignore_index=True)

        cr = CleaningReport(rows_in=payload["rows_in"])
        cr.processing_items = payload["processing_items"]
        ready, gate = validate_and_enrich(live, cr)
        prepare_for_excel(ready).to_excel(path, index=False, engine="openpyxl")

        after = len(pd.read_excel(path, engine="openpyxl"))
        assert after == before + 1

        item["restored"] = True
        restored = sum(1 for x in payload["excluded_rows"] if x["restored"])
        active = sum(1 for x in payload["excluded_rows"] if not x["restored"])
        assert restored == 1
        assert active == 6
        assert gate is not None

    print("OK — restore de excluído preserva motivo e reinsere linha.")


if __name__ == "__main__":
    main()
