/**
 * Shared Chart.js theme (brand QC Vision).
 */
(function (global) {
  "use strict";

  var COLORS = {
    primary: "#1b4f72",
    secondary: "#0f7b6c",
    accent: "#b9770e",
    muted: "#787774",
    grid: "#e3e2de",
    text: "#37352f",
    soft: [
      "#1b4f72",
      "#0f7b6c",
      "#b9770e",
      "#337ea9",
      "#5d6d7e",
      "#148f77",
      "#6c3483",
      "#922b21",
    ],
  };

  function formatNumber(value, digits) {
    if (value === null || value === undefined || value === "") return "—";
    var n = Number(value);
    if (isNaN(n)) return String(value);
    return n.toLocaleString("pt-BR", {
      minimumFractionDigits: digits || 0,
      maximumFractionDigits: digits === undefined ? 2 : digits,
    });
  }

  function baseOptions(extra) {
    var opts = {
      responsive: true,
      maintainAspectRatio: false,
      animation: { duration: 650, easing: "easeOutQuart" },
      interaction: { mode: "index", intersect: false },
      plugins: {
        legend: {
          position: "bottom",
          align: "center",
          labels: {
            boxWidth: 12,
            boxHeight: 12,
            padding: 16,
            color: COLORS.muted,
            font: { size: 12, family: "Segoe UI, system-ui, sans-serif" },
          },
        },
        tooltip: {
          backgroundColor: "rgba(55, 53, 47, 0.92)",
          titleFont: { size: 13, weight: "600" },
          bodyFont: { size: 12 },
          padding: 10,
          cornerRadius: 8,
          callbacks: {
            label: function (ctx) {
              var label = ctx.dataset.label || "";
              var val = formatNumber(ctx.parsed.y !== undefined ? ctx.parsed.y : ctx.parsed);
              return (label ? label + ": " : "") + val;
            },
          },
        },
        zoom: {
          pan: { enabled: true, mode: "xy", modifierKey: "ctrl" },
          zoom: {
            wheel: { enabled: true },
            pinch: { enabled: true },
            mode: "xy",
          },
        },
      },
      scales: {
        x: {
          grid: { color: COLORS.grid, drawBorder: false },
          ticks: { color: COLORS.muted, maxRotation: 40, minRotation: 0 },
        },
        y: {
          grid: { color: COLORS.grid, drawBorder: false },
          ticks: {
            color: COLORS.muted,
            callback: function (v) {
              return formatNumber(v, 1);
            },
          },
        },
      },
    };
    return deepMerge(opts, extra || {});
  }

  function deepMerge(a, b) {
    var out = Object.assign({}, a);
    Object.keys(b || {}).forEach(function (k) {
      if (
        b[k] &&
        typeof b[k] === "object" &&
        !Array.isArray(b[k]) &&
        a[k] &&
        typeof a[k] === "object"
      ) {
        out[k] = deepMerge(a[k], b[k]);
      } else {
        out[k] = b[k];
      }
    });
    return out;
  }

  function readJson(id) {
    var el = document.getElementById(id);
    if (!el) return null;
    try {
      return JSON.parse(el.textContent || "null");
    } catch (err) {
      return null;
    }
  }

  function downloadBlob(filename, blob) {
    var url = URL.createObjectURL(blob);
    var a = document.createElement("a");
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  }

  function downloadDataUrl(filename, dataUrl) {
    var a = document.createElement("a");
    a.href = dataUrl;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
  }

  global.QCChartTheme = {
    COLORS: COLORS,
    formatNumber: formatNumber,
    baseOptions: baseOptions,
    readJson: readJson,
    downloadBlob: downloadBlob,
    downloadDataUrl: downloadDataUrl,
  };
})(window);
