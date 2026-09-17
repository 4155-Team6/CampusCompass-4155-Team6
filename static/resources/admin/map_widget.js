/**
 * Wires up every `.cc-latlng-map` container rendered by
 * resources/widgets.py::LatLngMapWidget into a click-to-place Leaflet map.
 *
 * Each container carries data attributes naming the DOM ids of the latitude
 * and longitude number inputs it controls, plus a default center to fall
 * back to when the fields are blank (the admin "add" form). Clicking the map
 * writes the clicked point's coordinates (6 decimal places) straight into
 * those inputs and drops/moves a marker — the inputs remain the only place
 * the coordinates live; this script never stores them anywhere else.
 */
document.addEventListener("DOMContentLoaded", function () {
  document.querySelectorAll(".cc-latlng-map").forEach(function (mapContainer) {
    var latInput = document.getElementById(mapContainer.dataset.latInput);
    var lngInput = document.getElementById(mapContainer.dataset.lngInput);
    if (!latInput || !lngInput) {
      return;
    }

    var defaultLat = parseFloat(mapContainer.dataset.defaultLat);
    var defaultLng = parseFloat(mapContainer.dataset.defaultLng);
    var existingLat = parseFloat(latInput.value);
    var existingLng = parseFloat(lngInput.value);
    var hasExistingPoint = !isNaN(existingLat) && !isNaN(existingLng);

    var startLat = hasExistingPoint ? existingLat : defaultLat;
    var startLng = hasExistingPoint ? existingLng : defaultLng;

    var map = L.map(mapContainer).setView([startLat, startLng], hasExistingPoint ? 17 : 15);

    L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 19,
      attribution: "&copy; OpenStreetMap contributors",
    }).addTo(map);

    var marker = hasExistingPoint ? L.marker([startLat, startLng]).addTo(map) : null;

    map.on("click", function (event) {
      var lat = event.latlng.lat.toFixed(6);
      var lng = event.latlng.lng.toFixed(6);
      latInput.value = lat;
      lngInput.value = lng;

      if (marker) {
        marker.setLatLng(event.latlng);
      } else {
        marker = L.marker(event.latlng).addTo(map);
      }
    });
  });
});
