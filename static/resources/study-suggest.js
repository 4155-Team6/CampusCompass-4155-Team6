/**
 * Suggestions for the Study search box (Phase 20j).
 *
 * The page works without this: the search box is a plain GET form field. With it, typing asks
 * /study/suggest/?q= (after a 200 ms pause) for up to 8 course tags, buildings and session titles,
 * shown in a listbox under the box. ARIA combobox pattern: Down/Up move through the options,
 * Enter picks the active one (and otherwise submits the form as usual), Escape closes, Tab leaves.
 * Picking fills the box and submits the search. Suggestion text goes in with textContent only.
 */
(function () {
  "use strict";

  var DELAY_MS = 200;
  var KIND_LABELS = { course: "Course", building: "Building", title: "Session" };

  var input = document.getElementById("study-q");
  if (!input || !input.dataset.suggestUrl || !window.fetch) return;

  var list = document.createElement("ul");
  list.className = "cc-suggest";
  list.id = "study-q-suggestions";
  list.setAttribute("role", "listbox");
  list.setAttribute("aria-label", "Search suggestions");
  list.hidden = true;
  input.parentNode.appendChild(list);

  input.setAttribute("role", "combobox");
  input.setAttribute("aria-autocomplete", "list");
  input.setAttribute("aria-controls", list.id);
  input.setAttribute("aria-expanded", "false");

  var timer = null;
  var latest = 0; // so a slow, older answer never replaces a newer one
  var active = -1;

  function close() {
    list.hidden = true;
    list.textContent = "";
    active = -1;
    input.setAttribute("aria-expanded", "false");
    input.removeAttribute("aria-activedescendant");
  }

  function setActive(index) {
    var options = list.children;
    if (active >= 0 && options[active]) options[active].setAttribute("aria-selected", "false");
    active = index;
    if (active >= 0 && options[active]) {
      options[active].setAttribute("aria-selected", "true");
      input.setAttribute("aria-activedescendant", options[active].id);
    } else {
      input.removeAttribute("aria-activedescendant");
    }
  }

  function choose(text) {
    input.value = text;
    close();
    input.form.submit();
  }

  function show(items) {
    list.textContent = "";
    active = -1;
    if (!items.length) {
      close();
      return;
    }
    items.forEach(function (item, index) {
      var option = document.createElement("li");
      option.id = "study-q-option-" + index;
      option.setAttribute("role", "option");
      option.setAttribute("aria-selected", "false");
      var label = document.createElement("span");
      label.textContent = item.text;
      var kind = document.createElement("small");
      kind.textContent = KIND_LABELS[item.kind] || "";
      option.appendChild(label);
      option.appendChild(kind);
      // mousedown, not click: the input's blur must not close the list before the pick lands.
      option.addEventListener("mousedown", function (event) {
        event.preventDefault();
        choose(item.text);
      });
      list.appendChild(option);
    });
    list.hidden = false;
    input.setAttribute("aria-expanded", "true");
  }

  function ask() {
    var text = input.value.trim();
    if (!text) {
      latest += 1;
      close();
      return;
    }
    var mine = ++latest;
    fetch(input.dataset.suggestUrl + "?q=" + encodeURIComponent(text), {
      headers: { Accept: "application/json" },
      credentials: "same-origin",
    })
      .then(function (response) {
        if (!response.ok) throw new Error("HTTP " + response.status);
        return response.json();
      })
      .then(function (data) {
        if (mine === latest) show(data.suggestions || []);
      })
      .catch(function (error) {
        // Suggestions are an extra: say so in the console and leave the plain search working.
        console.warn("Study suggestions unavailable:", error);
        if (mine === latest) close();
      });
  }

  input.addEventListener("input", function () {
    window.clearTimeout(timer);
    timer = window.setTimeout(ask, DELAY_MS);
  });

  input.addEventListener("keydown", function (event) {
    var count = list.children.length;
    if (event.key === "Escape" && !list.hidden) {
      event.preventDefault();
      close();
    } else if ((event.key === "ArrowDown" || event.key === "ArrowUp") && !list.hidden && count) {
      event.preventDefault();
      var step = event.key === "ArrowDown" ? 1 : -1;
      setActive((active + step + count + (active < 0 && step < 0 ? 1 : 0)) % count);
    } else if (event.key === "Enter" && active >= 0) {
      event.preventDefault();
      choose(list.children[active].firstChild.textContent);
    }
  });

  input.addEventListener("blur", function () {
    window.clearTimeout(timer);
    latest += 1;
    close();
  });
})();
