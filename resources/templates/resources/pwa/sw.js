{% comment %}
  Campus Compass service worker (Phase 3 task 9, Group B), served at /sw.js
  by resources.pwa.service_worker so its scope is the whole site.

  It exists so the site can be installed to a home screen. It caches
  nothing: page loads go straight to the network, and only when a page load
  fails (no connection) does it answer with a small "You're offline" page
  built here. POSTs, the Near Me API, static files, map tiles and the admin
  are never touched. Activating it deletes any Cache Storage left by an
  older worker.

  Kill switch, if a bad worker ever ships: replace the body of this file
  with an activate handler that calls self.registration.unregister().
{% endcomment %}/* Campus Compass service worker. No caching: network pass-through with an offline page. */
"use strict";

self.addEventListener("install", function () {
  self.skipWaiting();
});

self.addEventListener("activate", function (event) {
  event.waitUntil(
    caches
      .keys()
      .then(function (keys) {
        return Promise.all(
          keys.map(function (key) {
            return caches.delete(key);
          })
        );
      })
      .then(function () {
        return self.clients.claim();
      })
  );
});

/** The "You're offline" page, with a Try again link back to ``url``. */
function offlineResponse(url) {
  // URL-encode the characters that could end the href attribute early.
  var href = url.replace(/"/g, "%22").replace(/</g, "%3C").replace(/>/g, "%3E");
  var html =
    '<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">' +
    '<meta name="viewport" content="width=device-width, initial-scale=1">' +
    "<title>You're offline — Campus Compass</title></head>" +
    '<body style="margin:0;padding:2rem;font-family:-apple-system,BlinkMacSystemFont,\'Segoe UI\',Roboto,sans-serif;background:#f7f7f4;color:#1b1c1a;text-align:center">' +
    '<h1 style="color:#005035">You\'re offline</h1>' +
    "<p>Campus Compass needs a connection. Check your signal and try again.</p>" +
    '<p><a href="' + href + '" style="color:#005035;font-weight:600">Try again</a></p>' +
    "</body></html>";
  return new Response(html, {
    status: 503,
    headers: { "Content-Type": "text/html; charset=utf-8" },
  });
}

self.addEventListener("fetch", function (event) {
  var request = event.request;
  if (request.mode !== "navigate" || request.method !== "GET") return;
  if (new URL(request.url).origin !== self.location.origin) return;
  event.respondWith(
    fetch(request).catch(function () {
      return offlineResponse(request.url);
    })
  );
});
