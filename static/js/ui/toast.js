/**
 * QCToast — global notification queue.
 * Usage: QCToast.success({ title, description }) / error / warning / info / show
 */
(function (global) {
  "use strict";

  var HOST_ID = "qc-toast-host";
  var DEFAULT_DURATION = 5500;
  var LEAVE_MS = 220;

  var TYPE_META = {
    success: {
      label: "Sucesso",
      icon:
        '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M20 6 9 17l-5-5"/></svg>',
    },
    error: {
      label: "Erro",
      icon:
        '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M15 9l-6 6M9 9l6 6"/></svg>',
    },
    warning: {
      label: "Atenção",
      icon:
        '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M12 9v4m0 4h.01"/><path d="M10.3 3.9 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z"/></svg>',
    },
    info: {
      label: "Info",
      icon:
        '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M12 8h.01M11 12h1v4h1"/></svg>',
    },
  };

  var FLASH_MAP = {
    danger: "error",
    error: "error",
    success: "success",
    warning: "warning",
    info: "info",
    primary: "info",
    secondary: "info",
  };

  function host() {
    return document.getElementById(HOST_ID);
  }

  function normalize(opts) {
    if (typeof opts === "string") {
      return { description: opts };
    }
    return opts || {};
  }

  function dismiss(el) {
    if (!el || el.classList.contains("is-leaving")) return;
    el.classList.remove("is-visible");
    el.classList.add("is-leaving");
    window.setTimeout(function () {
      if (el.parentNode) el.parentNode.removeChild(el);
    }, LEAVE_MS);
  }

  function show(options) {
    var opts = normalize(options);
    var type = TYPE_META[opts.type] ? opts.type : "info";
    var meta = TYPE_META[type];
    var root = host();
    if (!root) return null;

    var title = opts.title || meta.label;
    var description = opts.description || "";
    var duration =
      typeof opts.duration === "number" ? opts.duration : DEFAULT_DURATION;

    var el = document.createElement("div");
    el.className = "qc-toast qc-toast--" + type;
    el.setAttribute("role", type === "error" ? "alert" : "status");
    el.innerHTML =
      '<div class="qc-toast__icon">' +
      meta.icon +
      "</div>" +
      '<div class="qc-toast__body">' +
      '<p class="qc-toast__title"></p>' +
      (description ? '<p class="qc-toast__desc"></p>' : "") +
      "</div>" +
      '<button type="button" class="qc-toast__close" aria-label="Fechar">' +
      '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M18 6 6 18M6 6l12 12"/></svg>' +
      "</button>";

    el.querySelector(".qc-toast__title").textContent = title;
    var descEl = el.querySelector(".qc-toast__desc");
    if (descEl) descEl.textContent = description;

    el.querySelector(".qc-toast__close").addEventListener("click", function () {
      dismiss(el);
    });

    root.appendChild(el);
    requestAnimationFrame(function () {
      el.classList.add("is-visible");
    });

    if (duration > 0) {
      window.setTimeout(function () {
        dismiss(el);
      }, duration);
    }

    return el;
  }

  function typed(type) {
    return function (options) {
      var opts = normalize(options);
      opts.type = type;
      return show(opts);
    };
  }

  function bootFromFlashes() {
    var node = document.getElementById("qc-flashes");
    if (!node) return;
    var items;
    try {
      items = JSON.parse(node.textContent || "[]");
    } catch (err) {
      return;
    }
    if (!Array.isArray(items)) return;

    items.forEach(function (item) {
      var category = (item && item.category) || "info";
      var message = (item && item.message) || "";
      if (!message) return;
      var type = FLASH_MAP[category] || "info";
      var titles = {
        error: "Não foi possível processar",
        warning: "Atenção",
        success: "Sucesso",
        info: "Informação",
      };
      show({
        type: type,
        title: titles[type] || "Informação",
        description: message,
        duration: type === "error" ? 9000 : DEFAULT_DURATION,
      });
    });
  }

  global.QCToast = {
    show: show,
    success: typed("success"),
    error: typed("error"),
    warning: typed("warning"),
    info: typed("info"),
    dismiss: dismiss,
    bootFromFlashes: bootFromFlashes,
  };

  document.addEventListener("DOMContentLoaded", bootFromFlashes);
})(window);
