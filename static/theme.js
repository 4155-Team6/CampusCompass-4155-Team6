/**
 * Dark theme (Phase 11 task 6, Group B).
 *
 * Loaded in <head> without defer, so a saved choice is applied as
 * data-theme on <html> before the page paints (no light flash). With no
 * saved choice, the theme follows the device's prefers-color-scheme;
 * site.css and map.css read both. The choice is remembered per browser in
 * localStorage, and every [data-theme-toggle] button flips it.
 */
(function () {
  "use strict";

  var KEY = "cc-theme";
  var root = document.documentElement;

  function saved() {
    try {
      return localStorage.getItem(KEY);
    } catch (e) {
      return null;
    }
  }

  var choice = saved();
  if (choice === "dark" || choice === "light") root.setAttribute("data-theme", choice);

  function current() {
    var set = root.getAttribute("data-theme");
    if (set) return set;
    return window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
  }

  document.addEventListener("DOMContentLoaded", function () {
    document.querySelectorAll("[data-theme-toggle]").forEach(function (button) {
      function sync() {
        button.setAttribute("aria-pressed", String(current() === "dark"));
      }
      sync();
      button.hidden = false;
      button.addEventListener("click", function () {
        var next = current() === "dark" ? "light" : "dark";
        root.setAttribute("data-theme", next);
        try {
          localStorage.setItem(KEY, next);
        } catch (e) {
          // Private browsing etc.: the theme still switches for this page.
        }
        sync();
      });
    });
  });
})();
