/**
 * Sites dashboard — Chart.js from embedded JSON.
 */
(function () {
  "use strict";

  function num(v) {
    var n = Number(v);
    return isNaN(n) ? 0 : n;
  }

  function init() {
    if (!window.Chart || !window.QCChartCard || !window.QCChartTheme) return;
    var C = QCChartTheme.COLORS;
    var topSites = QCChartTheme.readJson("qc-data-top-sites") || [];

    // Chart.js bar horizontal: first label at top — reverse for “top first” visual
    var data = topSites.slice().reverse();

    QCChartCard.create("top-sites", {
      type: "bar",
      data: {
        labels: data.map(function (r) {
          return r.site_id || "";
        }),
        datasets: [
          {
            label: "Quantidade de análises",
            data: data.map(function (r) {
              return num(r.qtd_analises);
            }),
            backgroundColor: C.primary,
            borderRadius: 4,
          },
        ],
      },
      options: QCChartTheme.baseOptions({
        indexAxis: "y",
        plugins: {
          legend: { display: true, position: "bottom" },
          tooltip: {
            callbacks: {
              label: function (ctx) {
                return (
                  (ctx.dataset.label || "") +
                  ": " +
                  QCChartTheme.formatNumber(ctx.parsed.x, 0)
                );
              },
            },
          },
        },
        scales: {
          x: {
            title: { display: true, text: "Quantidade de análises" },
            ticks: {
              callback: function (v) {
                return QCChartTheme.formatNumber(v, 0);
              },
            },
          },
        },
      }),
    });
  }

  document.addEventListener("DOMContentLoaded", init);
})();
