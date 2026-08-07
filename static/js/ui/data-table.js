/**
 * QCDataTable — sticky header, continuous scroll, search, column resize.
 * No pagination: all matching rows stay visible inside the scroll frame.
 */
(function (global) {
  "use strict";

  var NARROW_RE =
    /status|a[cç][aã]o|^id$|site id|tipo de qc|dias|data|hora/i;
  var WIDE_RE =
    /analista|nome|template|motivo|detalhe|envolvidos|regra|produto|descri/i;
  var NUM_RE =
    /quantidade|qtd|m[eé]dia|media|tempo|removidas|itens|pend[eê]ncias|valor|min\)|%/i;

  function columnSize(th) {
    if (th.classList.contains("text-end")) return "num";
    var label = (th.textContent || "").replace(/\s+/g, " ").trim();
    if (NUM_RE.test(label)) return "num";
    if (NARROW_RE.test(label)) return "sm";
    if (WIDE_RE.test(label)) return "lg";
    return "md";
  }

  function applyColumnHints(table) {
    var headers = table.querySelectorAll("thead th");
    var rows = table.querySelectorAll("tbody tr");
    headers.forEach(function (th, colIdx) {
      var size = columnSize(th);
      th.classList.add("qc-dt__col", "qc-dt__col--" + size);
      if (size === "num") th.classList.add("text-end");

      rows.forEach(function (tr) {
        var cell = tr.children[colIdx];
        if (!cell) return;
        cell.classList.add("qc-dt__col", "qc-dt__col--" + size);
        if (size === "num") cell.classList.add("text-end");
      });
    });
  }

  function initOne(root) {
    if (!root || root.dataset.ready === "1") return;
    root.dataset.ready = "1";

    var table = root.querySelector(".qc-dt__table");
    var tbody = table && table.querySelector("tbody");
    var search = root.querySelector("[data-qc-dt-search]");
    var countEl = root.querySelector("[data-qc-dt-count]");
    var emptyEl = root.querySelector("[data-qc-dt-empty]");

    if (!tbody) return;

    var allRows = Array.prototype.slice.call(tbody.querySelectorAll("tr"));
    applyColumnHints(table);

    function visibleRows() {
      var q = ((search && search.value) || "").trim().toLowerCase();
      return allRows.filter(function (tr) {
        if (tr.dataset.qcDtIgnore === "1") return false;
        if (!q) return true;
        return (tr.textContent || "").toLowerCase().indexOf(q) !== -1;
      });
    }

    function render() {
      var rows = visibleRows();
      var total = rows.length;
      var matchSet = Object.create(null);
      rows.forEach(function (tr, i) {
        matchSet[allRows.indexOf(tr)] = i;
      });

      allRows.forEach(function (tr, idx) {
        var order = matchSet[idx];
        var match = order !== undefined;
        tr.classList.toggle("is-hidden", !match);
        if (match) {
          tr.classList.toggle("qc-dt__row--alt", order % 2 === 1);
        } else {
          tr.classList.remove("qc-dt__row--alt");
        }
      });

      if (countEl) {
        countEl.textContent =
          total === 1 ? "1 registro" : total + " registros";
      }
      if (emptyEl) emptyEl.hidden = total > 0;
      if (table) table.style.display = total > 0 ? "" : "none";
    }

    if (search) {
      search.addEventListener("input", render);
    }

    // Column resize
    var headers = table.querySelectorAll("thead th");
    headers.forEach(function (th) {
      th.classList.add("qc-dt__th");
      var handle = document.createElement("span");
      handle.className = "qc-dt__resizer";
      handle.setAttribute("aria-hidden", "true");
      th.appendChild(handle);

      handle.addEventListener("mousedown", function (e) {
        e.preventDefault();
        e.stopPropagation();
        handle.classList.add("is-active");
        var startX = e.pageX;
        var startW = th.offsetWidth;

        function onMove(ev) {
          var w = Math.max(56, startW + (ev.pageX - startX));
          th.style.width = w + "px";
          th.style.minWidth = w + "px";
          th.style.maxWidth = "none";
        }
        function onUp() {
          handle.classList.remove("is-active");
          document.removeEventListener("mousemove", onMove);
          document.removeEventListener("mouseup", onUp);
        }
        document.addEventListener("mousemove", onMove);
        document.addEventListener("mouseup", onUp);
      });
    });

    render();
  }

  function boot() {
    document.querySelectorAll("[data-qc-datatable]").forEach(initOne);
  }

  global.QCDataTable = { init: boot, initOne: initOne };
  document.addEventListener("DOMContentLoaded", boot);
})(window);
