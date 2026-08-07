"""Testes da persistência de report fora da session cookie."""

from __future__ import annotations

import json
import os
import tempfile
import time

from report_store import (
    carregar_report,
    limpar_reports_antigos,
    remover_report,
    salvar_report,
)


def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        big = {"excluded_rows": [{"id": "a", "row": {"x": i}} for i in range(500)]}
        rid = salvar_report(big, tmp)
        loaded = carregar_report(rid, tmp)
        assert loaded is not None
        assert len(loaded["excluded_rows"]) == 500

        path = os.path.join(tmp, "reports", f"{rid}.json")
        assert os.path.isfile(path)
        # Session would only store rid (~32 chars), not the file
        assert len(rid) == 32
        assert os.path.getsize(path) > 1000

        assert remover_report(rid, tmp) is True
        assert carregar_report(rid, tmp) is None

        # TTL cleanup
        rid2 = salvar_report({"ok": True}, tmp)
        path2 = os.path.join(tmp, "reports", f"{rid2}.json")
        old = time.time() - (48 * 3600)
        os.utime(path2, (old, old))
        n = limpar_reports_antigos(tmp, max_age_hours=24)
        assert n >= 1
        assert carregar_report(rid2, tmp) is None

    print("OK — report_store save/load/remove/cleanup")


if __name__ == "__main__":
    main()
