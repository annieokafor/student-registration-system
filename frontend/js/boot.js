// Runs before the page paints (a plain, blocking script in <head>), so a saved background and theme apply
// at once instead of flashing the default first. It is a file, not an inline <script>, because the
// Content-Security-Policy only allows scripts from this origin.
(function () {
  var root = document.documentElement;
  var background = "grain";
  try {
    var saved = localStorage.getItem("rollcall.background");
    if (saved === "mesh" || saved === "grain" || saved === "quilt" || saved === "spotlight") background = saved;
    if (localStorage.getItem("rollcall.motion") === "reduced") root.setAttribute("data-motion", "reduced");
  } catch (error) { /* storage blocked: use the defaults */ }
  root.setAttribute("data-theme", background === "spotlight" ? "night" : "paper");
  root.setAttribute("data-bg", background);
})();
