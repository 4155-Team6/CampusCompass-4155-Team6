/**
 * Registers the Campus Compass service worker (Phase 3 task 9, Group B).
 *
 * base.html loads this with data-sw-url pointing at /sw.js. Registration
 * waits for the page to finish loading so it never slows the first paint,
 * and a failure only logs a warning: the site works the same without it.
 */
(function () {
  "use strict";

  var script = document.currentScript;
  var swUrl = script && script.dataset.swUrl;
  if (!swUrl || !("serviceWorker" in navigator)) return;

  window.addEventListener("load", function () {
    navigator.serviceWorker.register(swUrl, { scope: "/" }).catch(function (error) {
      console.warn("Campus Compass: service worker registration failed.", error);
    });
  });
})();
