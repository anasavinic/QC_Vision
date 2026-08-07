/**
 * Upload feature constants.
 */
(function (global) {
  "use strict";

  global.QCUploadConstants = {
    XLSX_MIME:
      "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    EXT: "xlsx",
    MESSAGES: {
      invalidFormat: "Envie um arquivo .xlsx (planilha Excel).",
      emptyFile: "O arquivo selecionado não contém dados.",
      selectFile: "Escolha a planilha .xlsx antes de processar.",
      sending: "Enviando arquivo...",
      processing: "Processando planilha...",
      reading: "Lendo planilha...",
      validating: "Validando colunas...",
      processingData: "Processando dados...",
      success: "Planilha enviada com sucesso.",
      processFail: "Não foi possível processar a planilha.",
      modelHint:
        "Verifique se a planilha segue o modelo esperado (aba BRQC Analises).",
      networkFail: "Falha de rede ao enviar o arquivo.",
      ready: "Arquivo pronto para processar.",
    },
  };
})(window);
