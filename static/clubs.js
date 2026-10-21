/**
 * Clubs home carousel (Phase 18 task 7, Group B).
 *
 * The carousel is plain CSS scroll-snap and works without this file (swipe,
 * trackpad, or Tab to the strip and use the arrow keys). This only adds the
 * previous / next buttons: they stay hidden unless the strip really overflows,
 * are disabled at either end, and scroll smoothly unless the visitor asks for
 * reduced motion.
 */
(function () {
  "use strict";

  document.addEventListener("DOMContentLoaded", function () {
    document.querySelectorAll("[data-carousel]").forEach(function (root) {
      var track = root.querySelector("[data-carousel-track]");
      var controls = root.querySelector("[data-carousel-controls]");
      var prev = root.querySelector("[data-carousel-prev]");
      var next = root.querySelector("[data-carousel-next]");
      if (!track || !controls || !prev || !next) return;

      var reduced = window.matchMedia("(prefers-reduced-motion: reduce)");

      function scrollByPage(direction) {
        track.scrollBy({
          left: direction * track.clientWidth * 0.9,
          behavior: reduced.matches ? "auto" : "smooth",
        });
      }

      function refresh() {
        controls.hidden = track.scrollWidth <= track.clientWidth + 1;
        prev.disabled = track.scrollLeft <= 1;
        next.disabled = track.scrollLeft + track.clientWidth >= track.scrollWidth - 1;
      }

      prev.addEventListener("click", function () {
        scrollByPage(-1);
      });
      next.addEventListener("click", function () {
        scrollByPage(1);
      });
      track.addEventListener("scroll", refresh, { passive: true });
      window.addEventListener("resize", refresh);
      refresh();
    });
  });
})();
