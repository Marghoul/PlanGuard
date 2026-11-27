// Runs before the stylesheet is applied so the page never flashes the wrong theme.
// Kept as a separate file because the CSP forbids inline scripts.
(function () {
  var mode = "system";
  try { mode = localStorage.getItem("planguard.theme") || "system"; } catch (e) { /* storage blocked */ }
  var dark = mode === "dark" || (mode !== "light" && window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches);
  document.documentElement.setAttribute("data-theme", dark ? "dark" : "light");
  document.documentElement.setAttribute("data-theme-mode", mode);
})();
