/**
 * Theme selector (Phase 19a, Group B).
 *
 * The inline script in templates/base.html applies the saved choice before the
 * page paints. This file only drives the Light / Dark / Match device buttons on
 * the Profile page. The choice lives in localStorage "cc-theme" as "light",
 * "dark" or "system"; "system" (or nothing saved) means no data-theme attribute
 * on <html>, so the device's prefers-color-scheme decides (site.css, map.css).
 */
(function () {
  "use strict";

  var KEY = "cc-theme";
  var root = document.documentElement;

  function saved() {
    try {
      return localStorage.getItem(KEY);
    } catch (e) {
      return null; // storage blocked: behave as "nothing saved"
    }
  }

  function save(choice) {
    try {
      localStorage.setItem(KEY, choice);
      return true;
    } catch (e) {
      return false; // storage blocked or full: the caller tells the user
    }
  }

  function current() {
    var choice = saved();
    return choice === "light" || choice === "dark" ? choice : "system";
  }

  function apply(choice) {
    if (choice === "light" || choice === "dark") root.setAttribute("data-theme", choice);
    else root.removeAttribute("data-theme");
  }

  document.addEventListener("DOMContentLoaded", function () {
    document.querySelectorAll("[data-theme-selector]").forEach(function (group) {
      var buttons = group.querySelectorAll("[data-theme-choice]");
      var note = group.parentNode.querySelector("[data-theme-note]");

      function show(choice) {
        buttons.forEach(function (button) {
          button.setAttribute(
            "aria-pressed",
            String(button.getAttribute("data-theme-choice") === choice)
          );
        });
      }

      show(current());
      group.hidden = false;

      buttons.forEach(function (button) {
        button.addEventListener("click", function () {
          var choice = button.getAttribute("data-theme-choice");
          apply(choice);
          show(choice);
          var remembered = save(choice);
          if (note) note.hidden = remembered;
        });
      });
    });
  });
})();
