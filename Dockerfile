# Imagem oficial Python slim — adequada para Flask + pandas/matplotlib
FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    FLASK_ENV=production \
    PORT=8080 \
    UPLOAD_FOLDER=/app/uploads \
    MPLCONFIGDIR=/tmp/matplotlib \
    MPLBACKEND=Agg \
    LOG_LEVEL=INFO

# Dependências de sistema mínimas (matplotlib Agg + openpyxl/pandas)
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        libfreetype6 \
        libpng16-16 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Dependências Python primeiro (melhor cache de layers)
COPY requirements.txt .
RUN pip install --upgrade pip \
    && pip install -r requirements.txt

# Código da aplicação (somente o necessário — ver .dockerignore)
COPY app.py \
     cleaning.py \
     validation.py \
     columns.py \
     dashboard_metrics.py \
     dashboard_charts.py \
     report_store.py \
     entrypoint.sh \
     ./
COPY templates/ ./templates/
COPY static/ ./static/

RUN mkdir -p /app/uploads /tmp/matplotlib \
    && chmod +x /app/entrypoint.sh \
    && useradd --create-home --uid 10001 --shell /usr/sbin/nologin appuser \
    && chown -R appuser:appuser /app /tmp/matplotlib

USER appuser

EXPOSE 8080

# Railway injeta PORT; entrypoint usa ${PORT}
HEALTHCHECK --interval=30s --timeout=5s --start-period=25s --retries=3 \
  CMD python -c "import os,urllib.request; urllib.request.urlopen('http://127.0.0.1:%s/health' % os.environ.get('PORT','8080'), timeout=3)"

# CMD (não ENTRYPOINT) permite override fácil no Railway/compose
CMD ["./entrypoint.sh"]
