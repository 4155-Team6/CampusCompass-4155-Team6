/**
 * The Events rail's club filter (Phase 20k).
 *
 * Without JavaScript the filter is a fixed-height scrolling checkbox list inside the rail form,
 * with chips that are links. This adds: a "Find a club" box that hides the rows whose name does
 * not contain the text (case-insensitive; a checked club always stays listed, and a group heading
 * goes when all its rows do), and, on phones (under 760px wide), turns the card into a bottom
 * sheet opened by a "Clubs (n)" button. The sheet is a dialog: focus moves into it, Escape or the
 * backdrop closes it, and focus returns to the button. Names are only read, never written as HTML.
 */
(function () {
  "use strict";

  var root = document.querySelector("[data-club-filter]");
  if (!root) return;

  var card = root.querySelector("[data-club-card]");
  var list = root.querySelector("[data-club-list]");
  var searchBox = root.querySelector("[data-club-search]");
  var input = searchBox.querySelector("input");
  var none = root.querySelector("[data-club-none]");
  var openButton = root.querySelector("[data-club-open]");
  var rows = Array.prototype.slice.call(list.querySelectorAll(".cc-clubrow"));
  var groups = Array.prototype.slice.call(list.querySelectorAll("[data-club-group]"));

  // ---- search ------------------------------------------------------------------------------

  searchBox.hidden = false;

  function filter() {
    var needle = input.value.trim().toLowerCase();
    var shown = 0;
    rows.forEach(function (row) {
      var match = !needle || row.dataset.name.indexOf(needle) !== -1;
      var keep = match || row.querySelector("input").checked;
      row.hidden = !keep;
      if (match) shown += 1;
    });
    groups.forEach(function (heading) {
      var next = heading.nextElementSibling;
      var any = false;
      while (next && !next.hasAttribute("data-club-group") && next.classList.contains("cc-clubrow")) {
        if (!next.hidden) any = true;
        next = next.nextElementSibling;
      }
      heading.hidden = !any;
    });
    none.hidden = shown > 0 || !rows.length;
  }

  input.addEventListener("input", filter);
  // Enter in the search box must not submit the filters half set.
  input.addEventListener("keydown", function (event) {
    if (event.key === "Enter") event.preventDefault();
  });

  // ---- phone bottom sheet ------------------------------------------------------------------

  var phone = window.matchMedia("(max-width: 759px)");
  var backdrop = null;

  function closeSheet() {
    root.classList.remove("is-open");
    if (backdrop) backdrop.hidden = true;
    card.setAttribute("role", "group");
    card.removeAttribute("aria-modal");
    openButton.setAttribute("aria-expanded", "false");
    openButton.focus();
  }

  function openSheet() {
    if (!backdrop) {
      backdrop = document.createElement("div");
      backdrop.className = "cc-clubfilter-backdrop";
      backdrop.addEventListener("click", closeSheet);
      document.body.appendChild(backdrop);
    }
    backdrop.hidden = false;
    root.classList.add("is-open");
    card.setAttribute("role", "dialog");
    card.setAttribute("aria-modal", "true");
    card.setAttribute("aria-label", "Filter by club");
    openButton.setAttribute("aria-expanded", "true");
    input.focus();
  }

  function applyLayout() {
    var sheet = phone.matches;
    root.classList.toggle("cc-clubfilter--sheet", sheet);
    openButton.hidden = !sheet;
    if (!sheet && root.classList.contains("is-open")) {
      root.classList.remove("is-open");
      if (backdrop) backdrop.hidden = true;
    }
  }

  openButton.addEventListener("click", openSheet);
  document.addEventListener("keydown", function (event) {
    if (event.key === "Escape" && root.classList.contains("is-open")) {
      event.preventDefault();
      closeSheet();
    }
  });
  if (phone.addEventListener) phone.addEventListener("change", applyLayout);
  applyLayout();
})();
