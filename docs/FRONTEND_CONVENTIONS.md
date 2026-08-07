# Convenções do frontend — QC Vision

Stack: Flask + Jinja2 + CSS + JavaScript vanilla (sem bundler).

## Feature First

| Local | Conteúdo |
|-------|----------|
| `templates/features/<feature>/` | Páginas e partials **específicos** da feature |
| `static/css/features/` | Estilos só da feature |
| `static/js/features/<feature>/` | JS só da tela |
| `templates/components/ui/` | Design System — **somente** reutilizáveis genéricos |
| `templates/layouts/` | Shell da aplicação (base, navbar, footer) |

Features atuais: `auth`, `upload`, `validation`, `dashboard`.

## Nomes de arquivos

- Páginas: `kebab` ou nome curto (`home.html`, `login.html`, `analistas.html`)
- Partials: prefixo `_` (`_dropzone.html`, `_filters.html`)
- CSS/JS: `kebab-case.css` / `kebab-case.js`
- Uma responsabilidade principal por arquivo; alvo &lt; ~300 linhas

## Classes CSS

- Design System: prefixo `qc-` (`qc-btn`, `qc-card`, `qc-toast`)
- Dashboard (feature): prefixo `dash-` (`dash-section`, `dash-filters`)
- Tokens: sempre `var(--qc-*)` — sem cores/sombras/radius hardcoded nos componentes

## JavaScript

- APIs globais no namespace `QC*`: `QCToast`, `QCLoading`, `QCModal`, `QCFormat`, `QCFlashes`, `QCUploadApi`, `QCUploadConstants`
- Pastas:
  - `js/ui/` — componentes reutilizáveis
  - `js/utils/` — helpers puros
  - `js/constants/` — constantes
  - `js/services/` — comunicação HTTP
  - `js/features/` — orquestração de tela
- Sem bundler: ordem de `<script>` no layout / `{% block scripts %}`

## Ordem de CSS em `layouts/base.html`

1. `styles/variables` → `typography` → `spacing` → `animations` → `base`
2. `ui/*` (design system)
3. `features/*` (upload, dashboard, validation)

## Ordem de JS

1. `js/ui/toast|loading|modal` (globais no base)
2. No block da feature: `constants` → `utils` → `services` → `features/...`

## Includes e macros

Qualquer repetição visual vira include/macro em `components/ui` ou partial em `features/<x>/`.
Páginas não reimplementam Card, Button, Alert, PageHeader, TableContainer, Toast, Loading, Modal, EmptyState, Badge.
