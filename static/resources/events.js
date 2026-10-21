// Events page (Phase 19d): on phones the filter rail is a collapsible "Filters" control.
// It is open in the HTML so it works without JavaScript; this closes it on narrow screens
// unless the viewer has just applied a filter, so they can see what is applied. On wide
// screens the summary is hidden, so the section must be open: reopen it if the window grows.
(function () {
  var filters = document.querySelector(".cc-filters");
  if (!filters || !window.matchMedia) return;
  var phone = window.matchMedia("(max-width: 759px)");
  var applied = new URLSearchParams(window.location.search);
  var hasFilter = ["q", "club", "type", "past"].some(function (name) {
    return Boolean(applied.get(name));
  });
  if (phone.matches && !hasFilter) filters.open = false;
  phone.addEventListener("change", function (event) {
    if (!event.matches) filters.open = true;
  });
})();
