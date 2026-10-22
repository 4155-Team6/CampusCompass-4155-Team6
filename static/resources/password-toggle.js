// Adds a "Show" button next to each password field marked data-password-toggle. Without JS the
// field stays a plain password input; the button is only created here, so nothing is left
// dangling when scripts are off.
document.querySelectorAll("[data-password-toggle]").forEach(function (input) {
  var button = document.createElement("button");
  button.type = "button";
  button.className = "cc-auth-toggle";
  button.textContent = "Show";
  button.setAttribute("aria-controls", input.id);
  button.setAttribute("aria-pressed", "false");
  button.addEventListener("click", function () {
    var shown = input.type === "text";
    input.type = shown ? "password" : "text";
    button.textContent = shown ? "Show" : "Hide";
    button.setAttribute("aria-pressed", shown ? "false" : "true");
  });
  input.parentNode.classList.add("cc-auth-pw");
  input.parentNode.appendChild(button);
});
