/**
 * Notification bell list (Phase 5 task 9, Group B): load older rows on scroll.
 *
 * The page (resources/notifications.html) ends with a "Load older" link to
 * ?before=<id>. Without JavaScript that link simply opens the next page.
 * Here, when the link scrolls into view (or is clicked), the same URL is
 * fetched with &partial=1, which returns only the next <li> rows and a new
 * footer; the rows are appended to the list and the footer replaced, so the
 * list keeps growing until the server says "That's everything."
 *
 * The fragment comes from this site and is already escaped by Django's
 * templates, so it is parsed with a <template> element.
 */
(function () {
  "use strict";

  var list = document.getElementById("cc-notify-list");
  if (!list || !window.fetch) return;

  var loading = false;
  var observer = null;

  function currentLink() {
    return document.querySelector("[data-cc-load-older]");
  }

  function loadOlder(link) {
    if (loading) return;
    loading = true;
    var url = new URL(link.getAttribute("href"), window.location.href);
    url.searchParams.set("partial", "1");
    link.textContent = "Loading…";
    fetch(url.toString(), { credentials: "same-origin" })
      .then(function (response) {
        if (!response.ok) throw new Error("HTTP " + response.status);
        return response.text();
      })
      .then(function (html) {
        var template = document.createElement("template");
        template.innerHTML = html;
        Array.prototype.forEach.call(template.content.querySelectorAll("li"), function (row) {
          list.appendChild(row);
        });
        var newFoot = template.content.querySelector(".cc-notify-foot");
        var oldFoot = document.getElementById("cc-notify-foot");
        if (newFoot && oldFoot) oldFoot.parentNode.replaceChild(newFoot, oldFoot);
        loading = false;
        watch();
      })
      .catch(function () {
        // Leave the plain link in place; following it still works.
        loading = false;
        link.textContent = "Load older";
      });
  }

  function watch() {
    var link = currentLink();
    if (!link) {
      if (observer) observer.disconnect();
      return;
    }
    link.addEventListener("click", function (event) {
      event.preventDefault();
      loadOlder(link);
    });
    if (!("IntersectionObserver" in window)) return;
    if (observer) observer.disconnect();
    observer = new IntersectionObserver(function (entries) {
      entries.forEach(function (entry) {
        if (entry.isIntersecting) loadOlder(link);
      });
    });
    observer.observe(link);
  }

  watch();
})();
