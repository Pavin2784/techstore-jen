// TechStore – small progressive enhancements. The site works without JavaScript.
document.addEventListener("DOMContentLoaded", function () {
  // Mobile navigation toggle
  var toggle = document.querySelector(".nav-toggle");
  var links = document.querySelector(".nav-links");
  if (toggle && links) {
    toggle.addEventListener("click", function () {
      var open = links.classList.toggle("open");
      toggle.setAttribute("aria-expanded", open ? "true" : "false");
    });
  }

  // Dismiss flash messages (and fade out success/info ones after a few seconds)
  document.querySelectorAll(".message").forEach(function (msg) {
    var close = msg.querySelector("button");
    if (close) close.addEventListener("click", function () { msg.remove(); });
    if (!msg.classList.contains("error")) {
      setTimeout(function () {
        msg.style.opacity = "0";
        setTimeout(function () { msg.remove(); }, 400);
      }, 6000);
    }
  });

  // Prevent double submits on forms that change data (cart / checkout)
  document.querySelectorAll("form[data-once]").forEach(function (form) {
    form.addEventListener("submit", function () {
      var btn = form.querySelector("button[type=submit]");
      if (btn) { btn.disabled = true; btn.textContent = "Please wait..."; }
    });
  });

  // Keep quantity inputs within [1, max]
  document.querySelectorAll("input[data-max]").forEach(function (input) {
    input.addEventListener("change", function () {
      var max = parseInt(input.dataset.max, 10) || 1;
      var value = parseInt(input.value, 10) || 1;
      input.value = Math.min(Math.max(value, 1), max);
    });
  });
});
