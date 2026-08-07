/**
 * Dashboard hub — subtle entrance for equal choice cards (presentation only).
 */
(function () {
  "use strict";

  function init() {
    var grid = document.querySelector("[data-dash-hub-grid]");
    if (!grid) return;
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      return;
    }
    grid.classList.add("is-animating");
    requestAnimationFrame(function () {
      requestAnimationFrame(function () {
        grid.classList.add("is-ready");
      });
    });
  }

  document.addEventListener("DOMContentLoaded", init);
})();
