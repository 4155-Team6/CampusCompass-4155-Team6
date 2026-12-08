/*
 * My reports, live: the same pattern as the bell (notify-live.js). Every 30 seconds while the tab
 * is visible, and at once when it becomes visible again, ask for the reports changed since the last
 * answer and swap their cards in. After an error the wait doubles (up to 5 minutes), the "Live"
 * mark goes away and the page keeps what it last had. The page works the same without this.
 */
(function () {
  "use strict";

  var page = document.querySelector(".cc-myreports[data-updates-url]");
  if (!page || !window.fetch) return;

  var INTERVAL_MS = 30000;
  var MAX_BACKOFF_MS = 300000;
  var url = page.getAttribute("data-updates-url");
  var since = page.getAttribute("data-since");
  var live = document.getElementById("reports-live");
  var banner = document.getElementById("reports-banner");

  var failures = 0;
  var inflight = false;
  var timer = null;
  var stopped = false;

  function schedule() {
    clearTimeout(timer);
    if (stopped || document.visibilityState === "hidden") return; // paused while hidden
    timer = setTimeout(poll, Math.min(INTERVAL_MS * Math.pow(2, failures), MAX_BACKOFF_MS));
  }

  // The card is the site's own template, escaped by the server.
  function swap(report) {
    var old = document.getElementById("report-" + report.id);
    if (!old || old.getAttribute("data-changed") === report.changed) return null;
    var holder = document.createElement("template");
    holder.innerHTML = report.html.trim();
    var card = holder.content.firstElementChild;
    old.replaceWith(card);
    return card;
  }

  function apply(data) {
    since = data.since;
    var updated = data.reports.map(swap).filter(Boolean);
    if (!updated.length) return;
    var first = updated[0];
    var text = "Updated just now: " + first.getAttribute("data-title") + " is now " +
      first.getAttribute("data-status") + ".";
    if (updated.length > 1) text += " " + (updated.length - 1) + " more changed.";
    var note = document.createElement("p");
    note.className = "cc-updated";
    note.textContent = text;
    banner.replaceChildren(note);
    // A status change also sends a notification: have the bell look now, not at its next turn.
    document.dispatchEvent(new CustomEvent("cc:updates-changed"));
  }

  function poll() {
    if (inflight || stopped) return;
    inflight = true;
    fetch(url + "?since=" + encodeURIComponent(since), {
      headers: { Accept: "application/json" },
      credentials: "same-origin",
      cache: "no-store",
    })
      .then(function (response) {
        if (response.status === 401) {
          stopped = true; // signed out in another tab
          live.hidden = true;
          return null;
        }
        if (!response.ok) throw new Error("report updates " + response.status);
        return response.json();
      })
      .then(function (data) {
        if (!data) return;
        failures = 0;
        live.hidden = false;
        apply(data);
      })
      .catch(function (error) {
        // Handled: the page keeps its last known state and tries again, less often.
        console.warn("Could not check for report updates.", error);
        failures += 1;
        live.hidden = true;
      })
      .finally(function () {
        inflight = false;
        schedule();
      });
  }

  document.addEventListener("visibilitychange", function () {
    if (document.visibilityState === "visible") poll();
    else clearTimeout(timer);
  });
  poll();
})();
