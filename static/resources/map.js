/**
 * Campus map (Phase 3, Group B): pins, category filters, search, building panel.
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
 * Building pins, the building panel and resource popups also show the
 * building's door access (Phase 13 task 5) from map_payload's
 * `access_display` key; see the "Building access" section below.
 *
 * Text from the database is always inserted with textContent, never as HTML.
 */
(function () {
  "use strict";

  // UNC Charlotte main campus. Matches _DEFAULT_CAMPUS_CENTER in resources/widgets.py.
  var CAMPUS_CENTER = [35.30580786, -80.73218387];
  var CAMPUS_ZOOM = 16;
  var BUILDING_ZOOM = 19;

  // Pin diameters in pixels.
  var SIZE_BUILDING = 40;
  var SIZE_PARKING = 34;
  var SIZE_IN_BUILDING = 28;
  var SIZE_STANDALONE = 22;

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
    // Door access levels (Phase 13 task 5): unlocked, ID card, locked.
    "access-open": '<rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 7.5-2"/>',
    "access-id_required":
      '<rect x="3" y="5" width="18" height="14" rx="2"/><circle cx="9" cy="11" r="2"/><path d="M6 16c.5-1.5 1.7-2 3-2s2.5.5 3 2M14 10h4M14 13h3"/>',
    "access-restricted": '<rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/>',
    "access-unknown":
      '<circle cx="12" cy="12" r="9"/><path d="M9.5 9.5a2.5 2.5 0 1 1 3.5 2.3c-.6.3-1 .8-1 1.5V14M12 17h.01"/>',
    clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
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
  var query = "";
  var openBuilding = null;
  var openParking = null;

  /** "Report a problem" link to Group D's report form, with the target preselected. */
  function reportLink(type, id) {
    var base = data.report_new_url || "/reports/new/";
    var sep = base.indexOf("?") >= 0 ? "&" : "?";
    return el(
      "a",
      {
        className: "cc-link cc-report-link",
        href: base + sep + "target_type=" + encodeURIComponent(type) + "&target_id=" + encodeURIComponent(id),
      },
      ["Report a problem"]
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

  // ---------------------------------------------------------------------------
  // Building access (Phase 13 task 5). Group A's access_now decides the level
  // and resources/access_display.py words it into map_payload's
  // `access_display` key ("Open to all until 7:30pm, 49er ID until 10pm",
  // the pill label, a changes-soon label). This only draws that copy; it
  // never works out access itself. It is door access, so it is labelled
  // "Access", never "Hours". The level always comes with its words and an
  // icon, so colour is never the only cue.
  // ---------------------------------------------------------------------------

  var ACCESS_LEVELS = { open: true, id_required: true, restricted: true, unknown: true };

  function accessDisplay(b) {
    var a = b && b.access_display;
    if (!a || !ACCESS_LEVELS[a.level]) {
      return { level: "unknown", label: "Access not listed", text: "Access not listed", changes_soon: false };
    }
    return a;
  }

  /** "Atkins — Access: Open to all until 7:30pm. Changes soon: …", for the pin's title. */
  function accessPinTitle(b) {
    var a = accessDisplay(b);
    return b.name + " — Access: " + a.text + (a.changes_soon ? ". " + a.changes_soon_text : "");
  }

  /** Pin tag markup: the level's icon at the pin's bottom-right, plus a clock
   * at its bottom-left when access changes soon. None for unknown access. */
  function accessPinHtml(b) {
    var a = accessDisplay(b);
    if (a.level === "unknown") return "";
    return (
      '<span class="cc-access-pin cc-access-pin--' + a.level + '" aria-hidden="true">' +
      svg("access-" + a.level) + "</span>" +
      (a.changes_soon ? '<span class="cc-access-pin-soon" aria-hidden="true">' + svg("clock") + "</span>" : "")
    );
  }

  /** "Access as of 3:05pm" — the payload is drawn once, when the page loads. */
  function accessAsOfText() {
    var when = data.access_as_of ? new Date(data.access_as_of) : null;
    if (!when || isNaN(when.getTime())) return "";
    return "As of " + when.toLocaleTimeString([], { hour: "numeric", minute: "2-digit" }) + ".";
  }

  /**
   * The access block for the building panel (full) or a resource popup
   * (compact: no note, context or as-of line). `heading` is "Access" or
   * "Building access".
   */
  function accessNodes(b, heading, compact) {
    var a = accessDisplay(b);
    var line = el("p", { className: "cc-access-line" }, [
      el("strong", {}, [heading + ":"]),
      el("span", { className: "cc-access cc-access--" + a.level }, [iconNode("access-" + a.level), a.label]),
      a.changes_soon ? el("span", { className: "cc-access-soon" }, [iconNode("clock"), "Changes soon"]) : null,
    ]);
    var muted = compact ? "" : [a.note, a.context, accessAsOfText()].filter(Boolean).join(" ");
    return el("div", { className: "cc-access-block" }, [
      line,
      a.text !== a.label ? el("p", { className: "cc-meta cc-access-text" }, [a.text]) : null,
      a.changes_soon ? el("p", { className: "cc-meta cc-meta--muted" }, [a.changes_soon_text]) : null,
      muted ? el("p", { className: "cc-meta cc-meta--muted" }, [muted]) : null,
    ]);
  }

  /** Near Me's "Access" input: the level in words, from the near_me row. */
  var ACCESS_SHORT = { open: "Open to all", id_required: "49er ID required", restricted: "Restricted" };

  function nearMeAccessText(result) {
    var label = ACCESS_SHORT[result.access_level];
    if (!label) return null;
    return "Building: " + label + (result.access_changes_soon ? " · changes soon" : "");
  }

  function parkingTypeLabel(facility) {
    if (facility.facility_type === "deck") return "Deck";
    if (facility.facility_type === "lot") return "Lot";
    return facility.facility_type || "Parking";
  }

  // ---------------------------------------------------------------------------
  // Parking availability (Phase 8 task 3). map_payload's `availability` key
  // (resources/parking_display.py) carries the copy and the level; the
  // numbers come from Group A's occupancy simulation, so every figure shown
  // here says "simulated". An untracked facility (no total_spaces) says
  // "Availability not tracked" and never gets a number.
  // ---------------------------------------------------------------------------

  // Filled bars on the pin's fullness gauge per level: the bar count, not
  // just its colour, tells the levels apart.
  var PARKING_GAUGE_BARS = { plenty: 1, filling: 2, nearly_full: 3 };

  function parkingAvailability(p) {
    return p.availability || { tracked: false, text: "Availability not tracked" };
  }

  /** "Filling up · 62% full"; just "Full" when no space is free. */
  function parkingLevelLine(a, sep) {
    return a.free === 0 ? a.level_label : a.level_label + sep + a.percent_full + "% full";
  }

  /** Short level text for the pin's title, e.g. "Filling up, 62% full (simulated)". */
  function parkingLevelText(a) {
    return parkingLevelLine(a, ", ") + " (simulated)";
  }

  /** The parking pin's tooltip and accessible name. */
  function parkingPinTitle(p) {
    var a = parkingAvailability(p);
    return p.name + " — " + (a.tracked ? parkingLevelText(a) : "availability not tracked");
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

  /** Panel block: "N of T spaces free" + Simulated tag, a meter and the level. */
  function parkingAvailabilityNodes(p) {
    var a = parkingAvailability(p);
    if (!a.tracked) {
      return el("p", { className: "cc-meta cc-park-untracked" }, [a.text]);
    }
    var fill = el("span", {});
    fill.style.width = Math.max(0, Math.min(100, a.percent_full)) + "%";
    return el("div", { className: "cc-park-avail cc-park-avail--" + a.level }, [
      el("p", { className: "cc-park-figure" }, [
        el("strong", {}, [a.text]),
        " ",
        el("span", { className: "cc-sim-tag" }, ["Simulated"]),
      ]),
      el("span", { className: "cc-park-meter", "aria-hidden": "true" }, [fill]),
      el("p", { className: "cc-meta" }, [parkingLevelLine(a, " · ")]),
      el("p", { className: "cc-meta cc-meta--muted" }, ["Simulated occupancy, not live parking data."]),
    ]);
  }

  /** Search-result subtitle: type plus the short availability. */
  function parkingItemSub(p) {
    var a = parkingAvailability(p);
    return parkingTypeLabel(p) + " · " + (a.tracked ? a.text + " (simulated)" : a.text);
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
  L.control.zoom({ position: "bottomright" }).addTo(map);
  // OSM's tile policy blocks requests without a Referer, and Django's default
  // Referrer-Policy (same-origin) strips it, so ask for the origin to be sent.
  // map.css mutes the tiles' colours so the pins stand out.
  L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 19,
    referrerPolicy: "strict-origin-when-cross-origin",
    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
  }).addTo(map);

  var pinLayer = L.layerGroup().addTo(map);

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
    r.marker.bindPopup(function () {
      var place = r.building ? r.building.name : "Not inside a building";
      var details = [categoryNames(r), place, floorLabel(r.floor)].filter(Boolean).join(" · ");
      return el("div", {}, [
        el("strong", {}, [r.name]),
        el("span", {}, [details]),
        r.description ? el("p", { className: "cc-meta cc-meta--muted" }, [r.description]) : null,
        r.building ? accessNodes(r.building, "Building access", true) : null,
        tipSummary(r),
        el("span", { className: "cc-popup-actions" }, [
          el("a", { className: "cc-link cc-popup-link", href: detailUrl(mapDataset.resourceUrl, r.id) }, [
            "Details",
          ]),
          starShell("resource", r.id),
        ]),
        directionsLinks(r),
        reportLink("resource", r.id),
      ]);
    });
  });

  data.buildings.forEach(function (b) {
    b.marker = L.marker([b.lat, b.lng], {
      title: accessPinTitle(b),
      alt: accessPinTitle(b),
      zIndexOffset: 1000, // building pins always sit above resource pins
      icon: L.divIcon({
        className: "cc-marker cc-marker--building",
        html:
          '<span class="cc-pin cc-pin--building">' +
          svg("building") +
          '</span><span class="cc-badge" hidden></span>' +
          tipPinHtml(b) +
          accessPinHtml(b),
        iconSize: [SIZE_BUILDING, SIZE_BUILDING],
        iconAnchor: [SIZE_BUILDING / 2, SIZE_BUILDING / 2],
      }),
    });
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
      var showBuilding = !eventsOnlyFilter && (!hasFilter() || matching.length > 0 || b === openBuilding);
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
      var visible = !eventsOnlyFilter && matchesFilter(r) && !r.hiddenUnderBuilding;
      if (visible) {
        var category = displayCategory(r);
        var key = category ? category.icon_key : "default";
        if (r.iconKey !== key) {
          r.marker.setIcon(resourceIcon(r));
          r.iconKey = key;
        }
      }
      setVisible(r.marker, visible);
    });

    data.parking.forEach(function (p) {
      var showParking = !eventsOnlyFilter && (!hasFilter() || parkingAmenityFilterOn() || p === openParking);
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
   * Fly to a point, shifting the target so it lands in the part of the map
   * not covered by the phone bottom sheet.
   */
  function flyToVisible(lat, lng, zoom) {
    var sheet = document.getElementById("cc-sheet");
    var offsetY = 0;
    if (window.matchMedia("(max-width: 720px)").matches && sheet.offsetHeight) {
      offsetY = sheet.offsetHeight / 2;
    }
    var target = map.project([lat, lng], zoom).add([0, offsetY]);
    map.flyTo(map.unproject(target, zoom), zoom, { duration: 0.6 });
  }

  function focusResource(r) {
    flyToVisible(r.displayLat, r.displayLng, BUILDING_ZOOM);
    map.once("moveend", function () {
      if (pinLayer.hasLayer(r.marker)) r.marker.openPopup();
    });
  }

  // ---------------------------------------------------------------------------
  // Sheet: idle hint, search results, building panel
  // ---------------------------------------------------------------------------

  var sheet = document.getElementById("cc-sheet");

  function setSheet(nodes, idle) {
    sheet.replaceChildren.apply(
      sheet,
      nodes.filter(function (node) {
        return node != null;
      })
    );
    sheet.classList.toggle("cc-sheet--idle", Boolean(idle));
    sheet.scrollTop = 0;
  }

  function resourceItem(r, subtitle) {
    var category = displayCategory(r) || r.categories[0];
    var key = category ? category.icon_key : "default";
    return el("li", {}, [
      el("button", { type: "button", className: "cc-item", onclick: function () { focusResource(r); } }, [
        iconNode(key, colorFor(key)),
        el("span", {}, [
          el("span", { className: "cc-item-name" }, [r.name]),
          el("span", { className: "cc-item-sub" }, [subtitle]),
        ]),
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
      : "Tap a building or parking pin to see details, or search for a place. " + shownCountText();
    setSheet([el("p", { className: "cc-hint" }, [hint])], true);
  }

  /**
   * Show a message over the map when the category filter matches nothing,
   * so an empty map never looks like a broken one. On phones the idle sheet
   * is hidden, so the message has to live on the map itself.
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

  /** Un-highlight whichever building or parking pin is open, without redrawing. */
  function clearSelection() {
    if (openBuilding && openBuilding.marker.getElement()) {
      openBuilding.marker.getElement().classList.remove("cc-marker--selected");
    }
    if (openParking && openParking.marker.getElement()) {
      openParking.marker.getElement().classList.remove("cc-marker--selected");
    }
    openBuilding = null;
    openParking = null;
  }

  function openBuildingPanel(b) {
    endNearMe();
    if (openParking) {
      if (openParking.marker.getElement()) {
        openParking.marker.getElement().classList.remove("cc-marker--selected");
      }
      openParking = null;
    }
    if (openBuilding && openBuilding !== b) {
      openBuilding.marker.getElement() &&
        openBuilding.marker.getElement().classList.remove("cc-marker--selected");
    }
    openBuilding = b;
    refreshPins();
    var markerEl = b.marker.getElement();
    if (markerEl) markerEl.classList.add("cc-marker--selected");

    var meta = ["Building " + b.campus_number, b.building_type].filter(Boolean).join(" · ");
    var inside = b.resources.filter(matchesFilter);
    var filteredOut = b.resources.length - inside.length;

    var nodes = [
      el("div", { className: "cc-panel-head" }, [
        iconNode("building"),
        el("h2", {}, [b.name]),
        el("a", { className: "cc-link", href: detailUrl(mapDataset.buildingUrl, b.id) }, ["Details"]),
        starShell("building", b.id),
        el("button", { type: "button", className: "cc-close", "aria-label": "Close panel", onclick: closeBuildingPanel }, ["×"]),
      ]),
      el("p", { className: "cc-meta" }, [meta]),
      accessNodes(b, "Access", false),
      b.hours ? el("p", { className: "cc-meta cc-meta--muted" }, [b.hours]) : null,
      b.description ? el("p", { className: "cc-meta cc-meta--muted" }, [b.description]) : null,
      tipSummary(b),
      directionsLinks(b),
      el("h3", { className: "cc-group-label" }, ["Inside (" + inside.length + ")"]),
    ];

    if (inside.length) {
      nodes.push(
        el(
          "ul",
          { className: "cc-list" },
          inside.map(function (r) {
            return resourceItem(r, [categoryNames(r), floorLabel(r.floor)].filter(Boolean).join(" · "));
          })
        )
      );
    } else {
      nodes.push(el("p", { className: "cc-hint" }, ["No resources listed in this building yet."]));
    }
    if (filteredOut) {
      nodes.push(el("p", { className: "cc-hint" }, [filteredOut + " more hidden by the category filter."]));
    }

    // Events land in Phase 7; the section is here so the panel's shape is final.
    nodes.push(el("h3", { className: "cc-group-label" }, ["This week"]));
    nodes.push(el("p", { className: "cc-hint" }, ["Events will appear here once club events launch."]));
    nodes.push(reportLink("building", b.id));

    setSheet(nodes);
    flyToVisible(b.lat, b.lng, BUILDING_ZOOM);
  }

  /**
   * Parking deck or lot panel (Group D's pins). Since Phase 8 it shows the
   * simulated availability from the payload's `availability` key (see
   * parkingAvailabilityNodes), or "Availability not tracked".
   */
  function openParkingPanel(p) {
    endNearMe();
    if (openBuilding) {
      if (openBuilding.marker.getElement()) {
        openBuilding.marker.getElement().classList.remove("cc-marker--selected");
      }
      openBuilding = null;
    }
    if (openParking && openParking !== p && openParking.marker.getElement()) {
      openParking.marker.getElement().classList.remove("cc-marker--selected");
    }
    openParking = p;
    refreshPins();
    var markerEl = p.marker.getElement();
    if (markerEl) markerEl.classList.add("cc-marker--selected");

    var meta = [parkingTypeLabel(p), p.permit_type].filter(Boolean).join(" · ");
    var nodes = [
      el("div", { className: "cc-panel-head" }, [
        iconNode("parking-facility", colorFor("parking-facility")),
        el("h2", {}, [p.name]),
        starShell("parking", p.id),
        el("button", { type: "button", className: "cc-close", "aria-label": "Close panel", onclick: closeOpenPanel }, ["×"]),
      ]),
      el("p", { className: "cc-meta" }, [meta]),
      parkingAvailabilityNodes(p),
      p.rate_details ? el("p", { className: "cc-meta cc-meta--muted" }, [p.rate_details]) : null,
      directionsLinks(p),
      reportLink("parking", p.id),
    ];
    setSheet(nodes);
    flyToVisible(p.lat, p.lng, BUILDING_ZOOM);
  }

  function closeOpenPanel() {
    clearSelection();
    refreshPins();
    if (query || hasFilter()) renderResults();
    else renderIdle();
  }

  function closeBuildingPanel() {
    closeOpenPanel();
  }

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
      setSheet([el("p", { className: "cc-hint" }, [emptyMessage])]);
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

    setSheet(nodes);
  }

  // ---------------------------------------------------------------------------
  // Near Me: resources ranked from the user's location, or from a building
  // when location is denied or unavailable (resources/ranking.py does the
  // scoring; this only asks for it and draws the list).
  // ---------------------------------------------------------------------------

  var nearMeUrl = document.getElementById("cc-map").dataset.nearMeUrl;
  var NEAR_ME_ZOOM = 17;
  // A location farther than this from every result is probably off campus.
  var OFF_CAMPUS_MILES = 1.5;
  // The server returns up to 100 ranked places (views.NEAR_ME_LIMIT); the sheet
  // shows this many once the category chips have filtered them.
  var NEAR_ME_SHOWN = 20;

  var resourcesById = {};
  data.resources.forEach(function (r) {
    resourcesById[r.id] = r;
  });
  var buildingsByName = data.buildings.slice().sort(function (a, b) {
    return a.name.localeCompare(b.name);
  });

  // null when Near Me is closed. origin is "location", a building id, or null
  // (no usable starting point yet, so the building selector is waiting).
  var nearMe = null;
  var nearMeRequest = 0; // bumped on every request so stale replies are ignored
  var locationMarker = null;

  /** Close the open building or parking pin's selection (not the sheet). */
  function deselectBuilding() {
    if (!openBuilding && !openParking) return;
    clearSelection();
    refreshPins();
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

  /** Leave Near Me without redrawing the sheet (something else is taking it). */
  function endNearMe() {
    if (!nearMe) return;
    nearMe = null;
    nearMeRequest++;
    removeLocationMarker();
  }

  function closeNearMe() {
    endNearMe();
    if (query || hasFilter()) renderResults();
    else renderIdle();
  }

  function startNearMe() {
    // Near Me ranks buildings/resources/parking — all hidden while the
    // Events toggle is on — so it's a no-op until that's turned off.
    if (eventsOnlyFilter) return;
    deselectBuilding();
    if (!navigator.geolocation) {
      removeLocationMarker();
      nearMe = { origin: null, error: "This browser can't share its location." };
      renderNearMe();
      return;
    }
    nearMe = { origin: "location", loading: "Finding your location…" };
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
        nearMe = {
          origin: null,
          error:
            error.code === error.PERMISSION_DENIED
              ? "Location access is turned off."
              : "Couldn't find your location.",
        };
        renderNearMe();
      },
      { enableHighAccuracy: true, timeout: 10000, maximumAge: 60000 }
    );
  }

  function nearMeFromBuilding(buildingId) {
    deselectBuilding();
    removeLocationMarker();
    nearMe = { origin: buildingId };
    fetchNearMe();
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
        nearMe.results = body.results;
        renderNearMe();
        var from = nearMe.origin === "location" ? nearMe : buildingsById[nearMe.origin];
        var offCampus = !body.results.length || body.results[0].distance_miles > OFF_CAMPUS_MILES;
        if (from && !(nearMe.origin === "location" && offCampus)) {
          flyToVisible(from.lat, from.lng, NEAR_ME_ZOOM);
        }
      })
      .catch(function () {
        if (token !== nearMeRequest) return;
        nearMe.loading = null;
        nearMe.results = null;
        nearMe.error = "Couldn't load the ranking. Try again in a moment.";
        renderNearMe();
      });
  }

  function walkLabel(minutes) {
    return minutes < 1 ? "under 1 min walk" : Math.round(minutes) + " min walk";
  }

  function availabilityLabel(signal) {
    return signal ? "Reported " + signal : "No recent reports";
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
    var place = r.building ? r.building.name : "Outdoors";

    var inputs = [
      ["Priority", "Tier " + result.tier + " of 3 · " + categoryNames(r)],
      ["Distance", result.distance_miles.toFixed(2) + " mi · " + walkLabel(result.walk_minutes)],
      ["Availability", availabilityLabel(result.availability)],
    ];
    // Door access of the resource's building (Phase 13): only "restricted"
    // costs the closed penalty, so this is what explains a lower rank.
    var access = nearMeAccessText(result);
    if (access) inputs.push(["Access", access]);
    // The score, and the open/close times behind the closed penalty, are for
    // ranking only and never shown (design reference, "Near me ranking").

    return el("li", {}, [
      el("details", { className: "cc-result cc-rank" }, [
        el("summary", {}, [
          el("span", { className: "cc-rank-num" }, [String(index + 1)]),
          iconNode(key, colorFor(key)),
          el("span", { className: "cc-result-text" }, [
            el("span", { className: "cc-item-name" }, [r.name]),
            el("span", { className: "cc-item-sub" }, [walkLabel(result.walk_minutes) + " · " + place]),
          ]),        ]),
        el(
          "dl",
          { className: "cc-inputs" },
          inputs.reduce(function (nodes, pair) {
            return nodes.concat([el("dt", {}, [pair[0]]), el("dd", {}, [pair[1]])]);
          }, [])
        ),
        el("button", { type: "button", className: "cc-link", onclick: function () { focusResource(r); } }, [
          "Show on map",
        ]),
        directionsLinks(result),
      ]),
    ]);
  }

  function renderNearMe() {
    var nodes = [
      el("div", { className: "cc-panel-head" }, [
        iconNode("navigation"),
        el("h2", {}, ["Near me"]),
        el("button", { type: "button", className: "cc-close", "aria-label": "Close Near me", onclick: closeNearMe }, ["×"]),
      ]),
      originPicker(),
      hasFilter()
        ? el("p", { className: "cc-meta cc-meta--muted" }, ["Only showing the categories selected above."])
        : null,
    ];

    if (nearMe.loading) {
      nodes.push(el("p", { className: "cc-hint" }, [nearMe.loading]));
    } else if (nearMe.error) {
      var fallback = nearMe.origin == null ? " Pick a building to rank from instead." : "";
      nodes.push(el("p", { className: "cc-hint" }, [nearMe.error + fallback]));
    } else if (nearMe.results) {
      // Category chips narrow the results already returned (Phase 11 task 5).
      var shown = nearMe.results.filter(function (result) {
        var r = resourcesById[result.id];
        return r && matchesFilter(r);
      }).slice(0, NEAR_ME_SHOWN);
      if (!nearMe.results.length) {
        nodes.push(el("p", { className: "cc-hint" }, ["Nothing to rank yet."]));
      } else if (!shown.length) {
        nodes.push(el("p", { className: "cc-hint" }, ["None of the nearby places match the selected categories."]));
      } else {
        if (nearMe.origin === "location" && nearMe.results[0].distance_miles > OFF_CAMPUS_MILES) {
          nodes.push(
            el("p", { className: "cc-hint" }, [
              "You seem to be off campus. Pick a building above for closer results.",
            ])
          );
        }
        nodes.push(el("p", { className: "cc-meta cc-meta--muted" }, ["Best first. Tap a place to see why."]));
        nodes.push(el("ol", { className: "cc-list" }, shown.map(nearMeItem)));
      }
    }
    setSheet(nodes);
  }

  var NearMeControl = L.Control.extend({
    options: { position: "bottomright" },
    onAdd: function () {
      var button = el("button", { type: "button", className: "cc-near-me", onclick: startNearMe }, [
        iconNode("navigation"),
        "Near me",
      ]);
      L.DomEvent.disableClickPropagation(button);
      return button;
    },
  });
  new NearMeControl().addTo(map);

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
    else if (openBuilding) openBuildingPanel(openBuilding);
    else if (openParking) openParkingPanel(openParking);
    else if (query || hasFilter()) renderResults();
    else renderIdle();
  }

  function clearFilter() {
    selectedCategoryIds = {};
    onFilterChange();
  }

  /** Flips the "Events" toggle: on, every building/resource/parking pin
   * drops out (refreshPins) and the sheet/search go idle, since there's
   * nothing left for them to show; off, everything returns to normal.
   * Event pins themselves don't move either way — they're never governed
   * by this or any other filter. */
  function toggleEventsOnly() {
    eventsOnlyFilter = !eventsOnlyFilter;
    eventsToggle.setAttribute("aria-pressed", String(eventsOnlyFilter));
    searchInput.disabled = eventsOnlyFilter;
    if (eventsOnlyFilter) {
      query = "";
      searchInput.value = "";
      endNearMe();
      clearSelection();
    }
    refreshPins();
    renderEmptyOverlay();
    if (eventsOnlyFilter) renderIdle();
    else if (nearMe) {
      if (nearMe.origin != null && !(nearMe.origin === "location" && nearMe.lat == null)) fetchNearMe();
      else renderNearMe();
    } else if (openBuilding) openBuildingPanel(openBuilding);
    else if (openParking) openParkingPanel(openParking);
    else if (query || hasFilter()) renderResults();
    else renderIdle();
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

  var searchInput = document.getElementById("cc-search");
  var searchTimer = null;
  searchInput.addEventListener("input", function () {
    clearTimeout(searchTimer);
    searchTimer = setTimeout(function () {
      query = searchInput.value.trim();
      endNearMe();
      deselectBuilding();
      if (query || hasFilter()) renderResults();
      else renderIdle();
    }, 120);
  });

  refreshPins();
  renderIdle();
})();
