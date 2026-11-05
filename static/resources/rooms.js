/*
 * Study rooms tab (Phase 16): progressive enhancement of the server-drawn slot picker.
 *
 * The page works without this file: each room is a form of checkboxes (radios when moving a
 * booking) with its own Book button. This script adds
 *   - chip buttons with aria-pressed in place of the checkbox labels (the checkboxes stay in the
 *     form, hidden, and carry what is submitted);
 *   - one selection across the panel: click a chip to pick it, click it again to drop it, a chip
 *     next to the pick extends it up to two, a third is refused with a visible reason, a chip that is
 *     not next to it replaces it;
 *   - a summary bar ("Selected: Room, 2:00 to 3:00 PM") with Book and Clear;
 *   - a Move / Cancel menu on the student's own slots.
 *
 * The selection lives in `state` (room id plus the slots' start times, which are ISO strings) and
 * is drawn again from it after every change. It is also kept in sessionStorage per building, so
 * switching days and coming back finds the slot still picked. If a refused booking re-draws the
 * page, the server's ticked boxes win.
 *
 * A failure here must never blank the panel: the upgrade of each chip is guarded, and if anything
 * throws, the server's markup is left as it was.
 */
(function () {
  "use strict";
  var SLOT_MS = 30 * 60 * 1000;
  var MAX_SLOTS = 2;
  var LIMIT_MESSAGE = "You can pick up to 2 slots in a row (an hour). Click a picked slot to remove it.";

  function init() {
    var panel = document.querySelector("[data-rooms-panel]");
    if (!panel) return;
    var forms = Array.prototype.slice.call(panel.querySelectorAll("[data-room-form]"));
    var bar = panel.querySelector("[data-pick-bar]");
    var storageKey = "cc-room-pick:" + (panel.getAttribute("data-building") || "");
    var chips = []; // {button, input, form, roomId, start, index}
    var state = { room: null, starts: [] };

    function load() {
      try {
        return JSON.parse(window.sessionStorage.getItem(storageKey) || "null");
      } catch (e) {
        return null; // storage can be blocked; the pick just is not remembered
      }
    }
    function save() {
      try {
        if (state.room === null) window.sessionStorage.removeItem(storageKey);
        else window.sessionStorage.setItem(storageKey, JSON.stringify(state));
      } catch (e) {
        /* storage blocked: nothing to remember it in */
      }
    }

    function upgradeChips() {
      forms.forEach(function (form) {
        var roomId = form.getAttribute("data-room-id");
        var labels = Array.prototype.slice.call(form.querySelectorAll("label.cc-slot--free"));
        labels.forEach(function (label) {
          try {
            var input = label.querySelector("input");
            var text = label.querySelector(".cc-slot-text");
            var li = label.closest("li");
            var button = document.createElement("button");
            button.type = "button";
            button.className = "cc-slot cc-slot--free";
            button.setAttribute("aria-pressed", "false");
            button.appendChild(text.cloneNode(true));
            label.parentNode.insertBefore(button, label);
            label.hidden = true; // hidden, not removed: the input still submits with the form
            var all = Array.prototype.slice.call(li.parentNode.children);
            var chip = {
              button: button,
              input: input,
              form: form,
              roomId: roomId,
              start: input.value,
              index: all.indexOf(li),
              mode: form.getAttribute("data-mode"),
            };
            chips.push(chip);
            button.addEventListener("click", function () {
              onChip(chip);
            });
          } catch (e) {
            if (window.console) console.error("rooms.js: left a chip as it was", e);
          }
        });
      });
    }

    function adjacent(a, b) {
      return Math.abs(Date.parse(a) - Date.parse(b)) === SLOT_MS;
    }
    function chipFor(roomId, start) {
      for (var i = 0; i < chips.length; i++) {
        if (chips[i].roomId === roomId && chips[i].start === start) return chips[i];
      }
      return null;
    }
    function touchesRun(start) {
      return state.starts.some(function (s) {
        return adjacent(s, start);
      });
    }

    var hint = "";
    function onChip(chip) {
      hint = "";
      var picked = state.room === chip.roomId && state.starts.indexOf(chip.start) !== -1;
      if (picked) {
        state.starts = state.starts.filter(function (s) {
          return s !== chip.start;
        });
        if (!state.starts.length) state.room = null;
      } else if (chip.mode === "move" || state.room !== chip.roomId || !state.starts.length) {
        state = { room: chip.roomId, starts: [chip.start] };
      } else if (touchesRun(chip.start)) {
        if (state.starts.length < MAX_SLOTS) state.starts = state.starts.concat(chip.start).sort();
      } else {
        state = { room: chip.roomId, starts: [chip.start] }; // not next to it: one booking at a time
      }
      render();
      // Only a click saves. Drawing a day that has none of the picked chips must not forget the
      // pick, or switching days and coming back would lose it.
      save();
    }

    function label(chip, key) {
      return chip ? chip.input.getAttribute(key) : "";
    }

    function render() {
      chips.forEach(function (chip) {
        var on = state.room === chip.roomId && state.starts.indexOf(chip.start) !== -1;
        chip.input.checked = on;
        chip.button.setAttribute("aria-pressed", on ? "true" : "false");
        chip.button.classList.toggle("is-picked", on);
        var blocked =
          !on &&
          chip.mode !== "move" &&
          state.room === chip.roomId &&
          state.starts.length >= MAX_SLOTS &&
          touchesRun(chip.start);
        chip.button.setAttribute("aria-disabled", blocked ? "true" : "false");
        chip.button.classList.toggle("is-limited", blocked);
        var note = chip.button.querySelector("[data-limit-note]");
        if (blocked && !note) {
          note = document.createElement("span");
          note.className = "cc-slot-note";
          note.setAttribute("data-limit-note", "");
          note.textContent = "Max 2";
          chip.button.querySelector(".cc-slot-text").appendChild(note);
        } else if (!blocked && note) {
          note.remove();
        }
      });
      if (bar) {
        if (state.room === null) {
          bar.hidden = true;
        } else {
          var first = chipFor(state.room, state.starts[0]);
          var last = chipFor(state.room, state.starts[state.starts.length - 1]);
          var form = first && first.form;
          if (form && last) {
            var moving = form.getAttribute("data-mode") === "move";
            bar.querySelector("[data-pick-text]").textContent =
              form.getAttribute("data-room-name") + ", " + label(first, "data-start") + " to " +
              label(last, "data-end");
            var book = bar.querySelector("[data-pick-book]");
            book.setAttribute("form", form.id);
            book.textContent = moving ? "Move here" : "Book";
            bar.hidden = false;
          }
        }
        // The reason a third slot cannot be added is shown as soon as two are picked, not only after
        // a click on a chip that is already marked unavailable.
        var full = state.starts.length >= MAX_SLOTS && state.room !== null;
        bar.querySelector("[data-pick-hint]").textContent = hint || (full ? LIMIT_MESSAGE : "");
      }
    }

    function adoptInitial() {
      // What the server drew as ticked (a refused booking comes back with its picks) wins; else
      // what was picked before this page loaded.
      var ticked = chips.filter(function (c) {
        return c.input.checked;
      });
      if (ticked.length) {
        state = {
          room: ticked[0].roomId,
          starts: ticked
            .filter(function (c) {
              return c.roomId === ticked[0].roomId;
            })
            .map(function (c) {
              return c.start;
            })
            .sort(),
        };
        return;
      }
      var saved = load();
      if (saved && saved.room && saved.starts && saved.starts.length) {
        var present = saved.starts.filter(function (s) {
          return chipFor(saved.room, s);
        });
        if (present.length) state = { room: saved.room, starts: present };
      }
    }

    if (bar) {
      bar.querySelector("[data-pick-clear]").addEventListener("click", function () {
        hint = "";
        state = { room: null, starts: [] };
        render();
        save();
      });
    }

    // Your own slots: a small menu with Move and Cancel.
    var openMenu = null;
    function closeMenu() {
      if (openMenu) {
        openMenu.menu.remove();
        openMenu.button.setAttribute("aria-expanded", "false");
        openMenu = null;
      }
    }
    function upgradeYours() {
      Array.prototype.slice.call(panel.querySelectorAll("[data-yours]")).forEach(function (span) {
        try {
          var id = span.getAttribute("data-booking-id");
          var button = document.createElement("button");
          button.type = "button";
          button.className = span.className;
          button.setAttribute("aria-haspopup", "menu");
          button.setAttribute("aria-expanded", "false");
          button.appendChild(span.firstElementChild.cloneNode(true));
          var li = span.closest("li");
          li.style.position = "relative";
          span.hidden = true;
          span.parentNode.insertBefore(button, span);
          button.addEventListener("click", function (event) {
            event.stopPropagation();
            var wasOpen = openMenu && openMenu.button === button;
            closeMenu();
            if (wasOpen) return;
            var menu = document.createElement("div");
            menu.className = "cc-slot-menu";
            menu.setAttribute("role", "menu");
            var move = document.createElement("a");
            move.setAttribute("role", "menuitem");
            move.href = span.getAttribute("data-move-url");
            move.textContent = "Move";
            var cancel = document.createElement("button");
            cancel.type = "button";
            cancel.setAttribute("role", "menuitem");
            cancel.textContent = "Cancel booking";
            cancel.addEventListener("click", function () {
              closeMenu();
              var pop = document.getElementById("cancel-pop-" + id);
              if (pop) {
                pop.hidden = false;
                var yes = pop.querySelector("button[type=submit]");
                if (yes) yes.focus();
              }
            });
            menu.appendChild(move);
            menu.appendChild(cancel);
            li.appendChild(menu);
            button.setAttribute("aria-expanded", "true");
            openMenu = { menu: menu, button: button };
            move.focus();
          });
        } catch (e) {
          if (window.console) console.error("rooms.js: left a slot as it was", e);
        }
      });
    }
    document.addEventListener("click", closeMenu);
    document.addEventListener("keydown", function (event) {
      if (event.key === "Escape") {
        if (openMenu) {
          var b = openMenu.button;
          closeMenu();
          b.focus();
        }
        Array.prototype.slice.call(panel.querySelectorAll(".cc-pop")).forEach(function (pop) {
          pop.hidden = true;
        });
      }
    });
    Array.prototype.slice.call(panel.querySelectorAll("[data-pop-close]")).forEach(function (b) {
      b.addEventListener("click", function () {
        b.closest(".cc-pop").hidden = true;
      });
    });

    upgradeChips();
    upgradeYours();
    adoptInitial();
    render();
  }

  try {
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
    else init();
  } catch (e) {
    if (window.console) console.error("rooms.js: the server-drawn picker is left as it was", e);
  }
})();
