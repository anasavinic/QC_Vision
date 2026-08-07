"""
Persistência de reports de análise em disco (fora da session cookie).

A session Flask deve guardar apenas report_id e metadados pequenos.
Reports (incl. excluded_rows) vivem em JSON sob UPLOAD_FOLDER/reports/.
"""

from __future__ import annotations

import json
import logging
import os
import time
import uuid
from typing import Any

logger = logging.getLogger(__name__)

# TTL padrão para limpeza de JSONs órfãos (horas)
DEFAULT_REPORT_TTL_HOURS = 24


def _reports_dir(base_upload_folder: str) -> str:
    path = os.path.join(os.path.abspath(base_upload_folder), "reports")
    os.makedirs(path, exist_ok=True)
    return path


def _report_path(base_upload_folder: str, report_id: str) -> str:
    safe_id = "".join(c for c in report_id if c.isalnum() or c in {"-", "_"})
    if not safe_id or safe_id != report_id:
        raise ValueError(f"report_id inválido: {report_id!r}")
    return os.path.join(_reports_dir(base_upload_folder), f"{safe_id}.json")


def salvar_report(
    report: dict[str, Any],
    base_upload_folder: str,
    report_id: str | None = None,
) -> str:
    """
    Grava o report completo em JSON e devolve o report_id.
    Se report_id for omitido, gera um novo id.
    """
    rid = report_id or uuid.uuid4().hex
    path = _report_path(base_upload_folder, rid)
    payload = {
        "report_id": rid,
        "saved_at": time.time(),
        "report": report,
    }
    tmp_path = f"{path}.tmp"
    with open(tmp_path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp_path, path)
    logger.debug("Report salvo | id=%s | bytes≈%s", rid, os.path.getsize(path))
    return rid


def carregar_report(
    report_id: str,
    base_upload_folder: str,
) -> dict[str, Any] | None:
    """Carrega o dict do report ou None se inexistente/inválido."""
    if not report_id:
        return None
    try:
        path = _report_path(base_upload_folder, report_id)
    except ValueError:
        return None
    if not os.path.isfile(path):
        return None
    try:
        with open(path, encoding="utf-8") as fh:
            payload = json.load(fh)
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Falha ao ler report %s: %s", report_id, exc)
        return None
    report = payload.get("report")
    return report if isinstance(report, dict) else None


def remover_report(report_id: str, base_upload_folder: str) -> bool:
    """Remove o arquivo do report. Retorna True se removeu."""
    if not report_id:
        return False
    try:
        path = _report_path(base_upload_folder, report_id)
    except ValueError:
        return False
    try:
        if os.path.isfile(path):
            os.remove(path)
            logger.debug("Report removido | id=%s", report_id)
            return True
    except OSError as exc:
        logger.warning("Falha ao remover report %s: %s", report_id, exc)
    return False


def limpar_reports_antigos(
    base_upload_folder: str,
    max_age_hours: float | None = None,
) -> int:
    """
    Apaga JSONs de report mais velhos que max_age_hours.
    Retorna quantidade removida.
    """
    if max_age_hours is None:
        max_age_hours = float(
            os.environ.get("REPORT_TTL_HOURS", DEFAULT_REPORT_TTL_HOURS)
        )
    cutoff = time.time() - (max_age_hours * 3600)
    folder = _reports_dir(base_upload_folder)
    removed = 0
    for name in os.listdir(folder):
        if not name.endswith(".json"):
            continue
        path = os.path.join(folder, name)
        try:
            mtime = os.path.getmtime(path)
            if mtime < cutoff:
                os.remove(path)
                removed += 1
        except OSError:
            continue
    if removed:
        logger.info(
            "Limpeza de reports: %s arquivo(s) com idade > %sh removido(s)",
            removed,
            max_age_hours,
        )
    return removed
