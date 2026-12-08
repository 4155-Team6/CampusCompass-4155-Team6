/**
 * Live bell (Phase 20h): polls /api/notifications/summary/ so a new notification shows up without
 * a page load. No SSE or websockets (the site runs one synchronous gunicorn worker): a plain
 * fetch every 30 seconds, only while the tab is visible, and again straight away when the tab or
 * window gets focus. After an error the wait doubles (up to 5 minutes) and goes back to 30 seconds
 * on the next success. The request sends If-None-Match, so a poll where nothing changed is a 304
 * with no body.
 *
 * When the unread count rises it updates the bell's badge and shows a toast for each new item
 * ("New: ..."), linking to its page or to the Updates page. The first reply only records what is
 * already there. Text goes in with textContent, never as HTML.
 */
(function () {
  "use strict";

  var bell = document.querySelector(".cc-bell[data-summary-url]");
  if (!bell || !window.fetch) return;

  var INTERVAL_MS = 30000;
  var MAX_BACKOFF_MS = 300000;
  var MAX_TOASTS = 3;
  var url = bell.getAttribute("data-summary-url");
  var updatesUrl = bell.getAttribute("href");

  var etag = null;
  var knownIds = null; // null until the first reply
  var lastUnread = null;
  var failures = 0;
  var inflight = false;
  var timer = null;
  var stopped = false;

  function schedule() {
    clearTimeout(timer);
    timer = null;
    if (stopped || document.visibilityState === "hidden") return; // paused while hidden
    var wait = INTERVAL_MS * Math.pow(2, failures);
    timer = setTimeout(poll, Math.min(wait, MAX_BACKOFF_MS));
  }

  function paintBadge(count) {
    var badge = bell.querySelector(".cc-bell-badge");
    if (count > 0) {
      if (!badge) {
        badge = document.createElement("span");
        badge.className = "cc-bell-badge";
        bell.appendChild(badge);
      }
      badge.textContent = String(count);
      bell.setAttribute("aria-label", "Notifications, " + count + " unread");
    } else {
      if (badge) badge.remove();
      bell.setAttribute("aria-label", "Notifications");
    }
  }

  function announce(items) {
    var shown = 0;
    items.slice(0, MAX_TOASTS).forEach(function (item) {
      if (window.ccToast) {
        window.ccToast("New: " + item.text, {
          kind: "info",
          href: item.link || updatesUrl,
          linkText: item.link ? "Open" : "See updates",
        });
      }
      shown += 1;
    });
    if (items.length > shown && window.ccToast) {
      window.ccToast((items.length - shown) + " more new notifications", {
        kind: "info",
        href: updatesUrl,
        linkText: "See updates",
      });
    }
  }

  function apply(summary) {
    var ids = summary.items.map(function (item) { return item.id; });
    if (knownIds !== null && summary.unread > lastUnread) {
      announce(summary.items.filter(function (item) { return knownIds.indexOf(item.id) === -1; }).reverse());
    }
    knownIds = ids.concat(knownIds || []).slice(0, 50);
    lastUnread = summary.unread;
    paintBadge(summary.unread);
  }

  function poll() {
    if (inflight || stopped) return;
    inflight = true;
    var headers = { Accept: "application/json" };
    if (etag) headers["If-None-Match"] = etag;
    fetch(url, { headers: headers, credentials: "same-origin", cache: "no-store" })
      .then(function (response) {
        if (response.status === 304) return null; // nothing changed
        if (response.status === 401) {
          stopped = true; // signed out in another tab: nothing more to ask
          return null;
        }
        if (!response.ok) throw new Error("summary " + response.status);
        etag = response.headers.get("ETag");
        return response.json();
      })
      .then(function (summary) {
        failures = 0;
        if (summary) apply(summary);
      })
      .catch(function () {
        failures += 1; // back off: 30 s, 60 s, 2 min, ... up to 5 min
      })
      .finally(function () {
        inflight = false;
        schedule();
      });
  }

  // The count already on the page is the baseline; learn the current items once, quietly.
  var initial = parseInt((bell.querySelector(".cc-bell-badge") || {}).textContent, 10);
  lastUnread = isNaN(initial) ? 0 : initial;
  poll();

  document.addEventListener("visibilitychange", function () {
    if (document.visibilityState === "visible") {
      poll(); // refresh straight away on return
    } else {
      clearTimeout(timer);
    }
  });
  // A page that has just seen something change (My reports) asks the bell to look now.
  document.addEventListener("cc:updates-changed", poll);
  window.addEventListener("focus", function () {
    if (document.visibilityState === "visible") poll();
  });
})();
