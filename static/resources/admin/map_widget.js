/**
 * Wires up every `.cc-latlng-map` container rendered by
 * resources/widgets.py::LatLngMapWidget into a click-to-place Leaflet map.
 *
 * Each container carries data attributes naming the DOM ids of the latitude
 * and longitude number inputs it controls, plus a default center to fall
 * back to when the fields are blank (the admin "add" form). Clicking the map,
 * or dragging the marker once placed, writes the resulting coordinates (6
 * decimal places) straight into those inputs — the inputs remain the only
 * place the coordinates live; this script never stores them anywhere else.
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

    function setCoordinateFields(latlng) {
      latInput.value = latlng.lat.toFixed(6);
      lngInput.value = latlng.lng.toFixed(6);
    }

    function placeMarker(latlng) {
      var newMarker = L.marker(latlng, { draggable: true }).addTo(map);
      newMarker.on("dragend", function () {
        setCoordinateFields(newMarker.getLatLng());
      });
      return newMarker;
    }

    var marker = hasExistingPoint ? placeMarker({ lat: startLat, lng: startLng }) : null;

    map.on("click", function (event) {
      setCoordinateFields(event.latlng);

      if (marker) {
        marker.setLatLng(event.latlng);
      } else {
        marker = placeMarker(event.latlng);
      }
    });
  });
});
