/**
 * Clubs home carousel arrows and dots (the Featured this week row).
 *
 * The carousel is plain CSS scroll-snap and works without this file: swipe, trackpad, or Tab to the
 * strip and use the arrow keys. This only adds the previous / next buttons and one dot per screenful.
 * They stay hidden unless the strip really overflows, the buttons are disabled at either end, the dot
 * for the screenful in view is marked current, and scrolling is smooth unless the visitor asks for
 * reduced motion. Nothing ever advances by itself.
 */
(function () {
  "use strict";

  document.addEventListener("DOMContentLoaded", function () {
    document.querySelectorAll("[data-carousel]").forEach(function (root) {
      var track = root.querySelector("[data-carousel-track]");
      var controls = root.querySelector("[data-carousel-controls]");
      var prev = root.querySelector("[data-carousel-prev]");
      var next = root.querySelector("[data-carousel-next]");
      var dots = root.querySelector("[data-carousel-dots]");
      if (!track || !controls || !prev || !next) return;

      var reduced = window.matchMedia("(prefers-reduced-motion: reduce)");
      var buttons = [];

      function behavior() {
        return reduced.matches ? "auto" : "smooth";
      }

      function cards() {
        return Array.prototype.slice.call(track.children);
      }

      // How far one card is from the next (card width plus the gap), and how many fit on a screen.
      function step() {
        var all = cards();
        if (all.length < 2) return track.clientWidth;
        return all[1].offsetLeft - all[0].offsetLeft;
      }

      function perScreen() {
        var first = cards()[0];
        var gap = first ? step() - first.offsetWidth : 0;
        return Math.max(1, Math.floor((track.clientWidth + gap) / step() + 0.01));
      }

      function pages() {
        return Math.max(1, Math.ceil(cards().length / perScreen()));
      }

      function currentPage() {
        var maxScroll = track.scrollWidth - track.clientWidth;
        if (maxScroll <= 0) return 0;
        if (track.scrollLeft >= maxScroll - 1) return pages() - 1;
        return Math.min(Math.round(track.scrollLeft / step() / perScreen()), pages() - 1);
      }

      function buildDots() {
        if (!dots) return;
        var count = pages();
        if (buttons.length === count) return;
        dots.textContent = "";
        buttons = [];
        for (var i = 0; i < count; i++) {
          var dot = document.createElement("button");
          dot.type = "button";
          dot.className = "cc-fcar-dot";
          dot.setAttribute("aria-label", "Show screen " + (i + 1) + " of " + count);
          dot.addEventListener("click", goTo.bind(null, i));
          dots.appendChild(dot);
          buttons.push(dot);
        }
      }

      function goTo(page) {
        var target = cards()[Math.min(page * perScreen(), cards().length - 1)];
        track.scrollTo({ left: target.offsetLeft - cards()[0].offsetLeft, behavior: behavior() });
      }

      function refresh() {
        var overflow = track.scrollWidth > track.clientWidth + 1;
        controls.hidden = !overflow;
        if (dots) dots.hidden = !overflow;
        prev.disabled = track.scrollLeft <= 1;
        next.disabled = track.scrollLeft + track.clientWidth >= track.scrollWidth - 1;
        buildDots();
        var here = currentPage();
        buttons.forEach(function (dot, index) {
          if (index === here) dot.setAttribute("aria-current", "true");
          else dot.removeAttribute("aria-current");
        });
      }

      prev.addEventListener("click", function () {
        goTo(Math.max(currentPage() - 1, 0));
      });
      next.addEventListener("click", function () {
        goTo(Math.min(currentPage() + 1, pages() - 1));
      });
      track.addEventListener("scroll", refresh, { passive: true });
      window.addEventListener("resize", refresh);
      refresh();
    });
  });
})();
