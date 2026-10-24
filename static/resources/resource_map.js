/**
 * The small map on the resource page's side column (Phase 19c, Group B).
 *
 * One non-interactive Leaflet map with a pin, using the same tile layer as the
 * Resources page. The container starts hidden: it is shown only once the map is
 * really there, so without JavaScript, or if Leaflet or the tiles cannot load,
 * the card simply has no map box and keeps its text and Directions links.
 */
(function () {
  "use strict";

  document.addEventListener("DOMContentLoaded", function () {
    var box = document.querySelector("[data-resource-map]");
    if (!box || typeof L === "undefined") return; // Leaflet did not load: stay hidden

    var lat = parseFloat(box.getAttribute("data-lat"));
    var lng = parseFloat(box.getAttribute("data-lng"));
    if (isNaN(lat) || isNaN(lng)) return;

    box.hidden = false;
    var map = L.map(box, {
      zoomControl: false,
      dragging: false,
      scrollWheelZoom: false,
      doubleClickZoom: false,
      boxZoom: false,
      keyboard: false,
      touchZoom: false,
    }).setView([lat, lng], 17);

    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 19,
      referrerPolicy: "strict-origin-when-cross-origin",
      attribution:
        '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
    }).addTo(map);

    L.marker([lat, lng], {
      interactive: false,
      keyboard: false,
      icon: L.divIcon({
        className: "cc-mini-pin",
        html: "<span></span>",
        iconSize: [28, 28],
        iconAnchor: [14, 14],
      }),
    }).addTo(map);
  });
})();
