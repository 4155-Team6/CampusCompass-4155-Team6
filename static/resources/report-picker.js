/**
 * "Report a problem" place picker and issue chips (Phase 19f B, Group B).
 *
 * Progressive enhancement over Group D's ReportForm, whose fields and POST
 * target never change: the place is still the "target" <select> and the
 * issue is still part of the "description" <textarea>.
 *
 * - Builds a search index from select.options (skipping the empty one),
 *   grouped by value prefix: "building:" under Buildings, "resource:" and
 *   "parking:" under Places. Option labels lose their "Building — " style
 *   prefix for display; the kind shows as a small pill instead.
 * - Only an option the server marked selected starts the page in the
 *   "You picked" state.
 * - Typing filters by case-insensitive substring, at most 8 per group, with
 *   the match wrapped in <mark>. Picking a result sets select.value.
 * - Recent places: localStorage "cc-report-recent", a JSON array of option
 *   values, newest first, at most 5, written when the form is submitted.
 * - Issue chips set the textarea to "{Issue}: " + the existing text,
 *   replacing an earlier chip's prefix, so the text stays visible and
 *   editable before sending.
 * Storage errors (private browsing etc.) are ignored, as in theme.js.
 */
(function () {
  "use strict";

  var RECENT_KEY = "cc-report-recent";
  var RECENT_MAX = 5;
  var PER_GROUP = 8;
  var ISSUES = ["Closed or broken", "Wrong information", "Safety or access"];
  var KIND_LABELS = { building: "Building", resource: "Resource", parking: "Parking" };
  var GROUP_HEADINGS = { building: "Buildings", place: "Places" };

  function readRecent() {
    try {
      var list = JSON.parse(localStorage.getItem(RECENT_KEY) || "[]");
      return Array.isArray(list) ? list : [];
    } catch (e) {
      return [];
    }
  }

  function writeRecent(value) {
    if (!value) return;
    var list = readRecent().filter(function (item) {
      return item !== value;
    });
    list.unshift(value);
    try {
      localStorage.setItem(RECENT_KEY, JSON.stringify(list.slice(0, RECENT_MAX)));
    } catch (e) {
      // Storage unavailable: the report still sends, it just is not remembered.
    }
  }

  function displayName(label) {
    // "Building — Woodward Hall" -> "Woodward Hall"
    var parts = label.split(" — ");
    return parts.length > 1 ? parts.slice(1).join(" — ") : label;
  }

  function highlighted(name, query) {
    var fragment = document.createDocumentFragment();
    var index = query ? name.toLowerCase().indexOf(query.toLowerCase()) : -1;
    if (index < 0) {
      fragment.appendChild(document.createTextNode(name));
      return fragment;
    }
    var mark = document.createElement("mark");
    mark.textContent = name.slice(index, index + query.length);
    fragment.appendChild(document.createTextNode(name.slice(0, index)));
    fragment.appendChild(mark);
    fragment.appendChild(document.createTextNode(name.slice(index + query.length)));
    return fragment;
  }

  document.addEventListener("DOMContentLoaded", function () {
    var picker = document.querySelector("[data-report-picker]");
    var form = document.querySelector("[data-report-form]");
    if (!picker || !form) return;
    var select = form.querySelector('select[name="target"]');
    var textarea = form.querySelector('textarea[name="description"]');
    if (!select) return;

    var search = picker.querySelector("#cc-report-search");
    var searchLabel = picker.querySelector('label[for="cc-report-search"]');
    var recentBox = picker.querySelector("[data-recent]");
    var recentList = picker.querySelector("[data-recent-list]");
    var results = picker.querySelector("[data-results]");
    var noMatch = picker.querySelector("[data-no-match]");
    var picked = picker.querySelector("[data-picked]");
    var pickedName = picker.querySelector("[data-picked-name]");
    var changeButton = picker.querySelector("[data-change]");
    var step2 = form.querySelector("[data-report-step2]");
    var step2Heading = step2 ? step2.querySelector("h2") : null;
    var selectWrap = form.querySelector("[data-report-select]");
    var issues = form.querySelector("[data-issues]");

    // The index, from the select's own options.
    var places = [];
    var byValue = {};
    Array.prototype.forEach.call(select.options, function (option) {
      if (!option.value) return;
      var kind = option.value.split(":")[0];
      var place = {
        value: option.value,
        kind: kind,
        group: kind === "building" ? "building" : "place",
        name: displayName(option.text),
      };
      places.push(place);
      byValue[place.value] = place;
    });

    function resultButton(place, query) {
      var button = document.createElement("button");
      button.type = "button";
      button.className = "cc-rd-result";
      var name = document.createElement("span");
      name.className = "cc-rd-grow";
      name.appendChild(highlighted(place.name, query));
      var pill = document.createElement("span");
      pill.className = "cc-rd-pill cc-rd-pill--mute";
      pill.textContent = KIND_LABELS[place.kind] || place.kind;
      button.appendChild(name);
      button.appendChild(pill);
      button.addEventListener("click", function () {
        pick(place, true);
      });
      return button;
    }

    function renderRecent() {
      var recent = readRecent().filter(function (value) {
        return byValue[value];
      });
      recentList.textContent = "";
      recent.forEach(function (value) {
        var chip = document.createElement("button");
        chip.type = "button";
        chip.className = "cc-chip";
        chip.textContent = byValue[value].name;
        chip.addEventListener("click", function () {
          pick(byValue[value], true);
        });
        recentList.appendChild(chip);
      });
      recentBox.hidden = recent.length === 0 || search.value.trim() !== "";
    }

    function render() {
      var query = search.value.trim();
      var lower = query.toLowerCase();
      var total = 0;
      Array.prototype.forEach.call(results.querySelectorAll("[data-group]"), function (section) {
        var group = section.getAttribute("data-group");
        var list = section.querySelector("[data-group-list]");
        list.textContent = "";
        var matches = places.filter(function (place) {
          return place.group === group && (!lower || place.name.toLowerCase().indexOf(lower) >= 0);
        });
        matches.slice(0, PER_GROUP).forEach(function (place) {
          list.appendChild(resultButton(place, query));
        });
        section.querySelector("h3").textContent = GROUP_HEADINGS[group];
        section.hidden = matches.length === 0;
        total += matches.length;
      });
      results.hidden = total === 0;
      noMatch.textContent = total === 0 && query ? "No places match “" + query + "”." : "";
      renderRecent();
    }

    function setDimmed(dimmed) {
      if (step2) step2.classList.toggle("cc-rd-dim", dimmed);
    }

    var hasPick = false;

    function pick(place, moveFocus) {
      hasPick = true;
      select.value = place.value;
      pickedName.textContent = place.name;
      picked.hidden = false;
      results.hidden = true;
      recentBox.hidden = true;
      noMatch.textContent = "";
      search.hidden = true;
      searchLabel.hidden = true;
      setDimmed(false);
      if (moveFocus && step2Heading) step2Heading.focus();
    }

    function unpick() {
      hasPick = false;
      picked.hidden = true;
      search.hidden = false;
      searchLabel.hidden = false;
      setDimmed(true);
      render();
      search.focus();
    }

    // Switch the page over to the picker.
    if (selectWrap) selectWrap.classList.add("cc-visually-hidden");
    picker.hidden = false;
    if (issues) issues.hidden = false;
    search.addEventListener("input", render);
    changeButton.addEventListener("click", unpick);
    form.addEventListener("submit", function (event) {
      // The hidden select always holds some value; never send a place the
      // student did not choose.
      if (!hasPick) {
        event.preventDefault();
        noMatch.textContent = "Pick a place first.";
        search.focus();
        return;
      }
      writeRecent(select.value);
    });

    // Only a server-side preselection (the Report link on a place's page)
    // counts: D's select has no empty option, so the browser otherwise
    // "selects" the first place on its own.
    var preselected = Array.prototype.filter.call(select.options, function (option) {
      return option.defaultSelected && byValue[option.value];
    })[0];
    if (preselected) {
      render();
      pick(byValue[preselected.value], false);
    } else {
      setDimmed(true);
      render();
    }

    // Issue chips: one prefix at a time, visible in the description.
    if (issues && textarea) {
      var chips = issues.querySelectorAll("[data-issue]");
      Array.prototype.forEach.call(chips, function (chip) {
        chip.addEventListener("click", function () {
          var issue = chip.getAttribute("data-issue");
          var text = textarea.value;
          ISSUES.forEach(function (known) {
            if (text.indexOf(known + ": ") === 0) text = text.slice(known.length + 2);
          });
          textarea.value = issue + ": " + text;
          Array.prototype.forEach.call(chips, function (other) {
            other.setAttribute("aria-pressed", String(other === chip));
          });
          textarea.focus();
        });
      });
    }
  });
})();
