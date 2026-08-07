/**
 * QCModal — minimal reusable modal API for future screens.
 * Usage: QCModal.open({ title, body, confirmText }); QCModal.close();
 */
(function (global) {
  "use strict";

  var ROOT_ID = "qc-modal";

  function root() {
    return document.getElementById(ROOT_ID);
  }

  function close() {
    var el = root();
    if (!el) return;
    el.classList.remove("is-open");
    el.setAttribute("aria-hidden", "true");
  }

  function open(options) {
    var opts = options || {};
    var el = root();
    if (!el) return;

    var titleEl = el.querySelector("[data-qc-modal-title]");
    var bodyEl = el.querySelector("[data-qc-modal-body]");
    var confirmEl = el.querySelector("[data-qc-modal-confirm]");
    var cancelEl = el.querySelector("[data-qc-modal-cancel]");

    if (titleEl) titleEl.textContent = opts.title || "";
    if (bodyEl) {
      if (opts.html) {
        bodyEl.innerHTML = opts.html;
      } else {
        bodyEl.textContent = opts.body || "";
      }
    }
    if (confirmEl) {
      confirmEl.textContent = opts.confirmText || "OK";
      confirmEl.onclick = function () {
        if (typeof opts.onConfirm === "function") opts.onConfirm();
        close();
      };
    }
    if (cancelEl) {
      cancelEl.style.display = opts.hideCancel ? "none" : "";
      cancelEl.textContent = opts.cancelText || "Cancelar";
      cancelEl.onclick = function () {
        if (typeof opts.onCancel === "function") opts.onCancel();
        close();
      };
    }

    el.classList.add("is-open");
    el.setAttribute("aria-hidden", "false");
  }

  function bind() {
    var el = root();
    if (!el || el.dataset.bound === "1") return;
    el.dataset.bound = "1";

    el.addEventListener("click", function (event) {
      if (event.target === el) close();
    });

    var closeBtn = el.querySelector("[data-qc-modal-close]");
    if (closeBtn) {
      closeBtn.addEventListener("click", close);
    }

    document.addEventListener("keydown", function (event) {
      if (event.key === "Escape" && el.classList.contains("is-open")) {
        close();
      }
    });
  }

  document.addEventListener("DOMContentLoaded", bind);

  global.QCModal = {
    open: open,
    close: close,
  };
})(window);
