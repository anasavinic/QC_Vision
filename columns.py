"""
Mapeamento único dos nomes de coluna da planilha QC.

Os literais abaixo são EXATAMENTE como o pandas/openpyxl lê a aba
"BRQC Analises" (conferido com repr() na planilha real).

Não espalhe strings de nome de coluna pelo restante do código —
importe as constantes daqui.
"""

from __future__ import annotations

# Aba principal (a segunda, "Legenda dos Status", não é usada na limpeza)
SHEET_NAME = "BRQC Analises"

# --- Colunas usadas na limpeza / validação (nomes literais da planilha) ---

COL_KA = "KA"
COL_TRIGGER_CANCELAMENTO = "Trigger Cancelamento"
COL_WORKFLOW_STATUS = "Workflow status"
COL_TIPO_QC = "Tipo de QC"
COL_DIA_HORARIO_ANALISE = "Dia/Horário da análise"
COL_STATUS_ANALISE = "Status da Análise"
COL_ANALISTA_BRQC = "Analista BRQC"
COL_TEMPO = "Tempo"
COL_QTD_PENDENCIAS = "Qtd de Pendências"
COL_QTD_REJEITADOS = "Qtd de itens Rejeitados"
# ATENÇÃO: na planilha real NÃO há acento em "pendencia" (coluna AH).
COL_QTD_PENDENCIA_CORRIGIDA = "Qtd de itens com pendencia corrigida"
COL_SITE_ID = "Site ID"
COL_DU_CODE = "DU Code"

# Colunas exibidas nos alertas da tela de validação (ordem de apresentação)
ALERT_COLS_TEMPO_VAZIO: list[str] = [
    COL_SITE_ID,
    COL_ANALISTA_BRQC,
    COL_DU_CODE,
    COL_TIPO_QC,
    COL_WORKFLOW_STATUS,
    COL_TEMPO,
    COL_DIA_HORARIO_ANALISE,
    COL_STATUS_ANALISE,
]

ALERT_COLS_TEMPO_ABAIXO: list[str] = [
    COL_ANALISTA_BRQC,
    COL_DU_CODE,
    COL_TIPO_QC,
    COL_WORKFLOW_STATUS,
    COL_TEMPO,
    COL_DIA_HORARIO_ANALISE,
    COL_STATUS_ANALISE,
]

ALERT_COLS_PROCESSING: list[str] = [
    COL_KA,
    COL_DU_CODE,
    COL_TRIGGER_CANCELAMENTO,
    COL_WORKFLOW_STATUS,
    COL_TIPO_QC,
    COL_DIA_HORARIO_ANALISE,
    COL_STATUS_ANALISE,
    COL_ANALISTA_BRQC,
]

# Lista usada na validação de presença (ordem estável para mensagens de erro)
REQUIRED_COLUMNS: list[str] = [
    COL_KA,
    COL_TRIGGER_CANCELAMENTO,
    COL_WORKFLOW_STATUS,
    COL_TIPO_QC,
    COL_DIA_HORARIO_ANALISE,
    COL_STATUS_ANALISE,
    COL_ANALISTA_BRQC,
    COL_TEMPO,
    COL_QTD_PENDENCIAS,
    COL_QTD_REJEITADOS,
    COL_QTD_PENDENCIA_CORRIGIDA,
]

# Alias legado (mesmo conteúdo) — preferir REQUIRED_COLUMNS
EXPECTED_COLUMNS = REQUIRED_COLUMNS
