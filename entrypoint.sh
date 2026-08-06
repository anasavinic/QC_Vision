#!/bin/sh
set -eu

echo "[entrypoint] QC Vision - preparando runtime..."

UPLOAD_FOLDER="${UPLOAD_FOLDER:-/app/uploads}"
MPLCONFIGDIR="${MPLCONFIGDIR:-/tmp/matplotlib}"
PORT="${PORT:-8080}"
WORKERS="${WEB_CONCURRENCY:-2}"
TIMEOUT="${GUNICORN_TIMEOUT:-120}"

# PORT deve ser numerico (Railway injeta dinamicamente)
case "$PORT" in
  ''|*[!0-9]*)
    echo "[entrypoint] ERRO: PORT invalida: '$PORT'" >&2
    exit 1
    ;;
esac

mkdir -p "$UPLOAD_FOLDER" "$MPLCONFIGDIR"
export MPLCONFIGDIR
export MPLBACKEND="${MPLBACKEND:-Agg}"

echo "[entrypoint] UPLOAD_FOLDER=$UPLOAD_FOLDER"
echo "[entrypoint] PORT=$PORT workers=$WORKERS timeout=${TIMEOUT}s"
echo "[entrypoint] auth=QC_USERNAME/QC_PASSWORD (env)"

# SECRET_KEY obrigatoria em producao — falha cedo com mensagem clara
if [ "${FLASK_ENV:-production}" != "development" ] && [ "${FLASK_ENV:-}" != "dev" ]; then
  if [ -z "${SECRET_KEY:-}" ]; then
    echo "[entrypoint] ERRO: SECRET_KEY nao definida (obrigatoria em producao)." >&2
    exit 1
  fi
fi

echo "[entrypoint] iniciando gunicorn em 0.0.0.0:${PORT}"
exec gunicorn \
  --bind "0.0.0.0:${PORT}" \
  --workers "${WORKERS}" \
  --timeout "${TIMEOUT}" \
  --access-logfile "-" \
  --error-logfile "-" \
  --capture-output \
  "app:app"
