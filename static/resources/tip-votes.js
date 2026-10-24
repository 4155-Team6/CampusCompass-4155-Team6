/**
 * Compact tip votes on the resource and building pages (Phase 20e).
 *
 * Each arrow is a real submit button in a real form (resources/_tip_votes.html), so voting works
 * without this file. With it, a vote is sent with the same fetch the Resources map panel uses
 * (Accept: application/json) and the control updates in place: counts, your own filled arrow, the
 * resolved count beside the down arrow, and the row goes away when the tip is now resolved. A
 * refused vote (already resolved, expired) shows its message under the arrows. If the request
 * cannot be made or the reply is not JSON (for example the session ended), the form is submitted
 * the plain way instead, so a vote is never silently lost.
 */
(function () {
  "use strict";

  function setText(button, label) {
    button.setAttribute("aria-label", label);
    button.setAttribute("title", label);
  }

  function paint(control, tip) {
    var up = control.querySelector(".cc-vote-btn--up");
    var down = control.querySelector(".cc-vote-btn--down");
    control.querySelector("[data-confirm-count]").textContent = String(tip.confirm_count);
    setText(up, "Still true (" + tip.confirm_count + " confirmed)");
    setText(down, "No longer true (" + tip.resolved_count + " marked resolved)");
    var count = down.querySelector("[data-resolved-count]");
    if (tip.resolved_count > 0) {
      if (!count) {
        count = document.createElement("span");
        count.setAttribute("data-resolved-count", "");
        count.setAttribute("aria-hidden", "true");
        down.appendChild(count);
      }
      count.textContent = String(tip.resolved_count);
    } else if (count) {
      count.remove();
    }
    [[up, "confirm"], [down, "resolved"]].forEach(function (pair) {
      var mine = tip.my_vote === pair[1];
      pair[0].classList.toggle("cc-vote-btn--mine", mine);
      pair[0].setAttribute("aria-pressed", mine ? "true" : "false");
      pair[0].value = mine ? "clear" : pair[1]; // your own arrow now removes your vote
    });
  }

  function enhance(control) {
    var form = control.querySelector("form");
    var message = control.querySelector(".cc-vote-error");
    if (!form || !window.fetch || !window.FormData) return;
    var buttons = form.querySelectorAll(".cc-vote-btn");

    // Buttons stay disabled from the click until the reply, and for a short lockout after it, so
    // a double click can never send a second vote or undo the first (its second click would land
    // on the now-highlighted arrow, which clears the vote).
    var LOCKOUT_MS = 600;
    var unlock = null;
    function busy(on) {
      buttons.forEach(function (b) { b.disabled = on; });
    }
    function lockThenFree() {
      clearTimeout(unlock);
      unlock = setTimeout(function () { busy(false); }, LOCKOUT_MS);
    }
    function show(text) {
      message.textContent = text;
      message.hidden = !text;
    }
    function plain(submitter) {
      form.dataset.plain = "1";
      if (form.requestSubmit) form.requestSubmit(submitter);
      else form.submit();
    }

    form.addEventListener("submit", function (event) {
      if (form.dataset.plain) return; // fall back to an ordinary post
      var submitter = event.submitter;
      if (!submitter || !submitter.value) return;
      event.preventDefault();
      if (submitter.disabled || form.dataset.sending) return; // one vote per click
      form.dataset.sending = "1";
      busy(true);
      show("");
      // The button's own value: a highlighted arrow carries "clear" (remove my vote).
      var body = new URLSearchParams(new FormData(form));
      body.set("kind", submitter.value);
      fetch(form.action, {
        method: "POST",
        headers: {
          "X-CSRFToken": form.querySelector("[name=csrfmiddlewaretoken]").value,
          Accept: "application/json",
          "Content-Type": "application/x-www-form-urlencoded",
        },
        body: body,
      })
        .then(function (response) {
          if ((response.headers.get("Content-Type") || "").indexOf("application/json") === -1) {
            throw new Error("not json");
          }
          return response.json();
        })
        .then(function (result) {
          if (typeof result.confirm_count === "number") {
            paint(control, Object.assign({}, result, { my_vote: result.ok ? result.my_vote : null }));
          }
          if (!result.ok) {
            show(result.error || "That vote could not be saved.");
            return;
          }
          if (result.status === "resolved") {
            var row = control.closest("li");
            if (row) row.remove();
          }
        })
        .catch(function () {
          busy(false);
          plain(submitter);
        })
        .finally(function () {
          delete form.dataset.sending;
          lockThenFree();
        });
    });
  }

  document.querySelectorAll("[data-tip-votes]").forEach(enhance);
})();
