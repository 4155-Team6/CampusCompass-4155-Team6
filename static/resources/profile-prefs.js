/**
 * Profile preferences and the intro counter (Phase 19f D, Group B).
 *
 * - Keeps the "N / 160" counter next to the intro textarea in step with
 *   what is typed.
 * - Every [data-pref] switch (role="switch") is a per-browser on/off
 *   preference stored in localStorage under its data-pref name, "on" by
 *   default. Switches ship hidden and are only shown here, so without
 *   JavaScript nobody sees a control that does nothing.
 * - On any page with [data-tips-aside] (the Notifications page), that aside
 *   is hidden when "cc-tips-on-saved" is "off".
 * Storage errors (private browsing etc.) are ignored, as in theme.js.
 */
(function () {
  "use strict";

  var TIPS_KEY = "cc-tips-on-saved";

  function read(key) {
    try {
      return localStorage.getItem(key) === "off" ? "off" : "on";
    } catch (e) {
      return "on";
    }
  }

  function write(key, value) {
    try {
      localStorage.setItem(key, value);
    } catch (e) {
      // The switch still flips for this page view.
    }
  }

  document.addEventListener("DOMContentLoaded", function () {
    var counter = document.querySelector("[data-bio-count]");
    var bio = document.querySelector('textarea[name="bio"]');
    if (counter && bio) {
      var update = function () {
        counter.textContent = bio.value.length + " / 160";
      };
      bio.addEventListener("input", update);
      update();
    }

    document.querySelectorAll("[data-pref]").forEach(function (button) {
      var key = button.getAttribute("data-pref");
      button.setAttribute("aria-checked", String(read(key) === "on"));
      button.hidden = false;
      button.addEventListener("click", function () {
        var next = button.getAttribute("aria-checked") === "true" ? "off" : "on";
        write(key, next);
        button.setAttribute("aria-checked", String(next === "on"));
      });
    });

    document.querySelectorAll("[data-tips-aside]").forEach(function (aside) {
      if (read(TIPS_KEY) === "off") aside.hidden = true;
    });
  });
})();
