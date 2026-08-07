/**
 * Analistas dashboard — Chart.js from embedded JSON (same metrics as before).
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

    var ranking = QCChartTheme.readJson("qc-data-ranking") || [];
    var templates = QCChartTheme.readJson("qc-data-templates") || [];
    var atividades = QCChartTheme.readJson("qc-data-atividades") || [];

    // Ranking Top 10 — dual axis
    QCChartCard.create("ranking", {
      type: "bar",
      data: {
        labels: ranking.map(function (r) {
          return r.analista || "";
        }),
        datasets: [
          {
            type: "bar",
            label: "Média de itens",
            data: ranking.map(function (r) {
              return num(r.media_itens);
            }),
            backgroundColor: C.primary,
            borderRadius: 4,
            yAxisID: "y",
            order: 2,
          },
          {
            type: "line",
            label: "Média de pendências",
            data: ranking.map(function (r) {
              return num(r.media_pendencias);
            }),
            borderColor: C.secondary,
            backgroundColor: C.secondary,
            tension: 0.25,
            yAxisID: "y1",
            order: 1,
          },
          {
            type: "line",
            label: "Tempo médio (min)",
            data: ranking.map(function (r) {
              return num(r.tempo_medio);
            }),
            borderColor: C.accent,
            backgroundColor: C.accent,
            tension: 0.25,
            yAxisID: "y1",
            order: 0,
          },
        ],
      },
      options: QCChartTheme.baseOptions({
        plugins: {
          tooltip: {
            callbacks: {
              label: function (ctx) {
                return (
                  (ctx.dataset.label || "") +
                  ": " +
                  QCChartTheme.formatNumber(ctx.parsed.y, 2)
                );
              },
            },
          },
        },
        scales: {
          y: {
            position: "left",
            title: { display: true, text: "Média de itens", color: C.primary },
            ticks: {
              color: C.primary,
              callback: function (v) {
                return QCChartTheme.formatNumber(v, 1);
              },
            },
          },
          y1: {
            position: "right",
            grid: { drawOnChartArea: false },
            title: {
              display: true,
              text: "Pendências / Tempo (min)",
              color: C.muted,
            },
            ticks: {
              color: C.muted,
              callback: function (v) {
                return QCChartTheme.formatNumber(v, 1);
              },
            },
          },
        },
      }),
    });

    // Templates — horizontal bar
    QCChartCard.create("templates", {
      type: "bar",
      data: {
        labels: templates.map(function (r) {
          return r.nome_template || "";
        }),
        datasets: [
          {
            label: "Quantidade",
            data: templates.map(function (r) {
              return num(r.quantidade);
            }),
            backgroundColor: C.secondary,
            borderRadius: 4,
          },
        ],
      },
      options: QCChartTheme.baseOptions({
        indexAxis: "y",
        plugins: { legend: { display: false } },
        scales: {
          x: {
            ticks: {
              callback: function (v) {
                return QCChartTheme.formatNumber(v, 0);
              },
            },
          },
        },
      }),
    });

    // Atividades — doughnut
    QCChartCard.create("atividades", {
      type: "doughnut",
      data: {
        labels: atividades.map(function (r) {
          return r.tipo_atividade || "";
        }),
        datasets: [
          {
            label: "Ocorrências",
            data: atividades.map(function (r) {
              return num(r.quantidade);
            }),
            backgroundColor: C.soft,
            borderWidth: 2,
            borderColor: "#fff",
            hoverOffset: 8,
          },
        ],
      },
      options: QCChartTheme.baseOptions({
        scales: { x: { display: false }, y: { display: false } },
        plugins: {
          legend: { position: "bottom" },
          tooltip: {
            callbacks: {
              label: function (ctx) {
                var total = ctx.dataset.data.reduce(function (a, b) {
                  return a + Number(b || 0);
                }, 0);
                var v = Number(ctx.parsed || 0);
                var pct = total ? ((v / total) * 100).toFixed(1) : "0";
                return (
                  (ctx.label || "") +
                  ": " +
                  QCChartTheme.formatNumber(v, 0) +
                  " (" +
                  pct +
                  "%)"
                );
              },
            },
          },
          zoom: { zoom: { wheel: { enabled: false } }, pan: { enabled: false } },
        },
      }),
    });
  }

  document.addEventListener("DOMContentLoaded", init);
})();
