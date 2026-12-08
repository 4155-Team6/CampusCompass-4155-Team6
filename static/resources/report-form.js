/* The report form's live character count. The server and the input's maxlength enforce the limit
   without this. */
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
})();
