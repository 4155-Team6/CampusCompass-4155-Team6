/* The report form's live character count and "already reported?" suggestions. Both are extras:
   the server checks the title's length and for duplicates when the form is sent. */
(function () {
  "use strict";
  var title = document.getElementById("id_title");
  var count = document.getElementById("report-title-count");
  if (!title || !count) return;

  function update() {
    count.textContent = title.value.length + " of " + title.maxLength + " characters";
  }
  title.addEventListener("input", update);
  update();

  var form = document.getElementById("report-form");
  var box = document.getElementById("report-suggestions");
  if (!form || !box) return; // the duplicate card is already showing

  var timer = null;
  var latest = 0;

  function node(tag, className, text) {
    var element = document.createElement(tag);
    element.className = className;
    if (text) element.textContent = text;
    return element;
  }

  function row(result) {
    var item = node("li", "cc-issue");
    var text = node("div", "cc-issue-text");
    text.appendChild(node("p", "cc-issue-title", result.title));
    var count = result.students
      ? result.students + (result.students === 1 ? " student reported · " : " students reported · ")
      : "";
    text.appendChild(node("p", "cc-muted", count + result.status_label));
    item.appendChild(text);
    // A button of the report form that posts elsewhere: it carries the form's CSRF token, and
    // the voice view ignores the other fields.
    var button = node("button", "cc-btn", "Same problem, add my voice");
    button.type = "submit";
    button.formAction = result.voice_url;
    button.formNoValidate = true;
    item.appendChild(button);
    return item;
  }

  function show(results) {
    box.replaceChildren();
    if (!results.length) return;
    var card = node("div", "cc-similar");
    card.appendChild(node("h3", "", "Already reported?"));
    var list = node("ul", "cc-issue-list");
    results.forEach(function (result) {
      list.appendChild(row(result));
    });
    card.appendChild(list);
    box.appendChild(card);
  }

  function ask() {
    var request = ++latest;
    var type = form.querySelector('input[name="issue_type"]:checked');
    if (!title.value.trim()) return show([]);
    var query = new URLSearchParams({
      target: form.elements.target.value,
      issue_type: type ? type.value : "",
      title: title.value,
    });
    fetch(form.dataset.suggestUrl + "?" + query, { headers: { Accept: "application/json" } })
      .then(function (response) {
        if (!response.ok) throw new Error("Suggestions answered " + response.status);
        return response.json();
      })
      .then(function (data) {
        if (request === latest) show(data.results);
      })
      .catch(function (error) {
        // Handled: suggestions are optional, and sending the form still runs the duplicate check.
        console.warn("Could not load report suggestions.", error);
        if (request === latest) show([]);
      });
  }

  function later() {
    clearTimeout(timer);
    timer = setTimeout(ask, 300);
  }
  title.addEventListener("input", later);
  form.querySelectorAll('input[name="issue_type"]').forEach(function (radio) {
    radio.addEventListener("change", later);
  });
  // Enter in the title must send the report, never press a suggestion's button (which comes
  // before "Send report" in the form).
  title.addEventListener("keydown", function (event) {
    if (event.key !== "Enter") return;
    event.preventDefault();
    form.requestSubmit(form.querySelector('button[type="submit"]:not([formnovalidate])'));
  });
})();
