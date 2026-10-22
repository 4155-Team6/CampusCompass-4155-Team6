/**
 * Club page tabs and sidebar (Phase 18 task 8, Group B).
 *
 * The page renders every panel and works without this file: the tabs are
 * #hash links and the panels stack. This shows one panel at a time (the one
 * named by the URL hash, Overview by default), marks its tab with
 * aria-current, and keeps the "Club info" sidebar open on wide screens, where
 * it is a fixed column, and closed on phones, where it is a row to expand.
 */
(function () {
  "use strict";

  var WIDE = "(min-width: 760px)";

  document.addEventListener("DOMContentLoaded", function () {
    var nav = document.querySelector("[data-club-tabs]");
    if (nav) setUpTabs(nav);

    var info = document.querySelector("[data-club-info]");
    if (info) {
      var wide = window.matchMedia(WIDE);
      var sync = function () {
        info.open = wide.matches;
      };
      sync();
      wide.addEventListener("change", sync);
    }
  });

  function setUpTabs(nav) {
    var tabs = Array.prototype.slice.call(nav.querySelectorAll('a[href^="#"]'));
    var panels = tabs
      .map(function (tab) {
        return document.getElementById(tab.getAttribute("href").slice(1));
      })
      .filter(Boolean);
    if (!panels.length) return;

    function show(id) {
      var target = panels.filter(function (panel) {
        return panel.id === id;
      })[0] || panels[0];
      panels.forEach(function (panel) {
        panel.hidden = panel !== target;
      });
      tabs.forEach(function (tab) {
        if (tab.getAttribute("href") === "#" + target.id) {
          tab.setAttribute("aria-current", "page");
        } else {
          tab.removeAttribute("aria-current");
        }
      });
      return target;
    }

    // Tabs, plus the "All events" / "View all" links inside the page.
    var links = tabs.concat(
      Array.prototype.slice.call(document.querySelectorAll("[data-club-tab-link]"))
    );
    links.forEach(function (link) {
      link.addEventListener("click", function (event) {
        var id = link.getAttribute("href").slice(1);
        event.preventDefault();
        show(id);
        // Update the address without the browser jumping down to the panel.
        history.replaceState(null, "", "#" + id);
        if (link.hasAttribute("data-club-tab-link")) {
          nav.scrollIntoView({ block: "start" });
        }
      });
    });

    window.addEventListener("hashchange", function () {
      show(location.hash.slice(1));
    });
    var opened = show(location.hash.slice(1));
    // Arriving on #manage (the old members URL) or another tab: the browser
    // scrolled to the panel before the others were hidden, so line up the tabs.
    if (location.hash && opened.id === location.hash.slice(1)) {
      nav.scrollIntoView({ block: "start" });
    }
  }
})();
