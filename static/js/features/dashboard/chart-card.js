/**
 * QCChartCard — render Chart.js inside .qc-chart-card shells + exports.
 */
(function (global) {
  "use strict";

  var registry = {};

  function getCard(chartId) {
    return document.querySelector(
      '[data-qc-chart-card][data-chart-id="' + chartId + '"]'
    );
  }

  function showEmpty(card, empty) {
    var wrap = card.querySelector(".qc-chart-card__canvas-wrap");
    var emptyEl = card.querySelector("[data-qc-chart-empty]");
    if (wrap) wrap.hidden = !!empty;
    if (emptyEl) emptyEl.hidden = !empty;
  }

  function createChart(chartId, config) {
    if (typeof Chart === "undefined") {
      console.error("Chart.js não carregado");
      return null;
    }
    var card = getCard(chartId);
    var canvas = document.getElementById("chart-" + chartId);
    if (!card || !canvas) return null;

    var hasData =
      config &&
      config.data &&
      config.data.datasets &&
      config.data.datasets.some(function (ds) {
        return ds.data && ds.data.length;
      });

    if (!hasData) {
      showEmpty(card, true);
      return null;
    }
    showEmpty(card, false);

    if (registry[chartId]) {
      registry[chartId].destroy();
    }

    var chart = new Chart(canvas.getContext("2d"), config);
    registry[chartId] = chart;
    card._qcChartConfig = config;
    card._qcChartTitle =
      (card.querySelector(".qc-chart-card__title") || {}).textContent || chartId;
    bindCardActions(card, chartId);
    return chart;
  }

  function getChart(chartId) {
    return registry[chartId] || null;
  }

  function exportPng(chartId) {
    var chart = getChart(chartId);
    if (!chart) return;
    var title = (getCard(chartId)._qcChartTitle || chartId).replace(/\s+/g, "-");
    QCChartTheme.downloadDataUrl(
      title + ".png",
      chart.toBase64Image("image/png", 1)
    );
  }

  function exportSvg(chartId) {
    var chart = getChart(chartId);
    if (!chart) return;
    var png = chart.toBase64Image("image/png", 1);
    var w = chart.width || 800;
    var h = chart.height || 400;
    var title = (getCard(chartId)._qcChartTitle || chartId).replace(/\s+/g, "-");
    var svg =
      '<?xml version="1.0" encoding="UTF-8"?>\n' +
      '<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" ' +
      'width="' +
      w +
      '" height="' +
      h +
      '" viewBox="0 0 ' +
      w +
      " " +
      h +
      '">' +
      '<image width="' +
      w +
      '" height="' +
      h +
      '" xlink:href="' +
      png +
      '"/></svg>';
    var blob = new Blob([svg], { type: "image/svg+xml;charset=utf-8" });
    QCChartTheme.downloadBlob(title + ".svg", blob);
  }

  function exportXlsx(chartId) {
    var chart = getChart(chartId);
    if (!chart || typeof XLSX === "undefined") {
      // Fallback CSV
      if (!chart) return;
      var rows = [["serie", "categoria", "valor"]];
      var labels = chart.data.labels || [];
      (chart.data.datasets || []).forEach(function (ds) {
        (ds.data || []).forEach(function (val, i) {
          rows.push([ds.label || "", labels[i] || String(i), val]);
        });
      });
      var csv = rows
        .map(function (r) {
          return r
            .map(function (c) {
              return '"' + String(c).replace(/"/g, '""') + '"';
            })
            .join(";");
        })
        .join("\n");
      QCChartTheme.downloadBlob(
        (getCard(chartId)._qcChartTitle || chartId) + ".csv",
        new Blob(["\ufeff" + csv], { type: "text/csv;charset=utf-8" })
      );
      return;
    }
    var aoa = [["Série", "Categoria", "Valor"]];
    var labels2 = chart.data.labels || [];
    (chart.data.datasets || []).forEach(function (ds) {
      (ds.data || []).forEach(function (val, i) {
        aoa.push([ds.label || "", labels2[i] || String(i), val]);
      });
    });
    var wb = XLSX.utils.book_new();
    var ws = XLSX.utils.aoa_to_sheet(aoa);
    XLSX.utils.book_append_sheet(wb, ws, "Dados");
    XLSX.writeFile(
      wb,
      (getCard(chartId)._qcChartTitle || chartId).replace(/\s+/g, "-") + ".xlsx"
    );
  }

  function resetZoom(chartId) {
    var chart = getChart(chartId);
    if (chart && typeof chart.resetZoom === "function") chart.resetZoom();
  }

  var expandChart = null;

  function expand(chartId) {
    var chart = getChart(chartId);
    var card = getCard(chartId);
    var modal = document.getElementById("qc-chart-expand");
    var canvas = document.getElementById("qc-chart-expand-canvas");
    var titleEl = document.getElementById("qc-chart-expand-title");
    if (!chart || !modal || !canvas || !card) return;

    titleEl.textContent = card._qcChartTitle || chartId;
    modal.classList.add("is-open");
    modal.setAttribute("aria-hidden", "false");

    if (expandChart) {
      expandChart.destroy();
      expandChart = null;
    }
    // Keep options (with formatters); clone data so axes stay independent
    var src = card._qcChartConfig || chart.config;
    expandChart = new Chart(canvas.getContext("2d"), {
      type: src.type,
      data: JSON.parse(JSON.stringify(src.data)),
      options: src.options,
    });
  }

  function closeExpand() {
    var modal = document.getElementById("qc-chart-expand");
    if (modal) {
      modal.classList.remove("is-open");
      modal.setAttribute("aria-hidden", "true");
    }
    if (expandChart) {
      expandChart.destroy();
      expandChart = null;
    }
  }

  function bindCardActions(card, chartId) {
    if (card.dataset.bound === "1") return;
    card.dataset.bound = "1";
    var map = [
      ["[data-qc-chart-png]", function () { exportPng(chartId); }],
      ["[data-qc-chart-svg]", function () { exportSvg(chartId); }],
      ["[data-qc-chart-xlsx]", function () { exportXlsx(chartId); }],
      ["[data-qc-chart-expand]", function () { expand(chartId); }],
      ["[data-qc-chart-reset]", function () { resetZoom(chartId); }],
    ];
    map.forEach(function (pair) {
      var btn = card.querySelector(pair[0]);
      if (btn) btn.addEventListener("click", pair[1]);
    });
  }

  function bindExpandClose() {
    var modal = document.getElementById("qc-chart-expand");
    if (!modal || modal.dataset.bound === "1") return;
    modal.dataset.bound = "1";
    var closeBtn = modal.querySelector("[data-qc-chart-expand-close]");
    if (closeBtn) closeBtn.addEventListener("click", closeExpand);
    modal.addEventListener("click", function (e) {
      if (e.target === modal) closeExpand();
    });
    document.addEventListener("keydown", function (e) {
      if (e.key === "Escape") closeExpand();
    });
  }

  document.addEventListener("DOMContentLoaded", bindExpandClose);

  global.QCChartCard = {
    create: createChart,
    get: getChart,
    exportPng: exportPng,
    exportSvg: exportSvg,
    exportXlsx: exportXlsx,
    resetZoom: resetZoom,
    allIds: function () {
      return Object.keys(registry);
    },
  };
})(window);
