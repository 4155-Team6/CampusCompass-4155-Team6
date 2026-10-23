/**
 * Toasts for Django messages and live notifications (Phase 20h).
 *
 * base.html renders every message as a plain inline list (ul.messages[data-toasts]), so without
 * JavaScript they all still show, in order. This script turns each one into a toast and removes the
 * list. A toast fades out after about 4 seconds (8 for an error, which uses role="alert"; the rest
 * use role="status"), has a close button, and pauses while the pointer or keyboard focus is on it.
 * With prefers-reduced-motion it appears and goes without animating. It never takes focus.
 *
 * window.ccToast(text, {kind, href, linkText, ms}) shows one more (notify-live.js uses it).
 * Message text goes in with textContent, never as HTML.
 */
(function () {
  "use strict";

  var STATUS_MS = 4000;
  var ERROR_MS = 8000;
  var FADE_MS = 250;
  var MAX_SHOWN = 4;

  var reduceMotion = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)");
  var box = null;

  function container() {
    if (!box) {
      box = document.createElement("div");
      box.className = "cc-toasts";
      box.id = "cc-toasts";
      document.body.appendChild(box);
    }
    return box;
  }

  function remove(toast) {
    if (!toast.parentNode) return;
    if (reduceMotion && reduceMotion.matches) {
      toast.remove();
      return;
    }
    toast.classList.add("cc-toast--leaving");
    setTimeout(function () { toast.remove(); }, FADE_MS);
  }

  /** Show one toast. ``kind`` is "error" for an alert; anything else is a status. */
  function show(text, options) {
    options = options || {};
    var isError = options.kind === "error";
    var toast = document.createElement("div");
    toast.className = "cc-toast cc-toast--" + (isError ? "error" : options.kind || "info");
    toast.setAttribute("role", isError ? "alert" : "status");

    var body = document.createElement("span");
    body.className = "cc-toast-text";
    body.textContent = text;
    toast.appendChild(body);

    if (options.href) {
      var link = document.createElement("a");
      link.className = "cc-toast-link";
      link.href = options.href;
      link.textContent = options.linkText || "View";
      toast.appendChild(link);
    }

    var close = document.createElement("button");
    close.type = "button";
    close.className = "cc-toast-close";
    close.setAttribute("aria-label", "Dismiss notification");
    close.textContent = "\u00d7";
    toast.appendChild(close);

    var total = options.ms || (isError ? ERROR_MS : STATUS_MS);
    var left = total;
    var started = 0;
    var timer = null;
    function start() {
      started = Date.now();
      clearTimeout(timer);
      timer = setTimeout(dismiss, left);
    }
    function pause() {
      if (!timer) return;
      clearTimeout(timer);
      timer = null;
      left = Math.max(1000, left - (Date.now() - started)); // never less than a second more
    }
    function dismiss() {
      clearTimeout(timer);
      timer = null;
      remove(toast);
    }
    toast.addEventListener("mouseenter", pause);
    toast.addEventListener("mouseleave", start);
    toast.addEventListener("focusin", pause);
    toast.addEventListener("focusout", function (event) {
      if (!toast.contains(event.relatedTarget)) start();
    });
    close.addEventListener("click", dismiss);
    toast.addEventListener("keydown", function (event) {
      if (event.key === "Escape") dismiss();
    });

    var host = container();
    host.appendChild(toast);
    while (host.children.length > MAX_SHOWN) host.firstChild.remove();
    start();
    return toast;
  }

  window.ccToast = show;

  // Move the page's own messages into toasts and take the inline list away.
  var inline = document.querySelector("ul.messages[data-toasts]");
  if (inline) {
    Array.prototype.forEach.call(inline.children, function (item) {
      var tags = (item.className || "").split(/\s+/);
      show(item.textContent.trim(), { kind: tags.indexOf("error") !== -1 ? "error" : tags[0] || "info" });
    });
    inline.remove();
  }
})();
