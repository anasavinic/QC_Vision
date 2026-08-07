/**
 * Dashboard toolbar — Excel / PDF / download charts / refresh.
 */
(function () {
  "use strict";

  function tableToSheet(table) {
    var aoa = [];
    table.querySelectorAll("tr").forEach(function (tr) {
      if (tr.style.display === "none") return;
      var row = [];
      tr.querySelectorAll("th,td").forEach(function (cell) {
        row.push((cell.textContent || "").trim());
      });
      if (row.length) aoa.push(row);
    });
    return aoa;
  }

  function exportAllExcel() {
    if (typeof XLSX === "undefined") {
      if (window.QCToast) {
        QCToast.warning({
          title: "Exportação",
          description: "Biblioteca Excel não carregada.",
        });
      }
      return;
    }
    var wb = XLSX.utils.book_new();
    var tables = document.querySelectorAll("#dashboard-export-root .qc-dt__table");
    if (!tables.length) {
      tables = document.querySelectorAll("#dashboard-export-root table");
    }
    var i = 0;
    tables.forEach(function (table) {
      i += 1;
      var aoa = tableToSheet(table);
      if (!aoa.length) return;
      var ws = XLSX.utils.aoa_to_sheet(aoa);
      var name = "Tabela" + i;
      XLSX.utils.book_append_sheet(wb, ws, name.slice(0, 31));
    });
    // Also export chart series
    if (window.QCChartCard) {
      QCChartCard.allIds().forEach(function (id) {
        var chart = QCChartCard.get(id);
        if (!chart) return;
        var aoa = [["Série", "Categoria", "Valor"]];
        var labels = chart.data.labels || [];
        (chart.data.datasets || []).forEach(function (ds) {
          (ds.data || []).forEach(function (val, idx) {
            aoa.push([ds.label || "", labels[idx] || "", val]);
          });
        });
        var ws = XLSX.utils.aoa_to_sheet(aoa);
        XLSX.utils.book_append_sheet(wb, ws, ("Chart_" + id).slice(0, 31));
      });
    }
    XLSX.writeFile(wb, "qc-vision-dashboard.xlsx");
    if (window.QCToast) {
      QCToast.success({ title: "Excel gerado", description: "Download iniciado." });
    }
  }

  function exportPdf() {
    var root = document.getElementById("dashboard-export-root");
    if (!root) {
      window.print();
      return;
    }
    if (typeof html2canvas === "undefined" || typeof jspdf === "undefined") {
      window.print();
      return;
    }
    if (window.QCLoading) QCLoading.show("Gerando PDF...");
    html2canvas(root, { scale: 1.5, useCORS: true, backgroundColor: "#ffffff" })
      .then(function (canvas) {
        var img = canvas.toDataURL("image/png");
        var JsPDF = (jspdf && jspdf.jsPDF) || window.jsPDF;
        if (!JsPDF) {
          if (window.QCLoading) QCLoading.hide();
          window.print();
          return;
        }
        var pdf = new JsPDF({ orientation: "landscape", unit: "pt", format: "a4" });
        var pageW = pdf.internal.pageSize.getWidth();
        var pageH = pdf.internal.pageSize.getHeight();
        var margin = 24;
        var usableW = pageW - margin * 2;
        var usableH = pageH - margin * 2;
        var ratio = Math.min(usableW / canvas.width, usableH / canvas.height);
        var w = canvas.width * ratio;
        var h = canvas.height * ratio;
        pdf.addImage(img, "PNG", margin, margin, w, h);
        pdf.save("qc-vision-dashboard.pdf");
        if (window.QCLoading) QCLoading.hide();
        if (window.QCToast) {
          QCToast.success({ title: "PDF gerado", description: "Download iniciado." });
        }
      })
      .catch(function () {
        if (window.QCLoading) QCLoading.hide();
        window.print();
      });
  }

  function downloadCharts() {
    if (!window.QCChartCard) return;
    var ids = QCChartCard.allIds();
    if (!ids.length) {
      if (window.QCToast) {
        QCToast.info({ title: "Gráficos", description: "Nenhum gráfico para baixar." });
      }
      return;
    }
    ids.forEach(function (id, idx) {
      window.setTimeout(function () {
        QCChartCard.exportPng(id);
      }, idx * 250);
    });
  }

  function init() {
    var bar = document.querySelector("[data-qc-dash-toolbar]");
    if (!bar) return;
    var excel = bar.querySelector("[data-qc-export-excel]");
    var pdf = bar.querySelector("[data-qc-export-pdf]");
    var charts = bar.querySelector("[data-qc-download-charts]");
    var refresh = bar.querySelector("[data-qc-refresh]");
    if (excel) excel.addEventListener("click", exportAllExcel);
    if (pdf) pdf.addEventListener("click", exportPdf);
    if (charts) charts.addEventListener("click", downloadCharts);
    if (refresh) {
      refresh.addEventListener("click", function () {
        window.location.reload();
      });
    }
  }

  document.addEventListener("DOMContentLoaded", init);
})();
