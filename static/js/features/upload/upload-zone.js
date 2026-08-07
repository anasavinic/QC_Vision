/**
 * Upload zone — feature orchestration (DOM / states).
 * Depends on: QCUploadConstants, QCFormat, QCFlashes, QCUploadApi, QCToast, QCLoading
 */
(function () {
  "use strict";

  var C = window.QCUploadConstants || {};
  var MSG = C.MESSAGES || {};

  function isXlsx(file) {
    if (!file) return false;
    var ext = QCFormat.extensionOf(file.name);
    if (ext === (C.EXT || "xlsx")) return true;
    return (file.type || "") === C.XLSX_MIME;
  }

  function init() {
    var form = document.getElementById("qc-upload-form");
    if (!form) return;

    var dropzone = form.querySelector("[data-qc-dropzone]");
    var input = form.querySelector("#file");
    var pickBtn = form.querySelector("[data-qc-pick]");
    var removeBtn = form.querySelector("[data-qc-remove]");
    var submitBtn = form.querySelector("[data-qc-submit]");
    var nameEl = form.querySelector("[data-qc-filename]");
    var sizeEl = form.querySelector("[data-qc-filesize]");
    var extEl = form.querySelector("[data-qc-fileext]");
    var progressBar = form.querySelector("[data-qc-progress-bar]");
    var progressLabel = form.querySelector("[data-qc-progress-label]");
    var statusEl = form.querySelector("[data-qc-status]");

    var selectedFile = null;
    var busy = false;

    function setStatus(text, state) {
      if (!statusEl) return;
      statusEl.textContent = text || "";
      statusEl.dataset.state = state || "";
    }

    function setState(state) {
      if (!dropzone) return;
      dropzone.classList.remove(
        "is-dragover",
        "is-ready",
        "is-uploading",
        "is-processing",
        "is-success",
        "is-error"
      );
      if (state && state !== "idle") dropzone.classList.add("is-" + state);
      dropzone.dataset.state = state || "idle";
    }

    function clearFile() {
      selectedFile = null;
      if (input) input.value = "";
      if (nameEl) nameEl.textContent = "";
      if (sizeEl) sizeEl.textContent = "";
      if (extEl) extEl.textContent = "FILE";
      if (progressBar) progressBar.style.width = "0%";
      if (progressLabel) progressLabel.textContent = "";
      if (submitBtn) submitBtn.disabled = true;
      setState("idle");
      setStatus("");
    }

    function restoreReadySoon() {
      window.setTimeout(function () {
        if (selectedFile) {
          setState("ready");
          setStatus(MSG.ready || "Arquivo pronto para processar.");
          if (submitBtn) submitBtn.disabled = false;
        } else {
          clearFile();
        }
      }, 1200);
    }

    function acceptFile(file) {
      if (!file) return;
      if (!isXlsx(file)) {
        if (window.QCToast) {
          QCToast.warning({
            title: "Formato inválido",
            description: MSG.invalidFormat,
          });
        }
        clearFile();
        setState("error");
        setStatus("Formato inválido. Use .xlsx.", "error");
        window.setTimeout(function () {
          setState("idle");
          setStatus("");
        }, 1600);
        return;
      }
      if (file.size === 0) {
        if (window.QCToast) {
          QCToast.error({ title: "Arquivo vazio", description: MSG.emptyFile });
        }
        clearFile();
        return;
      }

      selectedFile = file;
      if (nameEl) nameEl.textContent = file.name;
      if (sizeEl) sizeEl.textContent = QCFormat.formatBytes(file.size);
      if (extEl) extEl.textContent = QCFormat.extensionOf(file.name) || "xlsx";
      if (submitBtn) submitBtn.disabled = false;
      if (progressBar) progressBar.style.width = "0%";
      setState("ready");
      setStatus(MSG.ready);
    }

    function navigateToResponse(xhr) {
      var url = xhr.responseURL || form.action;
      try {
        document.open();
        document.write(xhr.responseText);
        document.close();
        if (url && window.history && window.history.replaceState) {
          window.history.replaceState({}, "", url);
        }
      } catch (err) {
        window.location.href = url;
      }
    }

    function finishWithError(message) {
      busy = false;
      if (window.QCLoading) QCLoading.hide();
      setState("error");
      setStatus(message || "Falha no upload.", "error");
      if (window.QCToast) {
        QCToast.error({
          title: "Falha no upload",
          description: message || "Não foi possível enviar o arquivo.",
        });
      }
      restoreReadySoon();
    }

    function submitUpload(event) {
      if (event) event.preventDefault();
      if (busy) return;
      if (!selectedFile) {
        if (window.QCToast) {
          QCToast.warning({
            title: "Selecione um arquivo",
            description: MSG.selectFile,
          });
        }
        return;
      }

      busy = true;
      if (submitBtn) submitBtn.disabled = true;
      setState("uploading");
      setStatus(MSG.sending);
      if (progressBar) progressBar.style.width = "0%";
      if (progressLabel) progressLabel.textContent = "0%";
      if (window.QCLoading) QCLoading.show(MSG.sending);

      QCUploadApi.uploadSpreadsheet({
        url: form.action,
        file: selectedFile,
        onProgress: function (pct) {
          if (progressBar) progressBar.style.width = pct + "%";
          if (progressLabel) progressLabel.textContent = pct + "%";
          if (pct >= 100) {
            setState("processing");
            setStatus(MSG.processing);
            if (window.QCLoading) {
              QCLoading.update(MSG.reading);
              window.setTimeout(function () {
                if (busy) QCLoading.update(MSG.validating);
              }, 700);
              window.setTimeout(function () {
                if (busy) QCLoading.update(MSG.processingData);
              }, 1500);
            }
          }
        },
        onUploadComplete: function () {
          setState("processing");
          setStatus(MSG.processing);
          if (progressBar) progressBar.style.width = "100%";
          if (progressLabel) progressLabel.textContent = "100%";
        },
        onError: function () {
          finishWithError(MSG.networkFail);
        },
        onDone: function (res) {
          var html = res.responseText;
          var flashes = QCFlashes.parseFromHtml(html);
          var looksLikeHome =
            /\/home\/?$/.test(res.responseURL || "") ||
            (html.indexOf('id="qc-upload-form"') !== -1 &&
              html.indexOf("Limpeza e validação") === -1);

          if (
            res.status >= 200 &&
            res.status < 300 &&
            !looksLikeHome &&
            flashes.length === 0
          ) {
            busy = false;
            if (window.QCLoading) QCLoading.hide();
            setState("success");
            setStatus(MSG.success, "success");
            if (window.QCToast) {
              QCToast.success({
                title: "Upload concluído",
                description: "Abrindo o resultado da validação...",
                duration: 2500,
              });
            }
            window.setTimeout(function () {
              navigateToResponse(res.xhr);
            }, 700);
            return;
          }

          busy = false;
          if (window.QCLoading) QCLoading.hide();
          setState("error");
          setStatus(MSG.processFail, "error");
          if (flashes.length) {
            QCFlashes.showToasts(flashes);
          } else if (window.QCToast) {
            QCToast.error({
              title: "Não foi possível processar",
              description: MSG.modelHint,
            });
          }
          restoreReadySoon();
        },
      });
    }

    function openPicker() {
      if (!busy && !selectedFile && input) input.click();
    }

    if (pickBtn) {
      pickBtn.addEventListener("click", function (e) {
        e.preventDefault();
        e.stopPropagation();
        openPicker();
      });
    }

    if (dropzone) {
      dropzone.addEventListener("click", function (e) {
        if (busy || selectedFile) return;
        if (e.target.closest("[data-qc-pick]")) return;
        openPicker();
      });
      dropzone.addEventListener("keydown", function (e) {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          openPicker();
        }
      });
      ["dragenter", "dragover"].forEach(function (evt) {
        dropzone.addEventListener(evt, function (e) {
          e.preventDefault();
          e.stopPropagation();
          if (busy || selectedFile) return;
          dropzone.classList.add("is-dragover");
        });
      });
      ["dragleave", "drop"].forEach(function (evt) {
        dropzone.addEventListener(evt, function (e) {
          e.preventDefault();
          e.stopPropagation();
          dropzone.classList.remove("is-dragover");
        });
      });
      dropzone.addEventListener("drop", function (e) {
        if (busy) return;
        var file =
          e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files[0];
        if (!file) return;
        if (input) {
          try {
            var dt = new DataTransfer();
            dt.items.add(file);
            input.files = dt.files;
          } catch (err) {
            /* ignore */
          }
        }
        acceptFile(file);
      });
    }

    if (removeBtn) {
      removeBtn.addEventListener("click", function (e) {
        e.preventDefault();
        e.stopPropagation();
        if (!busy) clearFile();
      });
    }

    if (input) input.addEventListener("change", function () {
      var file = input.files && input.files[0];
      if (!file) clearFile();
      else acceptFile(file);
    });

    form.addEventListener("submit", submitUpload);
    clearFile();
  }

  document.addEventListener("DOMContentLoaded", init);
})();
