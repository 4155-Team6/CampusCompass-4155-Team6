/**
 * Campus map (Phase 3, Group B): pins, category filters, search, place panel; Phase 19e adds the
 * floating search card, saved Near me list, hover card and bottom sheet (docs/redesign/Explore-*).
 *
 * All data arrives embedded in the page (resources/views.py::map_payload), so
 * this script only renders. There are four pin sizes, largest first:
 * buildings, parking facilities, resources inside a building, and standalone
 * resources (building null). Standalone resources are an expected state, not a
 * data gap. ParkingFacility pins are distinct from the "Parking Amenity"
 * resource category.
 *
 * Resources inside a building usually share the building's coordinates (the
 * seed command defaults them to it). Those are fanned out on a small ring
 * around the building so they separate once zoomed in. At any zoom, a
 * building's resource pins that would sit underneath its pin are hidden and
 * counted in the badge on the building pin.
 *
 * Text from the database is always inserted with textContent, never as HTML.
 */
(function () {
  "use strict";

  // Without Leaflet (offline, blocked CDN) there is no map: leave the plain list of places up,
  // which map.html shows until this script adds .cc-js to <body>, and say why.
  if (typeof L === "undefined") {
    var note = document.querySelector(".cc-fallback-note");
    if (note) {
      note.textContent =
        "The map couldn't load. Check your connection and reload. You can still open any place from this list.";
    }
    return;
  }

  // UNC Charlotte main campus. Matches _DEFAULT_CAMPUS_CENTER in resources/widgets.py.
  var CAMPUS_CENTER = [35.30580786, -80.73218387];
  var CAMPUS_ZOOM = 16;
  var BUILDING_ZOOM = 19;

  // Pin diameters in pixels.
  var SIZE_BUILDING = 40;
  var SIZE_PARKING = 34;
  var SIZE_IN_BUILDING = 28;
  var SIZE_STANDALONE = 22;

  // How many resources a building panel lists before "Show N more".
  var INSIDE_SHOWN = 4;

  // A resource counts as "at the building" when it is within this many metres
  // of it, and co-located resources are fanned out on a ring of this radius.
  var COLOCATED_METRES = 5;
  var RING_METRES = 14;

  // Tabler-style 24x24 stroke icons, keyed by Category.icon_key. Unknown keys
  // fall back to "default" so a new category still renders.
  var ICONS = {
    building:
      '<path d="M4 21V6l8-3 8 3v15"/><path d="M2 21h20"/><path d="M9 21v-5h6v5"/><path d="M8 10h.01M12 10h.01M16 10h.01"/>',
    armchair:
      '<path d="M5 11V7a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2v4"/><path d="M3 13a2 2 0 0 1 4 0v3h10v-3a2 2 0 0 1 4 0v6H3z"/>',
    "tools-kitchen-2":
      '<path d="M7 3v8M5 3v4a2 2 0 0 0 4 0V3M7 11v10"/><path d="M17 3c-1.5 2-2 4-2 6h4c0-2-.5-4-2-6zM17 9v12"/>',
    books:
      '<path d="M4 5.5A2.5 2.5 0 0 1 6.5 3H19v15H6.5A2.5 2.5 0 0 0 4 20.5z"/><path d="M4 20.5A2.5 2.5 0 0 1 6.5 18H19v3H6.5A2.5 2.5 0 0 1 4 18.5"/>',
    "parking-amenity":
      '<path d="M8 4a1 1 0 1 0 2 0a1 1 0 0 0 -2 0"/><path d="M9 5l0 7l6 0l4 4"/><path d="M9 8l5 0"/><path d="M12 12l0 -5.5a.5 .5 0 0 1 .5 -.5h0a.5 .5 0 0 1 .5 .5"/><path d="M17.732 15.833a4 4 0 1 1 -4.732 -6.833"/>',
    "parking-facility":
      '<rect x="4" y="4" width="16" height="16" rx="2"/><path d="M9 16V8h4a2.5 2.5 0 0 1 0 5H9"/>',
    plug: '<path d="M9 7V3M15 7V3"/><path d="M6 7h12v4a6 6 0 0 1-12 0z"/><path d="M12 17v4"/>',
    chevron: '<path d="m9 6 6 6-6 6"/>',
    navigation: '<path d="M12 3 5 20l7-3.5 7 3.5z"/>',
    star: '<path d="m12 4 2.5 5.2 5.5.8-4 3.9 1 5.6-5-2.7-5 2.7 1-5.6-4-3.9 5.5-.8z"/>',
    calendar:
      '<rect x="4" y="5" width="16" height="16" rx="2"/><path d="M16 3v4M8 3v4M4 11h16"/>',
    flag: '<path d="M5 21V4"/><path d="M5 4h11l-2 4 2 4H5"/>',
    close: '<path d="M6 6l12 12M18 6 6 18"/>',
    up: '<path d="m6 15 6-6 6 6"/>',
    down: '<path d="m6 9 6 6 6-6"/>',
    locate: '<circle cx="12" cy="12" r="3"/><path d="M12 2v3M12 19v3M2 12h3M19 12h3"/>',
    default: '<circle cx="12" cy="12" r="4"/>',
  };

  // Pin colour per icon_key, as CSS custom properties from map.css.
  var COLORS = {
    armchair: "var(--rest)",
    "tools-kitchen-2": "var(--food)",
    books: "var(--quiet)",
    "parking-amenity": "var(--park)",
    "parking-facility": "var(--park)",
    plug: "var(--charge)",
  };

  // Tip types (Phase 10 task 8), matching Tip.TipType. map_payload gives each
  // building and resource tip_count and top_tip_type (its most severe active
  // tip: issue over heads_up over the rest, resources/tip_display.py).
  var TIP_TYPE_LABELS = {
    issue: "Issue",
    heads_up: "Heads up",
    accessibility: "Accessibility",
    availability: "Availability",
    recommendation: "Recommendation",
  };

  function tipCountText(count) {
    return count + (count === 1 ? " active tip" : " active tips");
  }

  /** Pin badge markup: active tip count, coloured by the most severe type. */
  function tipPinHtml(place) {
    if (!place.tip_count || !TIP_TYPE_LABELS[place.top_tip_type]) return "";
    return (
      '<span class="cc-tip-pin cc-tip-badge--' + place.top_tip_type + '" title="' +
      tipCountText(place.tip_count) + ", most severe: " + TIP_TYPE_LABELS[place.top_tip_type] +
      '">' + place.tip_count + "</span>"
    );
  }

  function svg(key) {
    return (
      '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" ' +
      'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' +
      (ICONS[key] || ICONS.default) +
      "</svg>"
    );
  }

  function colorFor(key) {
    return COLORS[key] || "var(--ink-2)";
  }

  /** Build an element. `children` may be strings (inserted as text) or nodes. */
  function el(tag, props, children) {
    var node = document.createElement(tag);
    Object.keys(props || {}).forEach(function (name) {
      if (props[name] == null) return; // an absent attribute, not the text "null"
      if (name === "className") node.className = props[name];
      else if (name === "html") node.innerHTML = props[name]; // trusted markup only (icons)
      else if (name.slice(0, 2) === "on") node.addEventListener(name.slice(2), props[name]);
      else node.setAttribute(name, props[name]);
    });
    (children || []).forEach(function (child) {
      if (child == null) return;
      node.appendChild(typeof child === "string" ? document.createTextNode(child) : child);
    });
    return node;
  }

  function iconNode(key, color, className) {
    var wrap = el("span", { html: svg(key) });
    var node = wrap.firstChild;
    if (color) node.style.color = color;
    if (className) node.classList.add(className);
    return node;
  }

  // ---------------------------------------------------------------------------
  // Data
  // ---------------------------------------------------------------------------

  var data = JSON.parse(document.getElementById("cc-map-data").textContent);
  data.parking = data.parking || [];
  data.events = data.events || [];

  // One Set per target type, seeded from map_payload's per-pin is_favorited
  // flags, kept in sync as stars are toggled so a panel/popup closed and
  // reopened (or a second pin of the same place) still shows the right
  // state without asking the server again.
  var favoriteIds = { building: new Set(), resource: new Set(), parking: new Set() };
  data.buildings.forEach(function (b) {
    if (b.is_favorited) favoriteIds.building.add(b.id);
  });
  data.resources.forEach(function (r) {
    if (r.is_favorited) favoriteIds.resource.add(r.id);
  });
  data.parking.forEach(function (p) {
    if (p.is_favorited) favoriteIds.parking.add(p.id);
  });

  function csrfToken() {
    var input = document.querySelector('input[name="csrfmiddlewaretoken"]');
    return input ? input.value : "";
  }

  // Detail-page URL patterns from map.html, with 0 standing in for the id.
  var mapDataset = document.getElementById("cc-map").dataset;

  function detailUrl(pattern, id) {
    return pattern.replace("/0/", "/" + id + "/");
  }

  var categoriesById = {};
  data.categories.forEach(function (c) {
    categoriesById[c.id] = c;
  });

  var parkingById = {};
  data.parking.forEach(function (p) {
    parkingById[p.id] = p;
  });

  var resourcesById = {};
  data.resources.forEach(function (r) {
    resourcesById[r.id] = r;
  });

  var buildingsById = {};
  data.buildings.forEach(function (b) {
    b.resources = [];
    buildingsById[b.id] = b;
  });

  data.resources.forEach(function (r) {
    r.categories = r.category_ids
      .map(function (id) {
        return categoriesById[id];
      })
      .filter(Boolean);
    r.building = r.building_id ? buildingsById[r.building_id] || null : null;
    if (r.building) r.building.resources.push(r);
  });

  // One pin per building that has an upcoming event, not one per event —
  // several events at the same building share one marker and a count
  // badge (task 10). An event with no building_id (location_detail only,
  // off-campus) never reaches the map at all — resources/views.py's
  // map_payload leaves it out of data.events entirely; it still shows on
  // the Events tab.
  var eventsByBuildingId = {};
  data.events.forEach(function (e) {
    (eventsByBuildingId[e.building_id] = eventsByBuildingId[e.building_id] || []).push(e);
  });

  function formatEventTime(iso) {
    return new Date(iso).toLocaleString(undefined, {
      weekday: "short",
      month: "short",
      day: "numeric",
      hour: "numeric",
      minute: "2-digit",
    });
  }

  function metresBetween(a, b) {
    return L.latLng(a.lat, a.lng).distanceTo(L.latLng(b.lat, b.lng));
  }

  // Display position: fan co-located in-building resources out on a ring.
  data.buildings.forEach(function (b) {
    var colocated = b.resources.filter(function (r) {
      return metresBetween(r, b) < COLOCATED_METRES;
    });
    var metresPerDegLat = 111320;
    var metresPerDegLng = 111320 * Math.cos((b.lat * Math.PI) / 180);
    colocated.forEach(function (r, i) {
      var angle = (2 * Math.PI * i) / colocated.length - Math.PI / 2;
      r.displayLat = b.lat + (RING_METRES * Math.sin(angle)) / metresPerDegLat;
      r.displayLng = b.lng + (RING_METRES * Math.cos(angle)) / metresPerDegLng;
    });
  });
  data.resources.forEach(function (r) {
    if (r.displayLat == null) {
      r.displayLat = r.lat;
      r.displayLng = r.lng;
    }
  });

  function categoryNames(r) {
    return r.categories
      .map(function (c) {
        return c.name;
      })
      .join(", ");
  }

  function floorLabel(floor) {
    return floor ? "floor " + floor : "";
  }


  // ---------------------------------------------------------------------------
  // State
  // ---------------------------------------------------------------------------

  var selectedCategoryIds = {}; // id -> true; empty means "show everything"
  var eventsOnlyFilter = false; // true hides every building/resource/parking pin (item 6)

  // "Not full" (Phase 20d): on, pins reported full by their newest live availability tip, and parking
  // lots with no space left, drop out. Places with no live signal stay. The page's ?hide_full=1 (the
  // server's own filter, also read from the older ?notfull=1) decides first; otherwise the choice
  // is remembered in localStorage ("cc-notfull").
  var NOT_FULL_KEY = "cc-notfull";
  var notFullFilter = (function () {
    var urlParams = new URLSearchParams(window.location.search);
    if (urlParams.has("hide_full") || urlParams.has("notfull")) {
      return urlParams.get("hide_full") === "1" || urlParams.get("notfull") === "1";
    }
    try {
      return window.localStorage.getItem(NOT_FULL_KEY) === "1";
    } catch (error) {
      return false; // storage blocked (private browsing): the filter just starts off
    }
  })();

  function saveNotFull() {
    try {
      window.localStorage.setItem(NOT_FULL_KEY, notFullFilter ? "1" : "0");
    } catch (error) {
      // Expected where storage is blocked; the URL below still carries the choice.
    }
    var params = new URLSearchParams(window.location.search);
    params.delete("notfull"); // the older name; hide_full is the one the server reads
    if (notFullFilter) params.set("hide_full", "1");
    else params.delete("hide_full");
    var query = params.toString();
    history.replaceState(null, "", window.location.pathname + (query ? "?" + query : "") + window.location.hash);
  }

  /** False for a place the "Not full" chip should hide: its newest live signal says full, or it is
   * a parking lot with no space free (``availability.full``). No signal means it stays. */
  function notFullOk(place) {
    if (!notFullFilter) return true;
    if (place.crowd === "full") return false;
    return !(place.availability && place.availability.full);
  }
  var query = "";
  var openBuilding = null;
  var openParking = null;
  var openResource = null;

  /** "Report a problem" link to Group D's report form, with the target preselected. */
  function reportLink(type, id) {
    var base = data.report_new_url || "/reports/new/";
    var sep = base.indexOf("?") >= 0 ? "&" : "?";
    return el(
      "a",
      {
        className: "cc-btn cc-btn--icon cc-report-link",
        title: "Report a problem",
        href: base + sep + "target_type=" + encodeURIComponent(type) + "&target_id=" + encodeURIComponent(id),
      },
      [iconNode("flag"), el("span", { className: "cc-visually-hidden" }, ["Report a problem"])]
    );
  }

  /**
   * Directions links (Phase 12 task 1): walking directions in Google Maps and
   * Apple Maps from the user's current location, taken from the payload's
   * `directions` key. Returns null (no button) when a place has none. Both are
   * real links that open in a new tab; the platform's own app comes first.
   */
  function directionsLinks(place) {
    var d = place && place.directions;
    if (!d || !/^https:\/\//.test(d.google || "") || !/^https:\/\//.test(d.apple || "")) return null;
    function link(url, label) {
      return el("a", { className: "cc-link", href: url, target: "_blank", rel: "noopener" }, [label]);
    }
    var ios = /iPhone|iPad|iPod/.test(navigator.userAgent || "");
    return el(
      "span",
      { className: "cc-directions" },
      ios
        ? [link(d.apple, "Directions · Apple Maps"), " ", link(d.google, "Google Maps")]
        : [link(d.google, "Directions · Google Maps"), " ", link(d.apple, "Apple Maps")]
    );
  }

  /** "N active tips" for a resource popup or building panel (Phase 10 task 8). */
  function tipSummary(place) {
    return el("p", { className: "cc-meta" }, [tipCountText(place.tip_count)]);
  }

  function parkingTypeLabel(facility) {
    if (facility.facility_type === "deck") return "Deck";
    if (facility.facility_type === "lot") return "Lot";
    return facility.facility_type || "Parking";
  }

  // ---------------------------------------------------------------------------
  // Parking availability (Phase 8 task 3). map_payload's `availability` key
  // (resources/parking_display.py) carries the level and a fill percentage for the meter. Only
  // the level in words is ever shown ("Plenty of space", "Filling up", "Nearly full", "Full"):
  // never the free or total spaces and never a percentage, because the numbers are simulated
  // and a figure looks more exact than it is. Every level is marked "Simulated" beside it. An
  // untracked facility (no total_spaces) says "Availability not tracked" and gets no level.
  // ---------------------------------------------------------------------------

  // Filled bars on the pin's fullness gauge per level: the bar count, not
  // just its colour, tells the levels apart.
  var PARKING_GAUGE_BARS = { plenty: 1, filling: 2, nearly_full: 3 };

  function parkingAvailability(p) {
    return p.availability || { tracked: false, text: "Availability not tracked" };
  }

  /** The pin's accessible name: the place, plus the level in words when it is tracked. */
  function parkingPinTitle(p) {
    var a = parkingAvailability(p);
    return p.name + " — " + (a.tracked ? a.level_label + " (simulated)" : "availability not tracked");
  }

  /** Pin gauge markup: three rising bars, 1-3 filled by fullness level. */
  function parkingGaugeHtml(p) {
    var a = parkingAvailability(p);
    if (!a.tracked || !PARKING_GAUGE_BARS[a.level]) return "";
    var filled = PARKING_GAUGE_BARS[a.level];
    var bars = "";
    for (var i = 1; i <= 3; i++) {
      bars += "<i" + (i <= filled ? ' class="on"' : "") + "></i>";
    }
    return '<span class="cc-park-gauge cc-park-gauge--' + a.level + '" aria-hidden="true">' + bars + "</span>";
  }

  /** "Filling up" + a Simulated tag, or the plain not-tracked line. Used by the hover card. */
  function parkingLevelNode(p) {
    var a = parkingAvailability(p);
    if (!a.tracked) return el("p", { className: "cc-meta cc-park-untracked" }, [a.text]);
    return el("p", { className: "cc-meta cc-park-level cc-park-avail--" + a.level }, [
      el("strong", {}, [a.level_label]),
      " ",
      el("span", { className: "cc-sim-tag" }, ["Simulated"]),
    ]);
  }

  /** Panel block: the level in words with a Simulated tag, a meter, and the note. */
  function parkingAvailabilityNodes(p) {
    var a = parkingAvailability(p);
    if (!a.tracked) return el("p", { className: "cc-meta cc-park-untracked" }, [a.text]);
    var fill = el("span", {});
    fill.style.width = Math.max(0, Math.min(100, a.percent_full)) + "%";
    return el("div", { className: "cc-park-avail cc-park-avail--" + a.level }, [
      el("p", { className: "cc-park-figure" }, [
        el("strong", {}, [a.level_label]),
        " ",
        el("span", { className: "cc-sim-tag" }, ["Simulated"]),
      ]),
      el("span", { className: "cc-park-meter", "aria-hidden": "true" }, [fill]),
      el("p", { className: "cc-meta cc-meta--muted" }, ["Simulated occupancy, not live parking data."]),
    ]);
  }

  /** Search-result subtitle: type plus the level in words. */
  function parkingItemSub(p) {
    var a = parkingAvailability(p);
    return parkingTypeLabel(p) + " · " + (a.tracked ? a.level_label + " (simulated)" : a.text);
  }

  /**
   * Favourite star for a building/resource/parking pin's popup or panel
   * (B-5B task 4). Signed out, it's a link to sign in — the same anonymous
   * treatment the detail pages' star gives (_star_shell.html). Signed in,
   * it's a real toggle button that POSTs to favorite_toggle over fetch
   * with Accept: application/json, so it updates in place with no reload.
   */
  function starShell(targetType, targetId) {
    if (!data.is_authenticated) {
      return el(
        "a",
        { className: "cc-star", href: data.login_url, title: "Sign in to save places" },
        [iconNode("star"), el("span", { className: "cc-visually-hidden" }, ["Sign in to save"])]
      );
    }

    var isFavorited = favoriteIds[targetType].has(targetId);
    var label = el("span", { className: "cc-visually-hidden" }, [
      isFavorited ? "Saved" : "Save",
    ]);
    var button = el(
      "button",
      {
        type: "button",
        className: "cc-star" + (isFavorited ? " cc-star--active" : ""),
        "aria-pressed": isFavorited ? "true" : "false",
        title: isFavorited ? "Remove from Saved" : "Save this place",
      },
      [iconNode("star"), label]
    );

    button.addEventListener("click", function () {
      if (button.disabled) return;
      button.disabled = true;
      fetch(data.favorite_toggle_url, {
        method: "POST",
        headers: {
          "X-CSRFToken": csrfToken(),
          Accept: "application/json",
          "Content-Type": "application/x-www-form-urlencoded",
        },
        body: "target_type=" + encodeURIComponent(targetType) + "&target_id=" + targetId,
      })
        .then(function (response) {
          if (!response.ok) throw new Error("favorite_toggle failed: " + response.status);
          return response.json();
        })
        .then(function (result) {
          var favorited = !!result.favorited;
          if (favorited) favoriteIds[targetType].add(targetId);
          else favoriteIds[targetType].delete(targetId);
          button.classList.toggle("cc-star--active", favorited);
          button.setAttribute("aria-pressed", favorited ? "true" : "false");
          button.title = favorited ? "Remove from Saved" : "Save this place";
          label.textContent = favorited ? "Saved" : "Save";
        })
        .catch(function () {
          // Nothing flipped optimistically, so there's nothing to roll
          // back — the button just stays in its last known-good state.
        })
        .finally(function () {
          button.disabled = false;
        });
    });

    return button;
  }

  function hasFilter() {
    return Object.keys(selectedCategoryIds).length > 0;
  }

  /** True when the Parking Amenity chip is on. Decks and lots are
   * ParkingFacility pins, not that resource category, but students tap
   * this chip expecting parking areas — so those pins stay visible. */
  function parkingAmenityFilterOn() {
    return data.categories.some(function (c) {
      return selectedCategoryIds[c.id] && c.icon_key === "parking-amenity";
    });
  }

  function matchesFilter(r) {
    if (!hasFilter()) return true;
    return r.category_ids.some(function (id) {
      return selectedCategoryIds[id];
    });
  }

  /** The category a resource's pin shows: the first one matching the filter. */
  function displayCategory(r) {
    for (var i = 0; i < r.categories.length; i++) {
      if (!hasFilter() || selectedCategoryIds[r.categories[i].id]) return r.categories[i];
    }
    return null;
  }

  // ---------------------------------------------------------------------------
  // Map and markers
  // ---------------------------------------------------------------------------

  var map = L.map("cc-map", { zoomControl: false }).setView(CAMPUS_CENTER, CAMPUS_ZOOM);
  var allPoints = data.buildings
    .concat(data.resources)
    .concat(data.parking)
    .map(function (p) {
      return [p.lat, p.lng];
    });
  if (allPoints.length > 1) {
    map.fitBounds(allPoints, { padding: [40, 40], maxZoom: 17 });
  }
  // OSM's tile policy blocks requests without a Referer, and Django's default
  // Referrer-Policy (same-origin) strips it, so ask for the origin to be sent.
  // map.css mutes the tiles' colours so the pins stand out.
  var streetLayer = L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 19,
    referrerPolicy: "strict-origin-when-cross-origin",
    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
  });

  // ---------------------------------------------------------------------------
  // Map / Satellite. Only the tiles change: pins, panel, zoom and centre stay.
  // Leaflet swaps the credit along with the layer.
  // ---------------------------------------------------------------------------

  var LAYER_KEY = "cc-map-layer";
  // Leaflet writes attributions as HTML, and this one comes from a setting.
  var credit = document.createElement("span");
  credit.textContent = data.satellite.attribution;
  var tileLayers = {
    map: streetLayer,
    satellite: L.tileLayer(data.satellite.url, {
      maxZoom: 19,
      maxNativeZoom: data.satellite.max_native_zoom,
      attribution: credit.innerHTML,
    }),
  };
  var layerToggle = document.getElementById("cc-layers");

  function showLayer(name) {
    Object.keys(tileLayers).forEach(function (key) {
      if (key === name) tileLayers[key].addTo(map);
      else map.removeLayer(tileLayers[key]);
    });
    // map.css mutes or darkens the street tiles; photographs are left as they are.
    map.getContainer().classList.toggle("cc-map--satellite", name === "satellite");
    layerToggle.querySelectorAll("button").forEach(function (button) {
      button.setAttribute("aria-pressed", String(button.getAttribute("data-layer") === name));
    });
  }

  function savedLayer() {
    try {
      return window.localStorage.getItem(LAYER_KEY) === "satellite" ? "satellite" : "map";
    } catch (error) {
      console.warn("Storage is blocked, so the map view is not remembered.", error);
      return "map";
    }
  }

  layerToggle.addEventListener("click", function (event) {
    var button = event.target.closest("button[data-layer]");
    if (!button) return;
    var name = button.getAttribute("data-layer");
    showLayer(name);
    try {
      window.localStorage.setItem(LAYER_KEY, name);
    } catch (error) {
      console.warn("Storage is blocked, so the map view is not remembered.", error);
    }
  });

  var LayerControl = L.Control.extend({
    options: { position: "topright" },
    onAdd: function () {
      layerToggle.hidden = false;
      L.DomEvent.disableClickPropagation(layerToggle);
      L.DomEvent.disableScrollPropagation(layerToggle);
      return layerToggle;
    },
  });
  new LayerControl().addTo(map);
  // Keyboard order is DOM order: the controls come before the pins, not after all of them.
  map.getContainer().prepend(map.getContainer().querySelector(".leaflet-control-container"));
  showLayer(savedLayer());

  // On a phone the search card covers the top of the map, so the toggle sits just under it.
  var floatCard = document.getElementById("cc-float");
  if (window.ResizeObserver) {
    new ResizeObserver(function () {
      map.getContainer().style.setProperty(
        "--cc-float-bottom", floatCard.offsetTop + floatCard.offsetHeight + "px"
      );
    }).observe(floatCard);
  }

  // On a phone the open place sheet covers the bottom, where the credit has to stay readable.
  var sheet = document.getElementById("cc-sheet");
  if (window.ResizeObserver) {
    new ResizeObserver(function () {
      map.getContainer().style.setProperty("--cc-sheet-height", sheet.offsetHeight + "px");
    }).observe(sheet);
  }

  // Building name tags, close in only: further out they would cover each other.
  var NAME_ZOOM = 18;
  function syncNameTags() {
    map.getContainer().classList.toggle("cc-map--names", map.getZoom() >= NAME_ZOOM);
  }
  map.on("zoom", syncNameTags);
  syncNameTags();

  function nameTagHtml(name) {
    var tag = document.createElement("span");
    tag.className = "cc-pin-name";
    tag.setAttribute("aria-hidden", "true"); // the pin already has this as its accessible name
    tag.textContent = name;
    return tag.outerHTML;
  }

  var pinLayer = L.layerGroup().addTo(map);

  /**
   * Give a pin's element what the hover card and assistive tech need: which place it is, an
   * accessible name, and no browser tooltip (the hover card replaces it). Run when the pin is
   * added to the map and again whenever its icon is replaced.
   */
  function tagMarkerElement(marker) {
    var node = marker.getElement();
    if (!node || !marker.ccPlace) return;
    node.setAttribute("data-place", marker.ccPlace.kind + ":" + marker.ccPlace.place.id);
    node.setAttribute(
      "aria-label",
      marker.ccPlace.kind === "parking" ? parkingPinTitle(marker.ccPlace.place) : marker.ccPlace.place.name
    );
    node.removeAttribute("title");
    if (selected && selected.place === marker.ccPlace.place) node.classList.add("cc-marker--selected");
  }

  function registerMarker(marker, kind, place) {
    marker.ccPlace = { kind: kind, place: place };
    marker.on("add", function () {
      tagMarkerElement(marker);
    });
  }

  function resourceIcon(r) {
    var category = displayCategory(r);
    var key = category ? category.icon_key : "default";
    var size = r.building ? SIZE_IN_BUILDING : SIZE_STANDALONE;
    return L.divIcon({
      className: "cc-marker",
      html:
        '<span class="cc-pin" style="--pin:' + colorFor(key) + '">' + svg(key) + "</span>" +
        tipPinHtml(r),
      iconSize: [size, size],
      iconAnchor: [size / 2, size / 2],
      popupAnchor: [0, -size / 2],
    });
  }

  data.resources.forEach(function (r) {
    r.iconKey = null;
    r.marker = L.marker([r.displayLat, r.displayLng], {
      title: r.name,
      alt: r.name,
      riseOnHover: true,
    });
    registerMarker(r.marker, "resource", r);
    r.marker.on("click", function () {
      openResourcePanel(r);
    });
  });

  data.buildings.forEach(function (b) {
    b.marker = L.marker([b.lat, b.lng], {
      title: b.name,
      alt: b.name,
      zIndexOffset: 1000, // building pins always sit above resource pins
      icon: L.divIcon({
        className: "cc-marker cc-marker--building",
        html:
          '<span class="cc-pin cc-pin--building">' +
          svg("building") +
          '</span><span class="cc-badge" hidden></span>' +
          tipPinHtml(b) +
          nameTagHtml(b.name),
        iconSize: [SIZE_BUILDING, SIZE_BUILDING],
        iconAnchor: [SIZE_BUILDING / 2, SIZE_BUILDING / 2],
      }),
    });
    registerMarker(b.marker, "building", b);
    b.marker.on("click", function () {
      openBuildingPanel(b);
    });
  });

  data.parking.forEach(function (p) {
    p.marker = L.marker([p.lat, p.lng], {
      title: parkingPinTitle(p),
      alt: parkingPinTitle(p),
      zIndexOffset: 500,
      riseOnHover: true,
      icon: L.divIcon({
        className: "cc-marker cc-marker--parking",
        html: '<span class="cc-pin cc-pin--parking">' + svg("parking-facility") + "</span>" + parkingGaugeHtml(p),
        iconSize: [SIZE_PARKING, SIZE_PARKING],
        iconAnchor: [SIZE_PARKING / 2, SIZE_PARKING / 2],
      }),
    });
    registerMarker(p.marker, "parking", p);
    p.marker.on("click", function () {
      openParkingPanel(p);
    });
  });

  // Event pins (Phase 7 task 10): no filter governs which events show —
  // the "Events" toggle (item 6) hides every *other* pin instead, so
  // these go straight onto pinLayer once at setup rather than through
  // setVisible/refreshPins like resources do.
  Object.keys(eventsByBuildingId).forEach(function (buildingId) {
    var building = buildingsById[buildingId];
    var events = eventsByBuildingId[buildingId];
    if (!building) return;
    // Offset north-east of the building pin by RING_METRES, the same
    // distance co-located resources fan out by — at the building's exact
    // coordinates the event pin would sit directly under it (building has
    // the higher zIndexOffset) and never be visible or clickable.
    var metresPerDegLat = 111320;
    var metresPerDegLng = 111320 * Math.cos((building.lat * Math.PI) / 180);
    var eventLat = building.lat + RING_METRES / metresPerDegLat;
    var eventLng = building.lng + RING_METRES / metresPerDegLng;
    var marker = L.marker([eventLat, eventLng], {
      title: events.length === 1 ? events[0].title : events.length + " events at " + building.name,
      alt: "Events",
      zIndexOffset: 800,
      icon: L.divIcon({
        className: "cc-marker cc-marker--event",
        html:
          '<span class="cc-pin cc-pin--event">' +
          svg("calendar") +
          '</span><span class="cc-badge"' +
          (events.length > 1 ? "" : " hidden") +
          ">" +
          events.length +
          "</span>",
        iconSize: [SIZE_PARKING, SIZE_PARKING],
        iconAnchor: [SIZE_PARKING / 2, SIZE_PARKING / 2],
      }),
    });
    marker.bindPopup(function () {
      return el(
        "div",
        {},
        [el("strong", {}, ["Events this week"])].concat(
          events.map(function (e) {
            return el("p", { className: "cc-meta" }, [
              el("a", { className: "cc-link", href: e.detail_url }, [e.title]),
              el("span", { className: "cc-meta cc-meta--muted" }, [
                " — " + e.club_name + " · " + formatEventTime(e.start_time),
              ]),
            ]);
          })
        )
      );
    });
    pinLayer.addLayer(marker);
  });

  function setVisible(marker, visible) {
    if (visible && !pinLayer.hasLayer(marker)) pinLayer.addLayer(marker);
    if (!visible && pinLayer.hasLayer(marker)) pinLayer.removeLayer(marker);
  }

  /**
   * Re-apply the category filter and recompute which in-building resource pins
   * are hidden under their building at the current zoom. Called on every zoom
   * change and filter change.
   */
  function refreshPins() {
    var overlapPx = (SIZE_BUILDING + SIZE_IN_BUILDING) / 2 - 4;

    data.buildings.forEach(function (b) {
      var matching = b.resources.filter(matchesFilter);
      // With a filter on, a building with nothing matching drops out too.
      // The Events toggle (item 6) overrides all of that: every building
      // drops out, open or not, while it's on.
      var showBuilding =
        !eventsOnlyFilter &&
        (!hasFilter() || matching.length > 0 || b === openBuilding) &&
        (notFullOk(b) || b === openBuilding);
      setVisible(b.marker, showBuilding);

      var buildingPoint = map.latLngToLayerPoint([b.lat, b.lng]);
      b.hiddenCount = 0;
      matching.forEach(function (r) {
        var point = map.latLngToLayerPoint([r.displayLat, r.displayLng]);
        r.hiddenUnderBuilding = showBuilding && point.distanceTo(buildingPoint) < overlapPx;
        if (r.hiddenUnderBuilding) b.hiddenCount++;
      });
    });

    data.resources.forEach(function (r) {
      var isOpen = selected && selected.place === r;
      var visible =
        !eventsOnlyFilter && matchesFilter(r) && !r.hiddenUnderBuilding && (notFullOk(r) || isOpen);
      if (visible) {
        var category = displayCategory(r);
        var key = category ? category.icon_key : "default";
        if (r.iconKey !== key) {
          r.marker.setIcon(resourceIcon(r));
          tagMarkerElement(r.marker);
          r.iconKey = key;
        }
      }
      setVisible(r.marker, visible);
    });

    data.parking.forEach(function (p) {
      var showParking =
        !eventsOnlyFilter &&
        (!hasFilter() || parkingAmenityFilterOn() || p === openParking) &&
        (notFullOk(p) || p === openParking);
      setVisible(p.marker, showParking);
    });

    // A building marker's element only exists while it is on the map, so the
    // badges are written after every marker has been added or removed.
    data.buildings.forEach(function (b) {
      var badge = b.marker.getElement() && b.marker.getElement().querySelector(".cc-badge");
      if (badge) {
        badge.textContent = b.hiddenCount;
        badge.hidden = !b.hiddenCount;
      }
    });
  }

  map.on("zoomend", refreshPins);

  /**
   * Fly to a point, shifting the target so it lands in the part of the map not covered by
   * the open panel: the bottom sheet on phones, the right-hand panel on wide screens.
   */
  function flyToVisible(lat, lng, zoom) {
    var offsetX = 0;
    var offsetY = 0;
    if (!panel.hidden) {
      if (window.matchMedia("(max-width: 759px)").matches) offsetY = panel.offsetHeight / 2;
      else offsetX = panel.offsetWidth / 2;
    }
    var target = map.project([lat, lng], zoom).add([offsetX, offsetY]);
    map.flyTo(map.unproject(target, zoom), zoom, { duration: 0.6 });
  }


  // ---------------------------------------------------------------------------
  // Panel (a place's details), search results and the hover card
  // ---------------------------------------------------------------------------

  var app = document.querySelector(".cc-app");
  var panel = document.getElementById("cc-sheet");
  var resultsBox = document.getElementById("cc-results");
  var hoverCard = document.getElementById("cc-hover");

  // The place whose panel is open: {kind: "building" | "resource" | "parking", place}.
  var selected = null;
  // Phones: the bottom sheet is open to its full height, or collapsed to its header.
  var sheetExpanded = true;

  function setResults(nodes, idle) {
    resultsBox.replaceChildren.apply(
      resultsBox,
      nodes.filter(function (node) {
        return node != null;
      })
    );
    resultsBox.classList.toggle("cc-results--idle", Boolean(idle));
    resultsBox.scrollTop = 0;
  }

  /** Search results, or the idle hint when there is no search or filter. */
  function showResultsOrIdle() {
    if (query || hasFilter()) renderResults();
    else renderIdle();
  }

  /** "N known issues" (open and in-progress reports), or null when there are none. */
  function issueChip(place) {
    var n = place && place.known_issues;
    if (!n) return null;
    return el("span", { className: "cc-issue-chip" }, [n + (n === 1 ? " known issue" : " known issues")]);
  }

  function resourceItem(r, subtitle) {
    var category = displayCategory(r) || r.categories[0];
    var key = category ? category.icon_key : "default";
    return el("li", {}, [
      el("button", { type: "button", className: "cc-item", onclick: function () { openResourcePanel(r); } }, [
        iconNode(key, colorFor(key)),
        el("span", {}, [
          el("span", { className: "cc-item-name" }, [r.name]),
          el("span", { className: "cc-item-sub" }, [subtitle]),
        ]),
        issueChip(r),
        crowdTag(r),
      ]),
    ]);
  }

  /**
   * "N buildings, M resources and P parking facilities", counting only what
   * the filter shows. Parking pins show with no filter or with the Parking
   * Amenity chip on (see parkingAmenityFilterOn), so they're only counted then.
   */
  function shownCountText() {
    if (eventsOnlyFilter) {
      return data.events.length + (data.events.length === 1 ? " event" : " events") + " this week.";
    }
    var parkingNote = data.parking.length ? " and " + data.parking.length + " parking facilities" : "";
    if (!hasFilter()) {
      return (
        data.buildings.length + " buildings, " + data.resources.length + " resources" +
        parkingNote + " on the map."
      );
    }
    var buildings = data.buildings.filter(function (b) {
      return b.resources.some(matchesFilter);
    }).length;
    var resources = data.resources.filter(matchesFilter).length;
    var parkingShown = parkingAmenityFilterOn() && data.parking.length;
    return (
      "Showing " + buildings + " of " + data.buildings.length + " buildings and " +
      resources + " of " + data.resources.length + " resources." +
      (parkingShown ? " Parking decks and lots stay shown." : "")
    );
  }

  function renderIdle() {
    var hint = eventsOnlyFilter
      ? "Tap an event pin to see its details. " + shownCountText()
      : "Tap a pin to see a place, or search for one. " + shownCountText() +
        (notFullFilter ? " Places reported full are hidden." : "");
    setResults([el("p", { className: "cc-hint" }, [hint])], true);
  }

  /**
   * Show a message over the map when the category filter matches nothing,
   * so an empty map never looks like a broken one.
   */
  var emptyOverlay = document.getElementById("cc-map-empty");

  function renderEmptyOverlay() {
    if (eventsOnlyFilter) {
      var noEvents = data.events.length === 0;
      emptyOverlay.hidden = !noEvents;
      if (!noEvents) return;
      emptyOverlay.replaceChildren(
        el("p", {}, ["No events on the map this week."]),
        el("button", { type: "button", className: "cc-link", onclick: toggleEventsOnly }, ["Clear filter"])
      );
      return;
    }
    // Parking pins stay up under the Parking Amenity chip, so the map isn't
    // empty then even if no resource carries that category.
    var parkingShown = parkingAmenityFilterOn() && data.parking.length > 0;
    var empty = hasFilter() && !parkingShown && !data.resources.some(matchesFilter);
    emptyOverlay.hidden = !empty;
    if (!empty) return;
    var names = data.categories
      .filter(function (c) {
        return selectedCategoryIds[c.id];
      })
      .map(function (c) {
        return c.name;
      })
      .join(" or ");
    emptyOverlay.replaceChildren(
      el("p", {}, ["Nothing tagged " + names + " is on the map yet."]),
      el("button", { type: "button", className: "cc-link", onclick: clearFilter }, ["Clear filter"])
    );
  }

  // -- Access, hours and walk time, from what the payload already carries ------

  var ACCESS_LABELS = {
    open: "Open to all",
    id_required: "49er ID required",
    restricted: "Restricted",
  };
  // The pill says Open or Closed. A 49er ID door is open to students, so it reads Open.
  var ACCESS_PILLS = {
    open: { label: "Open", tone: "rest" },
    id_required: { label: "Open", tone: "food" },
    restricted: { label: "Closed", tone: "warn" },
  };
  var UNKNOWN_PILL = { label: "Hours unknown", tone: "mute" };

  /** The building's door access, for a building or a resource inside one; else null. */
  function accessOf(kind, place) {
    if (kind === "building") return place.access || null;
    if (kind === "resource" && place.building) return place.building.access || null;
    return null;
  }

  /** A building with no published door schedule carries `service` (Open now, Closed or
   * Reservation only, from the facility's own hours); it replaces the door-access wording, which
   * would call it "Restricted". Null for every other building. */
  function serviceOf(kind, place) {
    if (kind === "building") return place.service || null;
    if (kind === "resource" && place.building) return place.building.service || null;
    return null;
  }

  function accessPill(kind, place) {
    var service = serviceOf(kind, place);
    if (service) return { label: service.label, tone: service.tone };
    var access = accessOf(kind, place);
    return (access && ACCESS_PILLS[access.level]) || UNKNOWN_PILL;
  }

  function formatClock(hhmm) {
    var parts = hhmm.split(":");
    var hour = Number(parts[0]);
    var minute = Number(parts[1]);
    if (hour === 23 && minute === 59) return "midnight";
    return (hour % 12 || 12) + (minute ? ":" + String(minute).padStart(2, "0") : "") + (hour >= 12 ? " PM" : " AM");
  }

  /**
   * Today's hours or access wording. Times are shown only when they come from a
   * published schedule (term, break, holiday): the building's typical hours are
   * never shown to students, only the access level they imply (site rule).
   */
  function accessLine(kind, place) {
    var service = serviceOf(kind, place);
    if (service) {
      var spans = service.windows.map(function (w) {
        return formatClock(w.start) + " to " + formatClock(w.end);
      });
      return spans.length ? "Today " + spans.join(", ") + " · " + service.label : service.label;
    }
    var access = accessOf(kind, place);
    var fallback = (kind === "building" ? place.hours : place.hours || (place.building && place.building.hours)) || "";
    if (!access || !ACCESS_LABELS[access.level]) return fallback || "Access schedule not listed";
    var label = ACCESS_LABELS[access.level];
    if (access.basis !== "typical_hours" && access.today_windows && access.today_windows.length) {
      var windows = access.today_windows.map(function (w) {
        return formatClock(w.start) + " to " + formatClock(w.end);
      });
      return "Today " + windows.join(", ") + " · " + label;
    }
    return label;
  }

  /** Minutes on foot from the last Near me run, when this place is in it; else null. */
  function walkMinutesFor(kind, place) {
    if (!nearMe || !nearMe.results) return null;
    var ids = kind === "building" ? place.resources.map(function (r) { return r.id; }) : kind === "resource" ? [place.id] : [];
    var best = null;
    nearMe.results.forEach(function (result) {
      if (ids.indexOf(result.id) !== -1 && (best == null || result.walk < best)) best = result.walk;
    });
    return best;
  }

  function pillNode(text, tone) {
    return el("span", { className: "cc-pill cc-pill--" + tone }, [text]);
  }

  function timeAgo(iso) {
    var minutes = Math.round((Date.now() - new Date(iso).getTime()) / 60000);
    if (minutes < 1) return "just now";
    if (minutes < 60) return minutes + " min ago";
    var hours = Math.round(minutes / 60);
    return hours < 48 ? hours + " h ago" : Math.round(hours / 24) + " days ago";
  }

  /** "expires in 2 h" / "expires in 3 days" for a tip's expires_at; "" when it never expires. */
  function expiresText(iso) {
    if (!iso) return "";
    var minutes = Math.round((new Date(iso).getTime() - Date.now()) / 60000);
    if (minutes < 1) return " · expires soon";
    if (minutes < 60) return " · expires in " + minutes + " min";
    var hours = Math.round(minutes / 60);
    return " · expires in " + (hours < 48 ? hours + " h" : Math.round(hours / 24) + " days");
  }

  // -- The panel ------------------------------------------------------------

  /** Un-highlight whichever pin is open, without redrawing. */
  function markSelected(on) {
    if (!selected || !selected.place.marker || !selected.place.marker.getElement()) return;
    selected.place.marker.getElement().classList.toggle("cc-marker--selected", on);
  }

  function clearSelection() {
    markSelected(false);
    openBuilding = null;
    openParking = null;
    openResource = null;
    selected = null;
  }

  function selectPlace(kind, place) {
    if (selected && selected.place !== place) markSelected(false);
    clearOpenKeys();
    selected = { kind: kind, place: place };
    if (kind === "building") openBuilding = place;
    else if (kind === "parking") openParking = place;
    else openResource = place;
    refreshPins();
    markSelected(true);
  }

  function clearOpenKeys() {
    openBuilding = null;
    openParking = null;
    openResource = null;
  }

  function toggleSheet() {
    sheetExpanded = !sheetExpanded;
    panel.classList.toggle("cc-sheet--collapsed", !sheetExpanded);
    var button = document.getElementById("cc-sheet-toggle");
    if (!button) return;
    button.setAttribute("aria-expanded", String(sheetExpanded));
    button.setAttribute("aria-label", sheetExpanded ? "Collapse details" : "Expand details");
    button.replaceChildren(iconNode(sheetExpanded ? "down" : "up"));
  }

  // -- Crowding (Phase 20d): a dot plus words, from the payload's crowd and crowd_age_min -------

  var pageLoadedAt = Date.now();

  /** "just now", "15 min ago", "2 hours ago": the report's age, counted on from page load. */
  function crowdAgeText(place) {
    var minutes = (place.crowd_age_min || 0) + Math.floor((Date.now() - pageLoadedAt) / 60000);
    if (minutes < 1) return "just now";
    if (minutes < 60) return minutes + " min ago";
    var hours = Math.floor(minutes / 60);
    return hours + (hours === 1 ? " hour ago" : " hours ago");
  }

  /** "Busy, reported 15 min ago" with a coloured dot (the words carry it, the dot is decoration);
   * null when the place has no live signal. */
  function crowdNode(place) {
    if (!place.crowd || !place.crowd_label) return null;
    return el("p", { className: "cc-meta cc-crowd" }, [
      el("span", { className: "cc-crowd-dot cc-crowd-dot--" + place.crowd, "aria-hidden": "true" }),
      el("span", { className: "cc-visually-hidden" }, ["Crowding: "]),
      place.crowd_label + ", reported " + crowdAgeText(place),
    ]);
  }

  /** The small dot and word on a result row ("Quiet", "Moderate", "Busy"; same words as the panel,
   * from the payload); null with no live signal. The dot is decoration, the words carry it. */
  function crowdTag(place) {
    if (!place || !place.crowd || !place.crowd_label) return null;
    return el("span", { className: "cc-crowd cc-crowd--inline" }, [
      el("span", { className: "cc-crowd-dot cc-crowd-dot--" + place.crowd, "aria-hidden": "true" }),
      el("span", { className: "cc-visually-hidden" }, ["Crowding: "]),
      place.crowd_label,
    ]);
  }

  function panelHead(iconKey, color, name, sub, star, crowd) {
    return el("div", { className: "cc-panel-head" }, [
      el("span", { className: "cc-ico-tile", style: "--tile:" + color }, [iconNode(iconKey)]),
      el("div", { className: "cc-panel-title" }, [
        el("h2", { id: "cc-panel-title", tabindex: "-1" }, [name]),
        el("p", { className: "cc-meta" }, [sub]),
        crowd || null,
      ]),
      star,
      el(
        "button",
        {
          type: "button",
          id: "cc-sheet-toggle",
          className: "cc-icon-btn cc-sheet-toggle",
          "aria-expanded": String(sheetExpanded),
          "aria-controls": "cc-sheet-body",
          "aria-label": sheetExpanded ? "Collapse details" : "Expand details",
          onclick: toggleSheet,
        },
        [iconNode(sheetExpanded ? "down" : "up")]
      ),
      el("button", { type: "button", className: "cc-icon-btn cc-close", "aria-label": "Close panel", onclick: closeOpenPanel }, [
        iconNode("close"),
      ]),
    ]);
  }

  /** Directions (the existing links), Details and Report, in one row. */
  function panelActions(directions, detailsHref, report) {
    return el("div", { className: "cc-panel-actions" }, [
      directions,
      detailsHref ? el("a", { className: "cc-btn", href: detailsHref }, ["Details"]) : null,
      report,
    ]);
  }

  /**
   * One tip's vote control (Phase 20c; the stacked layout and shared class names are Phase 20e): an
   * up arrow (Still true) and a down arrow (No longer true: sends kind=resolved). Signed in, they post to the tip_vote
   * route with `Accept: application/json` (the favourite star's pattern) and update in place from
   * the reply: counts, your own choice (aria-pressed), and the row goes away when the tip is now
   * resolved. A refused vote (already resolved, expired) shows its message under the arrows.
   * Signed out, the arrows are links to log in that come back to this page. The resource and
   * building pages draw the same control server-side (resources/_tip_votes.html, tip-votes.js).
   */
  var TIP_VOTES = [
    { kind: "confirm", icon: "up", label: "Still true", noun: "confirmed", countKey: "confirm_count" },
    { kind: "resolved", icon: "down", label: "No longer true", noun: "marked resolved", countKey: "resolved_count" },
  ];

  /** The same stack as the detail pages (resources/_tip_votes.html): up arrow, confirmed count,
   * down arrow with the resolved count beside it only above zero. Same class names. */
  function tipVoteControls(tip, place) {
    var group = el("div", { className: "cc-votes" }, []);
    var pill = el("div", { className: "cc-votes-form" }, []);
    group.appendChild(pill);
    function labelFor(v) {
      return v.label + " (" + (tip[v.countKey] || 0) + " " + v.noun + ")";
    }
    if (!data.is_authenticated) {
      var next = encodeURIComponent(window.location.pathname + window.location.search);
      var href = data.login_url + "?next=" + next;
      TIP_VOTES.forEach(function (v, i) {
        var link = el("a", { className: "cc-vote-btn", href: href, "aria-label": "Sign in to vote: " + labelFor(v), title: "Sign in to vote" }, [
          iconNode(v.icon),
          v.kind === "resolved" && tip.resolved_count ? el("span", {}, [String(tip.resolved_count)]) : null,
        ]);
        pill.appendChild(link);
        if (i === 0) pill.appendChild(el("span", { className: "cc-vote-count" }, [String(tip.confirm_count || 0)]));
      });
      return group;
    }
    var message = el("span", { className: "cc-vote-error", role: "alert", hidden: true }, []);
    var buttons = {};
    var confirmCount = el("span", { className: "cc-vote-count", "aria-hidden": "true" }, [String(tip.confirm_count || 0)]);
    function paint() {
      confirmCount.textContent = String(tip.confirm_count || 0);
      TIP_VOTES.forEach(function (v) {
        var b = buttons[v.kind];
        var mine = tip.my_vote === v.kind;
        b.setAttribute("aria-pressed", mine ? "true" : "false");
        b.classList.toggle("cc-vote-btn--mine", mine);
        b.setAttribute("aria-label", labelFor(v));
        b.setAttribute("title", labelFor(v));
      });
      var down = buttons.resolved;
      var count = down.querySelector("[data-resolved-count]");
      if (tip.resolved_count > 0) {
        if (!count) {
          count = el("span", { "data-resolved-count": "", "aria-hidden": "true" }, []);
          down.appendChild(count);
        }
        count.textContent = String(tip.resolved_count);
      } else if (count) {
        count.remove();
      }
    }
    // Buttons stay disabled from the click until the reply and for a short lockout after it, so a
    // double click sends one vote and cannot undo itself (its second click would land on the
    // now-highlighted arrow, which clears the vote).
    var LOCKOUT_MS = 600;
    var unlock = null;
    var sending = false;
    function setBusy(busy) {
      TIP_VOTES.forEach(function (v) { buttons[v.kind].disabled = busy; });
    }
    function show(text) {
      message.textContent = text;
      message.hidden = !text;
    }
    TIP_VOTES.forEach(function (v, i) {
      var button = el("button", { type: "button", className: "cc-vote-btn", "aria-pressed": "false" }, [iconNode(v.icon)]);
      buttons[v.kind] = button;
      button.addEventListener("click", function () {
        if (button.disabled || sending) return;
        sending = true;
        setBusy(true);
        show("");
        // Your own highlighted arrow removes your vote ("clear"); the other one casts it.
        var kind = tip.my_vote === v.kind ? "clear" : v.kind;
        fetch(data.tip_vote_url.replace("/0/", "/" + tip.id + "/"), {
          method: "POST",
          headers: {
            "X-CSRFToken": csrfToken(),
            Accept: "application/json",
            "Content-Type": "application/x-www-form-urlencoded",
          },
          body: "kind=" + kind,
        })
          .then(function (response) {
            var type = response.headers.get("Content-Type") || "";
            if (type.indexOf("application/json") === -1) throw new Error("not json");
            return response.json();
          })
          .then(function (result) {
            if (typeof result.confirm_count === "number") {
              tip.confirm_count = result.confirm_count;
              tip.resolved_count = result.resolved_count;
            }
            if (!result.ok) {
              show(result.error || "That vote could not be saved.");
              if (result.status === "resolved") removeTipFromPlace(place, tip);
              return;
            }
            tip.my_vote = result.my_vote;
            if (result.status === "resolved") {
              removeTipFromPlace(place, tip);
              return;
            }
            paint();
          })
          .catch(function () {
            show("Your vote was not saved. Check your connection, or sign in again, then try once more.");
          })
          .finally(function () {
            sending = false;
            clearTimeout(unlock);
            unlock = setTimeout(function () { setBusy(false); }, LOCKOUT_MS);
          });
      });
      pill.appendChild(button);
      if (i === 0) pill.appendChild(confirmCount);
    });
    group.appendChild(message);
    paint();
    return group;
  }

  /** A resolved tip is gone from the map: drop it from the payload and redraw the open panel and pins. */
  function removeTipFromPlace(place, tip) {
    place.tips = (place.tips || []).filter(function (t) { return t.id !== tip.id; });
    place.tip_count = Math.max(0, (place.tip_count || 1) - 1);
    refreshPins();
    refreshOpenPanel();
  }

  /** Active tips: the newest few from the payload, each with its vote arrows. */
  function tipsSection(place, detailsHref) {
    var count = place.tip_count || 0;
    var nodes = [el("h3", { className: "cc-group-label" }, ["Active tips"])];
    if (!count) {
      nodes.push(el("p", { className: "cc-hint" }, ["No active tips yet."]));
    } else {
      nodes.push(tipSummary(place));
      nodes.push(
        el(
          "ul",
          { className: "cc-tips" },
          (place.tips || []).map(function (tip) {
            return el("li", { className: "cc-tip-row", "data-tip-id": String(tip.id) }, [
              el("div", { className: "cc-tip-head" }, [
                el("span", { className: "cc-tip-badge cc-tip-badge--" + tip.type }, [tip.label]),
                el("span", { className: "cc-tip-meta" }, [timeAgo(tip.created_at) + expiresText(tip.expires_at)]),
                tipVoteControls(tip, place),
              ]),
              tip.text ? el("p", { className: "cc-tip-copy" }, [tip.text]) : null,
            ]);
          })
        )
      );
    }
    if (detailsHref) {
      nodes.push(
        el("a", { className: "cc-link", href: detailsHref + "#tips" }, [
          count ? "See all tips" : "Add a tip",
        ])
      );
    }
    return el("section", { className: "cc-panel-section" }, nodes);
  }

  function showPanel(head, actions, sections) {
    panel.replaceChildren(head, actions, el("div", { id: "cc-sheet-body", className: "cc-sheet-body" }, sections));
    panel.hidden = false;
    panel.classList.toggle("cc-sheet--collapsed", !sheetExpanded);
    panel.scrollTop = 0;
    app.classList.add("cc-app--panel");
    hideHover();
  }

  function focusPanelTitle() {
    var title = document.getElementById("cc-panel-title");
    if (title) title.focus({ preventScroll: true });
  }

  function walkText(minutes) {
    return minutes == null ? null : walkLabel(minutes);
  }

  /** `quiet`: re-render in place (a filter changed) without moving the map or focus. */
  function openResourcePanel(r, quiet) {
    selectPlace("resource", r);
    var category = displayCategory(r) || r.categories[0];
    var key = category ? category.icon_key : "default";
    var href = detailUrl(mapDataset.resourceUrl, r.id);
    var sub = [
      categoryNames(r),
      r.building ? r.building.name : "Not inside a building",
      floorLabel(r.floor),
      walkText(walkMinutesFor("resource", r)),
    ]
      .filter(Boolean)
      .join(" · ");
    var sections = [
      tipsSection(r, href),
      el("section", { className: "cc-panel-section" }, [
        el("h3", { className: "cc-group-label" }, ["Hours and access"]),
        el("p", { className: "cc-meta" }, [accessLine("resource", r)]),
        r.description ? el("p", { className: "cc-meta cc-meta--muted" }, [r.description]) : null,
        r.building
          ? el("button", { type: "button", className: "cc-link", onclick: function () { openBuildingPanel(r.building); } }, [
              "Open " + r.building.name,
            ])
          : null,
      ]),
    ];
    showPanel(
      panelHead(key, colorFor(key), r.name, sub, starShell("resource", r.id), crowdNode(r)),
      panelActions(directionsLinks(r), href, reportLink("resource", r.id)),
      sections
    );
    if (quiet) return;
    flyToVisible(r.displayLat, r.displayLng, BUILDING_ZOOM);
    focusPanelTitle();
  }

  function openBuildingPanel(b, quiet) {
    selectPlace("building", b);
    var href = detailUrl(mapDataset.buildingUrl, b.id);
    var inside = b.resources.filter(matchesFilter);
    var filteredOut = b.resources.length - inside.length;
    var events = eventsByBuildingId[b.id] || [];
    var sub = [
      "Building " + b.campus_number,
      walkText(walkMinutesFor("building", b)),
      accessLine("building", b),
    ]
      .filter(Boolean)
      .join(" · ");

    var insideNodes = [el("h3", { className: "cc-group-label" }, ["Inside (" + inside.length + ")"])];
    if (inside.length) {
      var items = inside.map(function (r) {
        return resourceItem(r, [categoryNames(r), floorLabel(r.floor)].filter(Boolean).join(" · "));
      });
      insideNodes.push(el("ul", { className: "cc-list" }, items.slice(0, INSIDE_SHOWN)));
      if (items.length > INSIDE_SHOWN) {
        insideNodes.push(
          el("details", { className: "cc-more" }, [
            el("summary", {}, ["Show " + (items.length - INSIDE_SHOWN) + " more"]),
            el("ul", { className: "cc-list" }, items.slice(INSIDE_SHOWN)),
          ])
        );
      }
    } else {
      insideNodes.push(el("p", { className: "cc-hint" }, ["No resources listed in this building yet."]));
    }
    if (filteredOut) {
      insideNodes.push(el("p", { className: "cc-hint" }, [filteredOut + " more hidden by the category filter."]));
    }

    var weekNodes = [el("h3", { className: "cc-group-label" }, ["This week (" + events.length + ")"])];
    if (events.length) {
      weekNodes.push(
        el(
          "ul",
          { className: "cc-list" },
          events.map(function (e) {
            return el("li", {}, [
              el("a", { className: "cc-event-row", href: e.detail_url }, [
                el("span", { className: "cc-item-name" }, [e.title]),
                el("span", { className: "cc-item-sub" }, [e.club_name + " · " + formatEventTime(e.start_time)]),
              ]),
            ]);
          })
        )
      );
    } else {
      weekNodes.push(el("p", { className: "cc-hint" }, ["No events here this week."]));
    }

    showPanel(
      panelHead("building", "var(--accent)", b.name, sub, starShell("building", b.id), crowdNode(b)),
      panelActions(directionsLinks(b), href, reportLink("building", b.id)),
      [
        b.description ? el("p", { className: "cc-meta cc-meta--muted" }, [b.description]) : null,
        tipsSection(b, href),
        el("section", { className: "cc-panel-section" }, insideNodes),
        el("section", { className: "cc-panel-section" }, weekNodes),
      ]
    );
    if (quiet) return;
    flyToVisible(b.lat, b.lng, BUILDING_ZOOM);
    focusPanelTitle();
  }

  /**
   * Parking deck or lot panel (Group D's pins). Since Phase 8 it shows the
   * simulated availability from the payload's `availability` key (see
   * parkingAvailabilityNodes), or "Availability not tracked".
   */
  function openParkingPanel(p, quiet) {
    selectPlace("parking", p);
    showPanel(
      panelHead(
        "parking-facility",
        colorFor("parking-facility"),
        p.name,
        [parkingTypeLabel(p), p.permit_type].filter(Boolean).join(" · "),
        starShell("parking", p.id)
      ),
      panelActions(directionsLinks(p), null, reportLink("parking", p.id)),
      [parkingAvailabilityNodes(p), p.rate_details ? el("p", { className: "cc-meta cc-meta--muted" }, [p.rate_details]) : null]
    );
    if (quiet) return;
    flyToVisible(p.lat, p.lng, BUILDING_ZOOM);
    focusPanelTitle();
  }

  /** Re-draw the open panel after something it shows changed (a category chip). */
  function refreshOpenPanel() {
    if (!selected) return;
    if (selected.kind === "building") openBuildingPanel(selected.place, true);
    else if (selected.kind === "parking") openParkingPanel(selected.place, true);
    else openResourcePanel(selected.place, true);
  }

  function closeOpenPanel() {
    var returnTo = selected && selected.place.marker && selected.place.marker.getElement();
    var focusWasInside = panel.contains(document.activeElement);
    clearSelection();
    refreshPins();
    panel.hidden = true;
    panel.replaceChildren();
    app.classList.remove("cc-app--panel");
    hideHover();
    if (focusWasInside && returnTo && document.body.contains(returnTo)) returnTo.focus({ preventScroll: true });
    if (window.location.hash) history.replaceState(null, "", window.location.pathname + window.location.search);
  }

  // -- Hover card: a marker's name, Open or Closed, hours and tip count -----------

  var hoverTarget = null;
  var canHover = window.matchMedia("(hover: hover) and (pointer: fine) and (min-width: 760px)");

  function placeFromMarkerNode(node) {
    var marker = node && node.closest ? node.closest(".cc-marker[data-place]") : null;
    if (!marker) return null;
    var parts = marker.getAttribute("data-place").split(":");
    var kind = parts[0];
    var id = Number(parts[1]);
    var place = kind === "building" ? buildingsById[id] : kind === "resource" ? resourcesById[id] : parkingById[id];
    return place ? { node: marker, kind: kind, place: place } : null;
  }

  function showHover(found) {
    var kind = found.kind;
    var place = found.place;
    var nodes = [];
    if (kind === "parking") {
      nodes.push(el("div", { className: "cc-hover-head" }, [el("strong", {}, [place.name])]));
      nodes.push(el("p", { className: "cc-meta" }, [[parkingTypeLabel(place), place.permit_type].filter(Boolean).join(" · ")]));
      nodes.push(parkingLevelNode(place));
      nodes.push(issueChip(place));
    } else {
      var pill = accessPill(kind, place);
      nodes.push(el("div", { className: "cc-hover-head" }, [el("strong", {}, [place.name]), pillNode(pill.label, pill.tone)]));
      nodes.push(el("p", { className: "cc-meta" }, [accessLine(kind, place)]));
      nodes.push(crowdNode(place));
      nodes.push(el("p", { className: "cc-meta" }, [place.tip_count ? tipCountText(place.tip_count) : "No active tips"]));
      nodes.push(issueChip(place));
    }
    hoverCard.replaceChildren.apply(hoverCard, nodes.filter(Boolean));
    hoverCard.hidden = false;
    var box = app.getBoundingClientRect();
    var pin = found.node.getBoundingClientRect();
    var width = hoverCard.offsetWidth;
    var height = hoverCard.offsetHeight;
    var left = pin.right - box.left + 10;
    if (left + width > box.width - 12) left = pin.left - box.left - width - 10;
    var top = Math.min(Math.max(pin.top - box.top - 8, 12), box.height - height - 12);
    hoverCard.style.left = Math.max(left, 12) + "px";
    hoverCard.style.top = top + "px";
    found.node.setAttribute("aria-describedby", "cc-hover");
    hoverTarget = found.node;
  }

  function hideHover() {
    hoverCard.hidden = true;
    if (hoverTarget) hoverTarget.removeAttribute("aria-describedby");
    hoverTarget = null;
  }

  var mapBox = map.getContainer();
  mapBox.addEventListener("mouseover", function (event) {
    if (!canHover.matches) return;
    var found = placeFromMarkerNode(event.target);
    if (found && found.node !== hoverTarget) showHover(found);
  });
  mapBox.addEventListener("mouseout", function (event) {
    if (!hoverTarget) return;
    var leaving = placeFromMarkerNode(event.target);
    var entering = placeFromMarkerNode(event.relatedTarget);
    if (leaving && (!entering || entering.node !== leaving.node)) hideHover();
  });
  mapBox.addEventListener("focusin", function (event) {
    var found = placeFromMarkerNode(event.target);
    // :focus-visible is true for keyboard focus and false for a tap or click, which opens the panel.
    if (found && found.node.matches(":focus-visible")) showHover(found);
  });
  mapBox.addEventListener("focusout", hideHover);
  map.on("movestart zoomstart", hideHover);

  document.addEventListener("keydown", function (event) {
    if (event.key !== "Escape") return;
    if (!hoverCard.hidden) hideHover();
    if (selected) closeOpenPanel();
  });

  function includes(text, needle) {
    return (text || "").toLowerCase().indexOf(needle) !== -1;
  }

  function resourceMatchesQuery(r, q) {
    return (
      includes(r.name, q) ||
      includes(r.description, q) ||
      r.categories.some(function (c) {
        return includes(c.name, q);
      })
    );
  }

  function parkingMatchesQuery(p, q) {
    return (
      includes(p.name, q) ||
      includes(p.permit_type, q) ||
      includes(parkingTypeLabel(p), q) ||
      includes(p.rate_details, q)
    );
  }

  function parkingItem(p) {
    return el("li", {}, [
      el(
        "button",
        {
          type: "button",
          className: "cc-item",
          onclick: function () {
            openParkingPanel(p);
          },
        },
        [
          iconNode("parking-facility", colorFor("parking-facility")),
          el("span", {}, [
            el("span", { className: "cc-item-name" }, [p.name]),
            el("span", { className: "cc-item-sub" }, [parkingItemSub(p)]),
          ]),
          issueChip(p),
        ]
      ),
    ]);
  }

  /**
   * Search results grouped under their building. A building whose name matches
   * brings all its (filter-matching) resources with it; resources with no
   * building collect in their own section at the end.
   *
   * Also doubles as the category-filter listing: every call site falls back
   * here instead of renderIdle() whenever a filter chip is active, even
   * with an empty search box — every includes()/resourceMatchesQuery()
   * check against an empty string is true, so this naturally lists every
   * filter-matching pin by name with no query-specific branch needed.
   */
  function renderResults() {
    // While the Events toggle is on there's nothing left to search or list
    // — every building/resource/parking pin is hidden (refreshPins) — so
    // every call site that would otherwise land here goes to the idle
    // "N events this week" hint instead.
    if (eventsOnlyFilter) {
      renderIdle();
      return;
    }
    var q = query.toLowerCase();
    var groups = [];

    data.buildings.forEach(function (b) {
      // An empty query (filter-only listing, no typed search) can't "name
      // match" anything — every includes(text, "") is trivially true, so
      // without this guard every building would qualify regardless of
      // whether it has any filter-matching resource inside it.
      var nameHit = q !== "" && (includes(b.name, q) || includes(b.campus_number, q));
      var hits = b.resources.filter(function (r) {
        return matchesFilter(r) && (nameHit || resourceMatchesQuery(r, q));
      });
      if (nameHit || hits.length) groups.push({ building: b, resources: hits, nameHit: nameHit });
    });

    var standalone = data.resources.filter(function (r) {
      return !r.building && matchesFilter(r) && resourceMatchesQuery(r, q);
    });
    var parkingHits = data.parking.filter(function (p) {
      return (!hasFilter() || parkingAmenityFilterOn()) && parkingMatchesQuery(p, q);
    });

    if (!groups.length && !standalone.length && !parkingHits.length) {
      var emptyMessage = query ? "No places match “" + query + "”." : "Nothing matches the selected filter.";
      setResults([el("p", { className: "cc-hint" }, [emptyMessage])]);
      return;
    }

    // Building-name matches first, so typing a building's name puts it on top.
    groups.sort(function (a, b) {
      return Number(b.nameHit) - Number(a.nameHit);
    });

    var expandAll = groups.length <= 3;
    var nodes = groups.map(function (g) {
      var b = g.building;
      var count = g.resources.length + (g.resources.length === 1 ? " match" : " matches");
      var details = el("details", { className: "cc-result" }, [
        el("summary", {}, [
          iconNode("chevron", null, "cc-chevron"),
          iconNode("building"),
          el("span", { className: "cc-result-text" }, [
            el("span", { className: "cc-item-name" }, [b.name]),
            el("span", { className: "cc-item-sub" }, ["Building " + b.campus_number + " · " + count]),
          ]),
          issueChip(b),
          el(
            "button",
            {
              type: "button",
              className: "cc-link",
              onclick: function (event) {
                event.preventDefault(); // don't toggle the <details>
                openBuildingPanel(b);
              },
            },
            ["Open"]
          ),
        ]),
        el(
          "ul",
          { className: "cc-list" },
          g.resources.map(function (r) {
            return resourceItem(r, [categoryNames(r), floorLabel(r.floor)].filter(Boolean).join(" · "));
          })
        ),
      ]);
      if (expandAll) details.open = true;
      return details;
    });

    if (standalone.length) {
      nodes.push(el("h3", { className: "cc-group-label" }, ["Not inside a building"]));
      nodes.push(
        el(
          "ul",
          { className: "cc-list" },
          standalone.map(function (r) {
            return resourceItem(r, categoryNames(r));
          })
        )
      );
    }

    if (parkingHits.length) {
      nodes.push(el("h3", { className: "cc-group-label" }, ["Parking"]));
      nodes.push(el("ul", { className: "cc-list" }, parkingHits.map(parkingItem)));
    }

    setResults(nodes);
  }

  // ---------------------------------------------------------------------------
  // Near Me: resources ranked from the user's location, or from a building
  // when location is denied or unavailable (resources/ranking.py does the
  // scoring; this only asks for it and draws the list). The ranked results are
  // saved in localStorage under "cc-nearme" so the list is there on the next visit
  // (Phase 19e). Only ids, names, walk times and status wording are saved, never
  // coordinates.
  // ---------------------------------------------------------------------------

  var nearMeUrl = document.getElementById("cc-map").dataset.nearMeUrl;
  var NEAR_ME_ZOOM = 17;
  // A location farther than this from every result is probably off campus.
  var OFF_CAMPUS_MILES = 1.5;
  // The server returns up to 100 ranked places (views.NEAR_ME_LIMIT); the card
  // shows this many once the category chips have filtered them.
  var NEAR_ME_SHOWN = 20;
  var NEAR_ME_KEY = "cc-nearme";
  // Results older than this are marked out of date (never deleted automatically).
  var NEAR_ME_STALE_MS = 12 * 60 * 60 * 1000;

  var nearMeBox = document.getElementById("cc-nearme");
  var nearMeStatus = document.getElementById("cc-nearme-status");

  var buildingsByName = data.buildings.slice().sort(function (a, b) {
    return a.name.localeCompare(b.name);
  });

  // null until Near me has run or saved results were found. Fields: origin ("location", a
  // building id, or null when no starting point is usable yet), results (saved shape:
  // {id, name, walk, miles, status}), savedAt (ms), collapsed, loading, error, sessionOnly.
  var nearMe = null;
  var nearMeRequest = 0; // bumped on every request so stale replies are ignored
  var locationMarker = null;

  /**
   * Saved results from localStorage, or null. Storage can be blocked (private browsing,
   * site data off) and a value may not be ours or may be from an older shape; none of
   * that is an error to show: there is simply nothing saved, and the list works for
   * this visit only (see persistNearMe).
   */
  function readSavedNearMe() {
    var raw = null;
    try {
      raw = window.localStorage.getItem(NEAR_ME_KEY);
    } catch (storageBlocked) {
      return null; // expected where storage is blocked; the list is session-only then
    }
    if (!raw) return null;
    var saved;
    try {
      saved = JSON.parse(raw);
    } catch (notJson) {
      return null; // not a value this page wrote; ignored, and overwritten by the next run
    }
    var valid =
      saved && typeof saved.savedAt === "number" && Array.isArray(saved.results) &&
      saved.results.every(function (r) {
        return r && typeof r.id === "number" && typeof r.name === "string" && typeof r.walk === "number";
      });
    return valid ? saved : null;
  }

  /** Save the current results; returns false when storage is blocked or full. */
  function persistNearMe() {
    if (!nearMe || !nearMe.results) return true;
    try {
      window.localStorage.setItem(
        NEAR_ME_KEY,
        JSON.stringify({
          v: 1,
          savedAt: nearMe.savedAt,
          origin: nearMe.origin === "location" ? { type: "location" } : { type: "building", id: nearMe.origin },
          results: nearMe.results,
          collapsed: Boolean(nearMe.collapsed),
        })
      );
      return true;
    } catch (storageBlocked) {
      return false; // expected where storage is blocked or full: shown as "this visit only"
    }
  }

  function showLocationMarker(lat, lng) {
    if (locationMarker) locationMarker.setLatLng([lat, lng]);
    else {
      locationMarker = L.circleMarker([lat, lng], { radius: 8, className: "cc-you" })
        .bindTooltip("You are here")
        .addTo(map);
    }
  }

  function removeLocationMarker() {
    if (locationMarker) map.removeLayer(locationMarker);
    locationMarker = null;
  }

  /** Close the open panel's selection (the pin goes back to normal). */
  function deselectPlace() {
    if (!selected) return;
    closeOpenPanel();
  }

  function startNearMe() {
    // Near Me ranks buildings/resources/parking — all hidden while the
    // Events toggle is on — so it's a no-op until that's turned off.
    if (eventsOnlyFilter) return;
    var previous = nearMe && nearMe.results ? nearMe : null;
    var keep = { results: previous ? previous.results : null, savedAt: previous ? previous.savedAt : null };
    if (!navigator.geolocation) {
      removeLocationMarker();
      nearMe = Object.assign(keep, { origin: null, error: "This browser can't share its location." });
      renderNearMe();
      return;
    }
    nearMe = Object.assign(keep, { origin: "location", loading: "Finding your location…" });
    renderNearMe();
    var token = ++nearMeRequest;
    navigator.geolocation.getCurrentPosition(
      function (position) {
        if (token !== nearMeRequest) return;
        nearMe.lat = position.coords.latitude;
        nearMe.lng = position.coords.longitude;
        showLocationMarker(nearMe.lat, nearMe.lng);
        fetchNearMe();
      },
      function (error) {
        if (token !== nearMeRequest) return;
        removeLocationMarker();
        nearMe = Object.assign(keep, {
          origin: null,
          loading: null,
          error:
            error.code === error.PERMISSION_DENIED
              ? "Location access is turned off."
              : "Couldn't find your location.",
        });
        renderNearMe();
      },
      { enableHighAccuracy: true, timeout: 10000, maximumAge: 60000 }
    );
  }

  function nearMeFromBuilding(buildingId) {
    removeLocationMarker();
    var previous = nearMe && nearMe.results ? nearMe : null;
    nearMe = {
      origin: buildingId,
      results: previous ? previous.results : null,
      savedAt: previous ? previous.savedAt : null,
    };
    fetchNearMe();
  }

  /** Refresh: run Near me again from wherever the saved list was ranked from. */
  function refreshNearMe() {
    if (nearMe && typeof nearMe.origin === "number") nearMeFromBuilding(nearMe.origin);
    else startNearMe();
  }

  function walkLabel(minutes) {
    return minutes < 1 ? "under 1 min walk" : Math.round(minutes) + " min walk";
  }

  /** The status wording saved with each result: door access only, never open/close times. */
  function statusText(result) {
    var building = result.building_id ? buildingsById[result.building_id] : null;
    if (building && building.service) return building.service.label;
    return ACCESS_LABELS[result.access_level] || "Access not listed";
  }

  function fetchNearMe() {
    var params = new URLSearchParams();
    if (nearMe.origin === "location") {
      params.set("lat", nearMe.lat);
      params.set("lng", nearMe.lng);
    } else {
      params.set("building", nearMe.origin);
    }
    // No category params: the chips filter these results client-side in
    // renderNearMe (Phase 11 task 5), so changing a chip never re-fetches.

    nearMe.loading = "Ranking places…";
    nearMe.error = null;
    renderNearMe();
    var token = ++nearMeRequest;
    fetch(nearMeUrl + "?" + params.toString(), { headers: { Accept: "application/json" } })
      .then(function (response) {
        if (!response.ok) throw new Error("Near Me request failed: " + response.status);
        return response.json();
      })
      .then(function (body) {
        if (token !== nearMeRequest) return;
        nearMe.loading = null;
        nearMe.results = body.results.map(function (r) {
          return { id: r.id, name: r.name, walk: r.walk_minutes, miles: r.distance_miles, status: statusText(r) };
        });
        nearMe.savedAt = Date.now();
        nearMe.collapsed = false;
        nearMe.sessionOnly = !persistNearMe();
        renderNearMe();
        announceNearMe();
        var from = nearMe.origin === "location" ? nearMe : buildingsById[nearMe.origin];
        var offCampus = !nearMe.results.length || nearMe.results[0].miles > OFF_CAMPUS_MILES;
        if (from && !(nearMe.origin === "location" && offCampus)) {
          flyToVisible(from.lat, from.lng, NEAR_ME_ZOOM);
        }
      })
      .catch(function () {
        if (token !== nearMeRequest) return;
        nearMe.loading = null;
        nearMe.error = "Couldn't load the ranking. Try again in a moment.";
        renderNearMe();
      });
  }

  /** One short sentence for screen readers when a run finishes (the list itself is not read out). */
  function announceNearMe() {
    var first = nearMe.results[0];
    nearMeStatus.textContent = first
      ? "Near me updated: " + nearMe.results.length + " places, nearest " + first.name + ", " + walkLabel(first.walk) + "."
      : "Near me updated: nothing to rank yet.";
  }

  function originPicker() {
    var options = [];
    if (nearMe.origin == null) options.push(el("option", { value: "" }, ["Pick a building…"]));
    options.push(el("option", { value: "location" }, ["My location"]));
    buildingsByName.forEach(function (b) {
      options.push(el("option", { value: String(b.id) }, [b.name]));
    });
    var select = el(
      "select",
      {
        className: "cc-select",
        onchange: function () {
          if (select.value === "location") startNearMe();
          else if (select.value) nearMeFromBuilding(Number(select.value));
        },
      },
      options
    );
    select.value = nearMe.origin == null ? "" : String(nearMe.origin);
    return el("label", { className: "cc-origin" }, ["From", select]);
  }

  function nearMeItem(result, index) {
    var r = resourcesById[result.id];
    if (!r) return null;
    var category = displayCategory(r) || r.categories[0];
    var key = category ? category.icon_key : "default";
    return el("li", {}, [
      el("button", { type: "button", className: "cc-rk", onclick: function () { openResourcePanel(r); } }, [
        el("span", { className: "cc-rank-num" }, [String(index + 1)]),
        iconNode(key, colorFor(key)),
        el("span", { className: "cc-result-text" }, [
          el("span", { className: "cc-item-name" }, [result.name]),
          el("span", { className: "cc-item-sub" }, [walkLabel(result.walk) + " · " + result.status]),
        ]),
        crowdTag(r),
      ]),
    ]);
  }

  /** "2:14 PM", or "Oct 20, 2:14 PM" when it was not today. */
  function savedTimeText(ms) {
    var when = new Date(ms);
    var clock = when.toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit" });
    if (when.toDateString() === new Date().toDateString()) return clock;
    return when.toLocaleDateString(undefined, { month: "short", day: "numeric" }) + ", " + clock;
  }

  function toggleNearMeList() {
    nearMe.collapsed = !nearMe.collapsed;
    persistNearMe(); // keeps the saved results; only the collapsed flag changes
    renderNearMe();
    var button = nearMeBox.querySelector(".cc-nearme-toggle");
    if (button) button.focus({ preventScroll: true });
  }

  function renderNearMe() {
    if (!nearMe) {
      nearMeBox.hidden = true;
      nearMeBox.replaceChildren();
      return;
    }
    var stale = nearMe.savedAt != null && Date.now() - nearMe.savedAt > NEAR_ME_STALE_MS;
    var title = nearMe.savedAt != null ? "Near me · saved " + savedTimeText(nearMe.savedAt) : "Near me";
    var collapsed = Boolean(nearMe.collapsed) && !nearMe.loading && !nearMe.error;
    var nodes = [
      el("div", { className: "cc-nearme-head" }, [
        iconNode("locate"),
        el("p", { className: "cc-group-label cc-nearme-title" }, [
          title,
          stale ? el("span", { className: "cc-stale" }, [" · out of date"]) : null,
        ]),
        el("button", { type: "button", className: "cc-textbtn", onclick: refreshNearMe, disabled: nearMe.loading ? "" : null }, ["Refresh"]),
        nearMe.results
          ? el(
              "button",
              {
                type: "button",
                className: "cc-textbtn cc-nearme-toggle",
                "aria-expanded": String(!collapsed),
                "aria-controls": "cc-nearme-body",
                onclick: toggleNearMeList,
              },
              [collapsed ? "Show" : "Hide"]
            )
          : null,
      ]),
    ];

    var body = [];
    if (nearMe.loading) body.push(el("p", { className: "cc-hint" }, [nearMe.loading]));
    if (nearMe.error) {
      var fallback = nearMe.origin == null ? " Pick a building to rank from instead." : "";
      body.push(el("p", { className: "cc-hint cc-hint--error" }, [nearMe.error + fallback]));
    }
    if (nearMe.origin == null || nearMe.results) body.push(originPicker());
    if (hasFilter() && nearMe.results) {
      body.push(el("p", { className: "cc-meta cc-meta--muted" }, ["Only showing the categories selected above."]));
    }
    if (nearMe.sessionOnly) {
      body.push(el("p", { className: "cc-meta cc-meta--muted" }, ["Your browser is blocking storage, so this list is kept for this visit only."]));
    }
    if (nearMe.results) {
      // Category chips narrow the results already returned (Phase 11 task 5).
      var shown = nearMe.results.filter(function (result) {
        var r = resourcesById[result.id];
        return r && matchesFilter(r) && notFullOk(r);
      }).slice(0, NEAR_ME_SHOWN);
      if (!nearMe.results.length) {
        body.push(el("p", { className: "cc-hint" }, ["Nothing to rank yet."]));
      } else if (!shown.length) {
        body.push(el("p", { className: "cc-hint" }, ["None of the nearby places match the selected categories."]));
      } else {
        if (nearMe.origin === "location" && nearMe.results[0].miles > OFF_CAMPUS_MILES) {
          body.push(el("p", { className: "cc-hint" }, ["You seem to be off campus. Pick a building above for closer results."]));
        }
        body.push(el("ol", { className: "cc-rk-list" }, shown.map(nearMeItem)));
      }
    }
    nodes.push(el("div", { id: "cc-nearme-body", className: "cc-nearme-body", hidden: collapsed ? "" : null }, body));
    nearMeBox.replaceChildren.apply(nearMeBox, nodes);
    nearMeBox.hidden = false;
  }

  /** Saved results from an earlier visit show up straight away. */
  function restoreNearMe() {
    var saved = readSavedNearMe();
    if (!saved) return;
    nearMe = {
      origin: saved.origin && saved.origin.type === "building" ? saved.origin.id : "location",
      results: saved.results,
      savedAt: saved.savedAt,
      collapsed: Boolean(saved.collapsed),
    };
    renderNearMe();
  }

  // ---------------------------------------------------------------------------
  // Controls
  // ---------------------------------------------------------------------------

  var chipBox = document.getElementById("cc-chips");
  var clearChip = el("button", { type: "button", className: "cc-chip cc-chip--clear", hidden: "" }, ["Clear"]);

  function onFilterChange() {
    chipBox.querySelectorAll("[data-category]").forEach(function (chip) {
      chip.setAttribute("aria-pressed", String(Boolean(selectedCategoryIds[chip.dataset.category])));
    });
    clearChip.hidden = !hasFilter();
    refreshPins();
    renderEmptyOverlay();
    if (nearMe) renderNearMe();
    refreshOpenPanel();
    showResultsOrIdle();
  }

  function clearFilter() {
    selectedCategoryIds = {};
    onFilterChange();
  }

  /** Flips the "Events" toggle: on, every building/resource/parking pin
   * drops out (refreshPins) and the search goes idle, since there's
   * nothing left for it to show; off, everything returns to normal.
   * Event pins themselves don't move either way — they're never governed
   * by this or any other filter. */
  function toggleEventsOnly() {
    eventsOnlyFilter = !eventsOnlyFilter;
    eventsToggle.setAttribute("aria-pressed", String(eventsOnlyFilter));
    searchInput.disabled = eventsOnlyFilter;
    if (eventsOnlyFilter) {
      query = "";
      searchInput.value = "";
      deselectPlace();
    }
    refreshPins();
    renderEmptyOverlay();
    if (eventsOnlyFilter) renderIdle();
    else showResultsOrIdle();
  }

  data.categories.forEach(function (c) {
    var chip = el(
      "button",
      {
        type: "button",
        className: "cc-chip",
        "aria-pressed": "false",
        "data-category": c.id,
        style: "--chip-color:" + colorFor(c.icon_key),
        onclick: function () {
          if (selectedCategoryIds[c.id]) delete selectedCategoryIds[c.id];
          else selectedCategoryIds[c.id] = true;
          onFilterChange();
        },
      },
      [iconNode(c.icon_key), c.name]
    );
    chipBox.appendChild(chip);
  });
  clearChip.addEventListener("click", clearFilter);
  chipBox.appendChild(clearChip);

  // Single "Events" toggle (item 6, scaled down from the per-type chip row
  // originally built here): isolates the map to just the event pins,
  // exactly like a category chip isolates matching resources, rather than
  // slicing events by type — event pins themselves are never filtered by
  // it, they're already unconditionally on the map (see the event-pin
  // setup above).
  var eventsToggle = el(
    "button",
    { type: "button", className: "cc-chip", "aria-pressed": "false", onclick: toggleEventsOnly },
    [iconNode("calendar", colorFor("calendar")), "Events"]
  );
  document.getElementById("cc-event-chips").appendChild(eventsToggle);

  /** Flips "Not full": hides pins whose newest live availability tip says full. It combines with
   * the category chips and the Events toggle, and is remembered. */
  function toggleNotFull() {
    notFullFilter = !notFullFilter;
    paintNotFullChip();
    saveNotFull();
    refreshPins();
    if (!eventsOnlyFilter) showResultsOrIdle();
  }
  var notFullToggle = el(
    "button",
    {
      type: "button",
      className: "cc-chip",
      "aria-pressed": String(notFullFilter),
      title: "Hide places reported full right now",
      onclick: toggleNotFull,
    },
    []
  );
  /** The chip's face: "Not full", and when it is on a close mark and a name that says it removes it. */
  function paintNotFullChip() {
    var on = notFullFilter;
    var face = [
      el("span", { className: "cc-crowd-dot cc-crowd-dot--empty", "aria-hidden": "true" }),
      "Not full",
    ];
    if (on) face.push(iconNode("close"));
    notFullToggle.replaceChildren.apply(notFullToggle, face);
    notFullToggle.setAttribute("aria-pressed", String(on));
    notFullToggle.setAttribute("aria-label", on ? "Not full, on. Remove this filter" : "Not full");
    notFullToggle.classList.toggle("cc-chip--removable", on);
  }
  paintNotFullChip();
  document.getElementById("cc-event-chips").appendChild(notFullToggle);
  refreshPins();

  var searchInput = document.getElementById("cc-search");
  var searchTimer = null;
  // The form reloads the page with ?q= when JavaScript is off; with it, typing searches live.
  searchInput.form.addEventListener("submit", function (event) {
    event.preventDefault();
  });
  searchInput.addEventListener("input", function () {
    clearTimeout(searchTimer);
    searchTimer = setTimeout(function () {
      query = searchInput.value.trim();
      deselectPlace();
      showResultsOrIdle();
    }, 120);
  });

  // Near me button, zoom and recenter (drawn in map.html, styled from tokens in map.css).
  document.getElementById("cc-near-me").addEventListener("click", startNearMe);
  var zoomIn = document.getElementById("cc-zoom-in");
  var zoomOut = document.getElementById("cc-zoom-out");
  zoomIn.addEventListener("click", function () {
    map.zoomIn();
  });
  zoomOut.addEventListener("click", function () {
    map.zoomOut();
  });
  document.getElementById("cc-recenter").addEventListener("click", function () {
    map.fitBounds(allPoints, { padding: [40, 40], maxZoom: 17 });
  });
  function syncZoomButtons() {
    zoomIn.disabled = map.getZoom() >= map.getMaxZoom();
    zoomOut.disabled = map.getZoom() <= map.getMinZoom();
  }
  map.on("zoomend", syncZoomButtons);
  syncZoomButtons();

  // A link can open a place: /map/#building-12, #resource-5 or #parking-3.
  function openFromHash() {
    var match = /^#(building|resource|parking)-(\d+)$/.exec(window.location.hash);
    if (!match) return;
    var id = Number(match[2]);
    if (match[1] === "building" && buildingsById[id]) openBuildingPanel(buildingsById[id]);
    else if (match[1] === "resource" && resourcesById[id]) openResourcePanel(resourcesById[id]);
    else if (match[1] === "parking" && parkingById[id]) openParkingPanel(parkingById[id]);
  }
  window.addEventListener("hashchange", openFromHash);

  refreshPins();
  renderIdle();
  restoreNearMe();
  openFromHash();
  document.body.classList.add("cc-js");
})();
