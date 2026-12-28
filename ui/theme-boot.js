/* Apply saved theme before first paint (CSP-safe external script). */
(function () {
  try {
    var t = localStorage.getItem("gama_theme") || "light";
    if (t !== "dark") t = "light";
    document.documentElement.setAttribute("data-theme", t);
    var ms = document.querySelectorAll('meta[name="theme-color"]');
    for (var i = 0; i < ms.length; i++) ms[i].setAttribute("content", t === "dark" ? "#0e1014" : "#ffffff");
  } catch (e) {}
})();
