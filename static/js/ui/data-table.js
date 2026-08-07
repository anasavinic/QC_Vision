/**
 * QCDataTable — sticky header shell, search, pagination, column resize.
 */
(function (global) {
  "use strict";

  function initOne(root) {
    if (!root || root.dataset.ready === "1") return;
    root.dataset.ready = "1";

    var table = root.querySelector(".qc-dt__table");
    var tbody = table && table.querySelector("tbody");
    var search = root.querySelector("[data-qc-dt-search]");
    var countEl = root.querySelector("[data-qc-dt-count]");
    var emptyEl = root.querySelector("[data-qc-dt-empty]");
    var pageInfo = root.querySelector("[data-qc-dt-page-info]");
    var prevBtn = root.querySelector("[data-qc-dt-prev]");
    var nextBtn = root.querySelector("[data-qc-dt-next]");
    var pageSize = parseInt(root.getAttribute("data-page-size") || "25", 10) || 25;
    var page = 1;

    if (!tbody) return;

    var allRows = Array.prototype.slice.call(tbody.querySelectorAll("tr"));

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
      var pages = Math.max(1, Math.ceil(total / pageSize));
      if (page > pages) page = pages;
      var start = (page - 1) * pageSize;
      var end = start + pageSize;

      allRows.forEach(function (tr) {
        tr.style.display = "none";
      });
      rows.slice(start, end).forEach(function (tr) {
        tr.style.display = "";
      });

      if (countEl) {
        countEl.textContent =
          total === 1 ? "1 registro" : total + " registros";
      }
      if (emptyEl) emptyEl.hidden = total > 0;
      if (table) table.style.display = total > 0 ? "" : "none";

      if (pageInfo) {
        pageInfo.textContent =
          total === 0
            ? "—"
            : "Página " + page + " de " + pages;
      }
      if (prevBtn) prevBtn.disabled = page <= 1 || total === 0;
      if (nextBtn) nextBtn.disabled = page >= pages || total === 0;
    }

    if (search) {
      search.addEventListener("input", function () {
        page = 1;
        render();
      });
    }
    if (prevBtn) {
      prevBtn.addEventListener("click", function () {
        page -= 1;
        render();
      });
    }
    if (nextBtn) {
      nextBtn.addEventListener("click", function () {
        page += 1;
        render();
      });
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
          var w = Math.max(72, startW + (ev.pageX - startX));
          th.style.width = w + "px";
          th.style.minWidth = w + "px";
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
