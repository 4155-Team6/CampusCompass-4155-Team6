/**
 * Character count for the intro box on Edit intro (Phase 20l).
 *
 * The page already shows the right count when it loads, and the box stops at its limit without any
 * script (maxlength). This only keeps the number under the box in step with the typing. It counts
 * what the browser counts (UTF-16 units, the same as maxlength), and writes with textContent.
 */
(function () {
  "use strict";

  var box = document.getElementById("id_bio");
  var count = document.querySelector("[data-bio-count]");
  if (!box || !count) return;

  function update() {
    count.textContent = String(box.value.length);
  }

  box.addEventListener("input", update);
  update();
})();
