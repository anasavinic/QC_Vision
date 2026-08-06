#!/bin/sh
set -e

echo "[entrypoint] QC Vision — preparando runtime..."

UPLOAD_FOLDER="${UPLOAD_FOLDER:-/app/uploads}"
MPLCONFIGDIR="${MPLCONFIGDIR:-/tmp/matplotlib}"

mkdir -p "$UPLOAD_FOLDER" "$MPLCONFIGDIR"
export MPLCONFIGDIR

echo "[entrypoint] UPLOAD_FOLDER=$UPLOAD_FOLDER"
echo "[entrypoint] PORT=${PORT:-8080}"
echo "[entrypoint] auth via QC_USERNAME/QC_PASSWORD (env)"

WORKERS="${WEB_CONCURRENCY:-2}"
TIMEOUT="${GUNICORN_TIMEOUT:-120}"
PORT="${PORT:-8080}"

echo "[entrypoint] iniciando gunicorn em 0.0.0.0:${PORT} (workers=${WORKERS})"
exec gunicorn \
  --bind "0.0.0.0:${PORT}" \
  --workers "${WORKERS}" \
  --timeout "${TIMEOUT}" \
  --access-logfile "-" \
  --error-logfile "-" \
  --capture-output \
  "app:app"
