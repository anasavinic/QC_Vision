/**
 * Flash message helpers (Flask → Toast).
 */
(function (global) {
  "use strict";

  function parseFlashesFromHtml(html) {
    try {
      var doc = new DOMParser().parseFromString(html, "text/html");
      var node = doc.getElementById("qc-flashes");
      if (!node) return [];
      var items = JSON.parse(node.textContent || "[]");
      return Array.isArray(items) ? items : [];
    } catch (err) {
      return [];
    }
  }

  function showFlashToasts(items) {
    if (!global.QCToast || !items || !items.length) return;
    items.forEach(function (item) {
      var category = (item && item.category) || "danger";
      var message = (item && item.message) || "";
      if (!message) return;
      var type =
        category === "danger" || category === "error"
          ? "error"
          : category === "warning"
            ? "warning"
            : category === "success"
              ? "success"
              : "info";
      global.QCToast[type]({
        title:
          type === "error"
            ? "Não foi possível processar"
            : type === "warning"
              ? "Atenção"
              : "Informação",
        description: message,
        duration: type === "error" ? 9000 : 5500,
      });
    });
  }

  global.QCFlashes = {
    parseFromHtml: parseFlashesFromHtml,
    showToasts: showFlashToasts,
  };
})(window);
