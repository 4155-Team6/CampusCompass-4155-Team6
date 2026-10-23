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

/* Bump this whenever the offline page changes. The file's bytes change with it, so browsers install the
   new worker (it is served with Cache-Control: no-cache, and skipWaiting + clients.claim below put it in
   charge at once) and installed copies of the app show the new page. The worker caches nothing, so there
   is no cache name to bump; activate still deletes any Cache Storage an older worker left. */
var VERSION = "2026-10-20l-offline";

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

/** The "You're offline" page, with a Try again link back to ``url`` (Phase 20l, docs/redesign/Error-Pages.dc.html).
 *  Inline styles only: this runs with no network, so it cannot load a stylesheet. It follows the system
 *  light or dark setting. It says only what is true: nothing is cached, so it does not promise saved places
 *  or maps. */
function offlineResponse(url) {
  // URL-encode the characters that could end the href attribute early.
  var href = url.replace(/"/g, "%22").replace(/</g, "%3C").replace(/>/g, "%3E");
  var css =
    ":root{--bg:#f7f7f4;--surface:#fff;--line:#deded7;--ink:#1b1c1a;--ink-2:#55564f;--accent:#005035;--accent-ink:#fff;--accent-bg:#e2ede8;--acc-line:#b7d2c5;color-scheme:light}" +
    "@media (prefers-color-scheme:dark){:root{--bg:#131513;--surface:#1c1f1d;--line:#333833;--ink:#e9eae5;--ink-2:#a9aba3;--accent:#5fbf8d;--accent-ink:#0e1610;--accent-bg:#1e3329;--acc-line:#2e5640;color-scheme:dark}}" +
    "*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.5 -apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif}" +
    ".bar{padding:.5rem 1.5rem;background:var(--surface);border-bottom:1px solid var(--line)}" +
    ".brand{display:inline-flex;align-items:center;min-height:44px;color:var(--accent);font-weight:700;text-decoration:none}" +
    "main{display:flex;justify-content:center;padding:2rem 1rem 3rem}" +
    ".card{width:100%;max-width:30rem;padding:2rem 1.5rem;border:1px solid var(--line);border-radius:14px;background:var(--surface);text-align:center}" +
    ".icon{display:inline-flex;align-items:center;justify-content:center;width:64px;height:64px;border:1px solid var(--acc-line);border-radius:18px;background:var(--accent-bg);color:var(--accent)}" +
    ".code{margin:.75rem 0 0;color:var(--ink-2);font-size:.8rem;font-weight:700;letter-spacing:.06em}" +
    "h1{margin:.25rem 0 .5rem;font-size:1.5rem;line-height:1.25}p{margin:.25rem 0;color:var(--ink-2)}" +
    ".actions{display:flex;flex-wrap:wrap;justify-content:center;gap:.5rem;margin-top:1.25rem}" +
    ".btn{display:inline-flex;align-items:center;justify-content:center;min-height:44px;padding:0 1.1rem;border:1px solid var(--accent);border-radius:999px;background:var(--accent);color:var(--accent-ink);font-weight:600;text-decoration:none}" +
    ".btn.quiet{background:transparent;color:var(--accent)}a:focus-visible{outline:2px solid var(--accent);outline-offset:2px}";
  var html =
    '<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">' +
    '<meta name="viewport" content="width=device-width, initial-scale=1">' +
    '<meta name="color-scheme" content="light dark">' +
    '<meta name="sw-version" content="' + VERSION + '">' +
    "<title>You're offline — Campus Compass</title><style>" + css + "</style></head><body>" +
    '<header class="bar"><a class="brand" href="/">Campus Compass</a></header>' +
    '<main><section class="card">' +
    '<span class="icon"><svg width="30" height="30" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><path d="M3 9a14 14 0 0 1 18 0M6 12.5a9.5 9.5 0 0 1 12 0M9 16a5 5 0 0 1 6 0M12 19.5h.01M4 4l16 16"/></svg></span>' +
    '<p class="code">Offline</p><h1>You\'re offline</h1>' +
    "<p>Campus Compass needs a connection. Check your signal and try again.</p>" +
    '<div class="actions"><a class="btn" href="' + href + '">Try again</a>' +
    '<a class="btn quiet" href="/map/">Go to Resources</a></div>' +
    "</section></main></body></html>";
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
