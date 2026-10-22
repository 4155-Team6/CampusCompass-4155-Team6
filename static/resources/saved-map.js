/**
 * Saved page mini map (Phase 19f A, Group B).
 *
 * Reads the saved places that saved.html writes with json_script
 * ("cc-saved-map-data": [{name, url, lat, lng, kind}]) and draws one circle
 * pin per place on an OpenStreetMap layer (same tiles and attribution as
 * map.js). With no points, or when Leaflet failed to load, the map stays
 * hidden and the cards alone do the job. Pin colours are read from the
 * page's CSS tokens, so they follow the light and dark themes. No
 * geolocation and no "you" dot: the server never knows where the student is.
 */
(function () {
  "use strict";

  function token(name, fallbackName) {
    var styles = window.getComputedStyle(document.documentElement);
    var value = styles.getPropertyValue(name).trim();
    if (!value && fallbackName) value = styles.getPropertyValue(fallbackName).trim();
    return value;
  }

  function escapeText(text) {
    var div = document.createElement("div");
    div.textContent = text;
    return div.innerHTML;
  }

  document.addEventListener("DOMContentLoaded", function () {
    var element = document.getElementById("cc-saved-map");
    var data = document.getElementById("cc-saved-map-data");
    if (!element || !data || typeof window.L === "undefined") return;

    var points;
    try {
      points = JSON.parse(data.textContent);
    } catch (e) {
      return;
    }
    if (!points || !points.length) return;

    element.hidden = false;
    var map = window.L.map(element, { scrollWheelZoom: false });
    window.L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 19,
      attribution:
        '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
    }).addTo(map);

    var colours = {
      building: token("--accent"),
      resource: token("--rd-quiet", "--accent"),
      parking: token("--rd-park", "--ink-2"),
    };
    var edge = token("--surface");
    var bounds = [];
    points.forEach(function (point) {
      var latLng = [point.lat, point.lng];
      bounds.push(latLng);
      window.L.circleMarker(latLng, {
        radius: point.kind === "parking" ? 9 : 11,
        color: edge,
        weight: 3,
        fillColor: colours[point.kind] || colours.building,
        fillOpacity: 1,
      })
        .bindPopup('<a href="' + encodeURI(point.url) + '">' + escapeText(point.name) + "</a>")
        .addTo(map);
    });
    map.fitBounds(bounds, { padding: [24, 24], maxZoom: 17 });
  });
})();
