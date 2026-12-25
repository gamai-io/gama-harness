/* GAMACODE PWA controller: SW, install prompt, fullscreen, standalone, swipe sessions. */
(function () {
  "use strict";
  function $(id) { return document.getElementById(id); }
  function toast(msg) {
    try { if (window.GamaUI && window.GamaUI.toast) { window.GamaUI.toast(msg); return; } } catch (e) {}
    try {
      var t = $("toast");
      if (!t) return;
      t.textContent = String(msg || "");
      t.hidden = false;
      t.classList.add("show");
      setTimeout(function () { try { t.hidden = true; t.classList.remove("show"); } catch (e2) {} }, 3200);
    } catch (e3) {}
  }
  var deferredPrompt = null;
  function isStandalone() {
    try {
      return !!(window.matchMedia && (window.matchMedia("(display-mode: standalone)").matches ||
        window.matchMedia("(display-mode: fullscreen)").matches)) || window.navigator.standalone === true;
    } catch (e) { return false; }
  }
  function syncStandalone() {
    try { document.body.classList.toggle("pwa-standalone", isStandalone()); } catch (e) {}
  }
  function showInstall(on) {
    try {
      document.querySelectorAll("[data-pwa-install]").forEach(function (b) {
        if (on) b.removeAttribute("hidden"); else b.setAttribute("hidden", "hidden");
      });
    } catch (e) {}
  }
  async function doInstall() {
    if (deferredPrompt) {
      try {
        deferredPrompt.prompt();
        var ch = await deferredPrompt.userChoice;
        deferredPrompt = null;
        showInstall(false);
        if (ch && ch.outcome === "accepted") toast("Installing GAMACODE…");
      } catch (e) { deferredPrompt = null; showInstall(false); }
      return;
    }
    if (isStandalone()) { toast("GAMACODE is already running as an app."); return; }
    var secure = false;
    try { secure = window.isSecureContext || location.protocol === "https:" || location.hostname === "localhost" || location.hostname === "127.0.0.1"; } catch (e0) {}
    if (!secure) {
      toast("To install, open this page over HTTPS: " + String(location.href || "").replace(/^http:/, "https:") + " (Chrome ⋮ → Install app)");
    } else {
      toast("Chrome menu ⋮ → Install app / Add to home screen. If the button isn't there, wait a few seconds and refresh.");
    }
  }
  async function toggleFullscreen() {
    try {
      if (document.fullscreenElement) { await document.exitFullscreen(); return; }
      var el = document.documentElement;
      if (el && el.requestFullscreen) {
        await el.requestFullscreen({ navigationUI: "hide" });
        return;
      }
      toast("This browser does not support fullscreen.");
    } catch (e) { toast("Fullscreen is not allowed in this browser."); }
  }
  function metaTheme() {
    try {
      var dark = document.documentElement.getAttribute("data-theme") === "dark";
      var metas = document.querySelectorAll('meta[name="theme-color"]');
      var val = dark ? "#0f1115" : "#ffffff";
      metas.forEach(function (m) { m.setAttribute("content", val); });
    } catch (e) {}
  }
  /* KEYBOARD_FIT_V1 (20.12.2026): Android Chrome with keyboard (resizes-visual) was
     leaving the composer below the keyboard because .app was 100dvh of the layout viewport.
     interactive-widget=resizes-content + visualViewport sync keep the app exactly in
     the visible area (above the keyboard); kb-open hides the empty state. */
  var _kbRaf = 0;
  var _baseH = 0;
  function _isMobileLike() {
    try {
      return (window.matchMedia && window.matchMedia("(max-width: 900px)").matches) ||
        /Android|iPhone|iPad|iPod|Mobile/i.test(navigator.userAgent || "");
    } catch (e) { return true; }
  }
  function _inputFocused() {
    try {
      var ae = document.activeElement;
      return !!(ae && (ae.id === "input" || ae.tagName === "TEXTAREA" || (ae.tagName === "INPUT" && ae.type !== "file")));
    } catch (e) { return false; }
  }
  function syncViewport() {
    try {
      var vv = window.visualViewport;
      var ih = window.innerHeight || 0;
      var vh = ih;  /* VIEWPORT_STABLE_V1: layout height, never pinch-zoom collapsed vv.height */
      var root = document.documentElement;
      // Base height = maximum observed layout viewport height (without keyboard).
      // Android Chrome with interactive-widget=resizes-content also reduces innerHeight,
      // so we use the difference from the base height as a signal that the keyboard is open.
      if (!_isMobileLike()) { _baseH = 0; }
      else if (!_inputFocused()) { _baseH = Math.max(_baseH || 0, ih); }
      var kb = false;
      if (_isMobileLike()) {
        var focused = _inputFocused();
        if (vv && (ih - vv.height) > 90) kb = true;
        if (focused && _baseH && (_baseH - vh) > 90) kb = true;
        /* KB_HEURISTIC_SCREEN_V1 removed: screen.height is portrait-constant and falsely opened kb in landscape */
      }
      root.style.setProperty("--app-h", vh + "px");
      root.style.setProperty("--vv-top", Math.round(vv ? (vv.offsetTop || 0) : 0) + "px");
      document.body.classList.toggle("kb-open", kb);
      if (!kb) {
        root.style.removeProperty("--vv-top");
        if (window.scrollY) window.scrollTo(0, 0);
      }
    } catch (e) {}
  }
  function scheduleViewportSync() {
    try {
      if (_kbRaf) return;
      _kbRaf = window.requestAnimationFrame(function () {
        _kbRaf = 0; syncViewport();
      });
    } catch (e) { syncViewport(); }
  }
  function bindViewport() {
    syncViewport();
    try {
      if (window.visualViewport) {
        window.visualViewport.addEventListener("resize", scheduleViewportSync);
        window.visualViewport.addEventListener("scroll", scheduleViewportSync);
      }
    } catch (e) {}
    window.addEventListener("resize", scheduleViewportSync);
    window.addEventListener("orientationchange", function () { setTimeout(scheduleViewportSync, 150); });
    document.addEventListener("focusin", function (ev) {
      var t = ev.target;
      if (t && (t.id === "input" || t.tagName === "TEXTAREA" || t.tagName === "INPUT")) {
        setTimeout(function () { syncViewport(); try { window.scrollTo(0, 0); } catch (e0) {} }, 120);
        setTimeout(function () { syncViewport(); }, 380);
      }
    });
    document.addEventListener("focusout", function (ev) {
      var t = ev.target;
      if (t && (t.id === "input" || t.tagName === "TEXTAREA" || t.tagName === "INPUT")) {
        setTimeout(function () { _baseH = Math.max(window.innerHeight || 0, _baseH || 0); syncViewport(); }, 180);
        setTimeout(function () { syncViewport(); }, 420);
      }
    });
    // clicking the bottom part of the screen while the keyboard is open must not hide the input
    document.addEventListener("pointerdown", function (ev) {
      if (document.body.classList.contains("kb-open") && ev.target && ev.target.closest && !ev.target.closest("#input, #send, #stop, #queueBtn, button, a")) {
        // ne diramo fokus
      }
    }, { passive: true });
  }
  function switchTab(dir) {
    try {
      if (window.GamaUI && window.GamaUI.switchTab) window.GamaUI.switchTab(dir);
    } catch (e) {}
  }
  function bind() {
    syncStandalone();
    bindViewport();
    metaTheme();
    try {
      new MutationObserver(metaTheme).observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme", "class"] });
    } catch (e) {}
    document.querySelectorAll("[data-pwa-install]").forEach(function (b) {
      b.addEventListener("click", function (ev) { if (ev) { ev.preventDefault(); ev.stopPropagation(); } doInstall(); });
    });
    document.querySelectorAll("[data-pwa-fullscreen]").forEach(function (b) {
      b.addEventListener("click", function (ev) { if (ev) { ev.preventDefault(); ev.stopPropagation(); } toggleFullscreen(); });
    });
    // fullscreen change icon/title state
    document.addEventListener("fullscreenchange", function () {
      var b = $("fullscreenBtn");
      if (b) b.title = document.fullscreenElement ? "Exit fullscreen" : "Fullscreen";
    });
    showInstall(!isStandalone());  // INSTALL_BTN_ALWAYS_V1: button always visible when not installed; click gives a prompt or instructions
    // deep links iz manifest shortcuts
    try {
      var u = new URL(location.href);
      var nw = u.searchParams.get("new") === "1";
      var pnl = u.searchParams.get("panel") === "sessions";
      var src = u.searchParams.get("source") === "pwa";
      if (nw) setTimeout(function () { var b = $("newSession"); if (b) b.click(); }, 30);
      if (pnl) setTimeout(function () { try { if (window.innerWidth <= 900) { var t = $("sidebarToggle"); if (t) t.click(); } } catch (e) {} }, 80);
      if (nw || pnl || src) {
        u.searchParams.delete("new"); u.searchParams.delete("panel"); u.searchParams.delete("source");
        var q = u.searchParams.toString();
        history.replaceState(null, "", u.pathname + (q ? "?" + q : "") + u.hash);
      }
    } catch (e) {}
    // Swipe left/right = previous/next session (only outside input)
    try {
      var sx = 0, sy = 0, st = 0;
      document.addEventListener("touchstart", function (ev) {
        if (!ev.touches || ev.touches.length !== 1) return;
        var t = ev.target;
        if (t && t.closest && t.closest("input,textarea,select,button,.sidebar,.modal,[contenteditable=true],pre,code,table,.md,.bubble,.diff-pre,.msg")) return;
        sx = ev.touches[0].clientX; sy = ev.touches[0].clientY; st = Date.now();
      }, { passive: true });
      document.addEventListener("touchend", function (ev) {
        try {
          if (!sx || !ev.changedTouches || !ev.changedTouches.length) return;
          var t = ev.changedTouches[0], dx = t.clientX - sx, dy = t.clientY - sy;
          if (Date.now() - st < 650 && Math.abs(dx) > 72 && Math.abs(dx) > Math.abs(dy) * 1.8) {
            sx = 0;
            switchTab(dx < 0 ? 1 : -1);
          } else { sx = 0; }
        } catch (e) { sx = 0; }
      }, { passive: true });
    } catch (e) {}
    window.addEventListener("online", function () { toast("Network restored."); });
    window.addEventListener("offline", function () { toast("No network — check your connection."); });
  }
  window.addEventListener("beforeinstallprompt", function (ev) {
    try { ev.preventDefault(); } catch (e) {}
    deferredPrompt = ev;
    showInstall(true);
  });
  window.addEventListener("appinstalled", function () {
    deferredPrompt = null;
    showInstall(false);
    toast("GAMACODE is installed as an app.");
  });
  // Service worker (secure context only; localhost is allowed)
  try {
    if ("serviceWorker" in navigator && (window.isSecureContext || location.hostname === "localhost" || location.hostname === "127.0.0.1")) {
      window.addEventListener("load", function () {
        navigator.serviceWorker.register("/sw.js", { scope: "/" }).then(function (reg) {
          try { if (reg && reg.update) reg.update(); } catch (e) {}
        }).catch(function (e) { try { console.warn("PWA SW:", e); } catch (e2) {} });
      });
    }
  } catch (e) {}
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", bind);
  else bind();
  window.GamaPWA = { install: doInstall, fullscreen: toggleFullscreen, isStandalone: isStandalone, syncViewport: syncViewport };
})();
