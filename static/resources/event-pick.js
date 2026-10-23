/**
 * Search box for the club picker on the create-event page (Phase 20k).
 *
 * Without JavaScript the picker is the full radio list (it scrolls after four rows) and the search
 * box stays hidden. With it, typing hides the clubs whose name does not contain the text
 * (case-insensitive). A club that is checked stays in the list even if it does not match, so the
 * choice is never lost from view. Names are only read, never written back as HTML.
 */
(function () {
  "use strict";

  var search = document.querySelector("[data-pick-search]");
  var list = document.getElementById("club-pick-list");
  if (!search || !list) return;

  var input = search.querySelector("input");
  var none = search.querySelector("[data-pick-none]");
  search.hidden = false;

  input.addEventListener("input", function () {
    var needle = input.value.trim().toLowerCase();
    var shown = 0;
    Array.prototype.forEach.call(list.children, function (row) {
      var checked = row.querySelector("input").checked;
      var match = !needle || row.dataset.name.indexOf(needle) !== -1;
      row.hidden = !(match || checked);
      if (match) shown += 1;
    });
    none.hidden = shown > 0;
  });

  // Enter in the search box must not submit the whole form half filled in.
  input.addEventListener("keydown", function (event) {
    if (event.key === "Enter") event.preventDefault();
  });
})();
