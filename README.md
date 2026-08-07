# QC Vision

Aplicação Flask para limpeza, validação e dashboards de planilhas de QC (BRQC).

## Arquitetura

| Camada | Tecnologia |
|--------|------------|
| Web | Flask + Flask-Login + Jinja2/Bootstrap |
| Dados | pandas + openpyxl |
| Gráficos | matplotlib |
| Autenticação | Variáveis de ambiente (`QC_USERNAME` / `QC_PASSWORD`) |
| Produção | Gunicorn em container Docker |
| Deploy | Railway via `railway.json` + Dockerfile |

Estrutura principal:

```text
/
├── app.py
├── cleaning.py / validation.py / dashboard_*.py / columns.py
├── docs/
│   └── FRONTEND_CONVENTIONS.md   # Feature First + Design System
├── templates/
│   ├── layouts/                  # base, navbar, footer
│   ├── components/
│   │   ├── ui/                   # Design System (Card, Toast, Modal…)
│   │   └── charts/
│   └── features/                 # auth, upload, validation, dashboard
├── static/
│   ├── css/
│   │   ├── styles/               # variables, typography, spacing, animations, base
│   │   ├── ui/                   # CSS do Design System
│   │   └── features/             # upload, dashboard, validation
│   └── js/
│       ├── constants/ utils/ services/ ui/
│       └── features/upload/
├── uploads/
├── Dockerfile / docker-compose.yml / railway.json
├── requirements.txt
└── README.md
```

## Variáveis de ambiente

Copie o exemplo e ajuste:

```bash
cp .env.example .env
```

| Variável | Obrigatória | Descrição |
|----------|-------------|-----------|
| `SECRET_KEY` | Sim (prod) | Chave de sessão Flask |
| `PORT` | Não | Porta HTTP (Railway injeta automaticamente) |
| `FLASK_ENV` | Não | `production` ou `development` |
| `LOG_LEVEL` | Não | `INFO`, `DEBUG`, etc. |
| `UPLOAD_FOLDER` | Não | Pasta de uploads |
| `QC_USERNAME` | Não | Usuário de login (padrão: `admin`) |
| `QC_PASSWORD` | Não | Senha de login (padrão: `QCVision2026!`) |
| `REPORT_TTL_HOURS` | Não | Idade máxima (h) dos JSON de report em disco antes da limpeza automática (padrão: 24) |
| `WEB_CONCURRENCY` | Não | Workers do Gunicorn |
| `GUNICORN_TIMEOUT` | Não | Timeout (s) — planilhas grandes |
| `MAX_UPLOAD_MB` | Não | Limite de upload |

## Executar localmente (sem Docker)

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
set FLASK_ENV=development
set SECRET_KEY=dev-local
python app.py
```

Acesse `http://127.0.0.1:5000`.

Login padrão: `admin` / `QCVision2026!` (ou o valor de `QC_USERNAME` / `QC_PASSWORD`).

## Executar localmente com Docker

Requisito: Docker Desktop / Docker Engine + Compose v2.

```bash
cp .env.example .env
# Edite SECRET_KEY e QC_PASSWORD no .env

docker compose up --build
```

Acesse `http://127.0.0.1:8080` (ou a `PORT` do `.env` no host).

Comandos úteis:

```bash
docker compose up --build -d    # background
docker compose logs -f web      # logs
docker compose down             # para
```

O Compose usa o mesmo `Dockerfile` do Railway, sobe Gunicorn e monta volume para `uploads/`.

## Comando de inicialização (produção)

Dentro do container:

```bash
./entrypoint.sh
```

Equivalente efetivo:

```bash
gunicorn --bind 0.0.0.0:$PORT --workers $WEB_CONCURRENCY --timeout $GUNICORN_TIMEOUT app:app
```

Healthcheck: `GET /health` → `{"status":"ok","service":"qc-vision"}`.

## Deploy no Railway (config-as-code)

O repositório já inclui `railway.json` e `Dockerfile`. O Railway identifica o serviço assim:

1. Builder: `DOCKERFILE` (`railway.json` → `build.builder`)
2. Dockerfile: `Dockerfile`
3. Start: `./entrypoint.sh` (Gunicorn em `0.0.0.0:$PORT`)
4. Healthcheck: `/health`

### Passos

1. Crie um projeto no [Railway](https://railway.app) e conecte o repositório Git.
2. Confirme que o serviço usa o root do repo (onde está `railway.json`).
3. Defina as variáveis de ambiente no painel (ou via CLI), no mínimo:
   - `SECRET_KEY` (obrigatória)
   - `QC_USERNAME` / `QC_PASSWORD` (recomendado trocar o padrão)
4. Faça o deploy. O Railway injeta `PORT`; o entrypoint já respeita essa variável.

Nenhuma configuração obrigatória de build/start depende da UI: está em `railway.json` + `Dockerfile`.

### Persistência no Railway

O filesystem do container é **efêmero**. Uploads em `/app/uploads` são perdidos em redeploy, salvo se você anexar um **Volume** no Railway apontando para esse caminho. Não há banco de dados.

## Logs

Logs vão para stdout/stderr (visíveis no Railway e em `docker compose logs`):

- boot da app (`FLASK_ENV`, pastas, auth=env)
- access/error do Gunicorn
- diagnósticos de colunas do dashboard (`repr`)

Ajuste com `LOG_LEVEL=DEBUG` se necessário.
