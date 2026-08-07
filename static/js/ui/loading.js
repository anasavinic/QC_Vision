/**
 * QCLoading — blocking overlay with customizable message.
 * Usage: QCLoading.show("Lendo planilha..."); QCLoading.update("..."); QCLoading.hide();
 */
(function (global) {
  "use strict";

  var ROOT_ID = "qc-loading";
  var MSG_ID = "qc-loading-message";
  var DEFAULT_MESSAGE = "Processando...";

  function root() {
    return document.getElementById(ROOT_ID);
  }

  function messageEl() {
    return document.getElementById(MSG_ID);
  }

  function update(message) {
    var el = messageEl();
    if (el) {
      el.textContent = message || DEFAULT_MESSAGE;
    }
  }

  function show(message) {
    var el = root();
    if (!el) return;
    update(message);
    el.classList.add("is-open");
    el.setAttribute("aria-hidden", "false");
    document.documentElement.classList.add("qc-loading-active");
  }

  function hide() {
    var el = root();
    if (!el) return;
    el.classList.remove("is-open");
    el.setAttribute("aria-hidden", "true");
    document.documentElement.classList.remove("qc-loading-active");
  }

  global.QCLoading = {
    show: show,
    update: update,
    hide: hide,
  };
})(window);
