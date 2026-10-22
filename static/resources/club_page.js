/**
 * Club page tabs, Club info row and Manage accordion (Phase 18 tasks 8-9, Group B).
 *
 * The page works without this file: every tab panel is in the HTML, stacked,
 * and the tab links are plain #anchors (plan J-1). This only shows one panel
 * at a time. The active tab is picked, in order, from the URL hash when it is
 * a panel id; "manage" when the hash is a Manage section (#manage-info...),
 * which is then scrolled into view; the layout's data-initial-tab (set when
 * an invalid club info form comes back); otherwise "overview".
 *
 * On phones (under 760px) the "Club info" row starts closed, and the Manage
 * sections open one at a time.
 */
(function () {
  "use strict";

  document.addEventListener("DOMContentLoaded", function () {
    var layout = document.querySelector(".cc-club-layout");
    var tabs = document.querySelector(".cc-club-tabs");
    if (!layout || !tabs) return;

    var phone = window.matchMedia("(max-width: 759px)");
    var reduced = window.matchMedia("(prefers-reduced-motion: reduce)");
    var panels = Array.prototype.slice.call(layout.querySelectorAll(".cc-club-panel"));
    var ids = panels.map(function (panel) { return panel.id; });

    function scrollTo(element) {
      element.scrollIntoView({ behavior: reduced.matches ? "auto" : "smooth", block: "start" });
    }

    function show(id) {
      panels.forEach(function (panel) { panel.hidden = panel.id !== id; });
      tabs.querySelectorAll("a").forEach(function (link) {
        if (link.getAttribute("href") === "#" + id) {
          link.setAttribute("aria-current", "page");
        } else {
          link.removeAttribute("aria-current");
        }
      });
      layout.setAttribute("data-tab", id);
    }

    // Shows the tab the hash names; returns false when the hash names nothing here.
    function fromHash() {
      var hash = window.location.hash.slice(1);
      if (ids.indexOf(hash) !== -1) {
        show(hash);
        return true;
      }
      var section = hash.indexOf("manage-") === 0 && document.getElementById(hash);
      if (section && ids.indexOf("manage") !== -1) {
        show("manage");
        if (section.tagName === "DETAILS") section.open = true;
        scrollTo(section);
        return true;
      }
      return false;
    }

    // Tab links, and in-page links to a panel (View all, All events): switch
    // tabs without the jump. Links from inside the panels bring the tab bar
    // back into view, since they are usually far below it.
    document.querySelectorAll('.cc-club a[href^="#"]').forEach(function (link) {
      var id = link.getAttribute("href").slice(1);
      if (ids.indexOf(id) === -1) return;
      link.addEventListener("click", function (event) {
        event.preventDefault();
        history.replaceState(null, "", "#" + id);
        show(id);
        if (!tabs.contains(link)) scrollTo(tabs);
      });
    });

    // Club info row: open beside the panels on wide screens, closed on phones.
    var info = document.querySelector(".cc-club-info");
    function fitInfo() {
      if (info) info.open = !phone.matches;
    }
    fitInfo();
    phone.addEventListener("change", fitInfo);

    // Manage: the section nav marks the section last picked.
    var nav = document.querySelector(".cc-manage-nav");
    if (nav) {
      nav.addEventListener("click", function (event) {
        var link = event.target.closest("a");
        if (!link) return;
        nav.querySelectorAll("a").forEach(function (other) { other.removeAttribute("aria-current"); });
        link.setAttribute("aria-current", "true");
      });
    }

    // Manage on phones: one section open at a time. Wide screens keep them all open.
    var sections = Array.prototype.slice.call(document.querySelectorAll(".cc-manage-section"));
    function fitSections() {
      sections.forEach(function (section, index) {
        section.open = phone.matches ? index === 0 : true;
      });
    }
    fitSections();
    phone.addEventListener("change", fitSections);
    sections.forEach(function (section) {
      section.addEventListener("toggle", function () {
        if (!section.open || !phone.matches) return;
        sections.forEach(function (other) {
          if (other !== section) other.open = false;
        });
      });
    });

    // On wide screens a section's summary is a heading, not a toggle.
    sections.forEach(function (section) {
      section.querySelector("summary").addEventListener("click", function (event) {
        if (!phone.matches) event.preventDefault();
      });
    });

    // Last, so a #manage-<section> hash opens its section after the phone
    // accordion has closed the others.
    if (!fromHash()) {
      var initial = layout.getAttribute("data-initial-tab");
      show(ids.indexOf(initial) !== -1 ? initial : "overview");
    } else if (ids.indexOf(window.location.hash.slice(1)) !== -1) {
      // A tab's own hash (the Profile's #manage link): open at the top with the
      // header and tabs in view, not where the browser jumped to the panel.
      // The browser's own jump can land after load, so undo it once more just after.
      var toTop = function () { window.scrollTo(0, 0); };
      toTop();
      window.addEventListener("load", function () { setTimeout(toTop, 0); });
    }
    window.addEventListener("hashchange", fromHash);
  });
})();
