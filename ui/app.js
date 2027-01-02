/* GAMA harness UI — vanilla JS, no external libs.
   All model content is rendered via textContent / createElement (no HTML injection). */
(function () {
  "use strict";

  var TOKEN_KEY = "gama_token", SID_KEY = "gama_sid", LOG_KEY = "gama_log", LOG_MAX = 200;
  var SIDS_KEY = "gama_sids", SIDS_MAX = 40;
  var TABS_KEY = "gama_open_tabs", TABS_MAX = 20;
  var SUB_TABS_KEY = "gama_sub_tabs_v1";  /* SUBAGENT_SESSION_TAB_V1 */
  function _subTabsLoad() {
    try { var o = JSON.parse(localStorage.getItem(SUB_TABS_KEY) || "{}"); return (o && typeof o === "object") ? o : {}; }
    catch (e) { return {}; }
  }
  function _subTabGet(sid) { try { return _subTabsLoad()[String(sid || "")] || {}; } catch (e) { return {}; } }
  function _subTabSet(sid, meta) {
    try {
      var all = _subTabsLoad();
      all[String(sid || "")] = Object.assign({}, all[String(sid || "")] || {}, meta || {}, { ts: Date.now() });
      localStorage.setItem(SUB_TABS_KEY, JSON.stringify(all));
    } catch (e) {}
  }
  function _shortModelName(m) {
    var x = String(m || "").trim();
    if (x.indexOf("/") >= 0) x = x.split("/").pop();
    return x ? x.slice(0, 26) : "";
  }
  function registerSubagentTab(d) {
    var ss = String((d && (d.sub_sid || d.id)) || "");
    if (!ss.startsWith("sub-")) return;
    var prev = _subTabGet(ss);
    var meta = {
      sub: true, sub_sid: ss,
      parent_sid: String((d && (d.parent_sid || prev.parent_sid)) || ""),
      role: String((d && (d.role || prev.role)) || "general"),
      model: String((d && (d.model || prev.model)) || ""),
      description: String((d && (d.description || prev.description)) || ""),
      task: String((d && (d.task || prev.task)) || ""),
      status: String((d && d.status) || (d && d.type === "subagent_start" ? "running"
        : (d && d.type === "subagent_done" ? ((d && d.ok === false) ? "failed" : "done") : (prev.status || "running"))))
    };
    _subTabSet(ss, meta);
    if (loadTabs().indexOf(ss) === -1) ensureTab(ss);
    renderSessionTabs();
    if (d && d.type === "subagent_start") {
      try { if (typeof showToast === "function") showToast((_uiLang() === "en" ? "Subagent session opened in new tab: " : "Pod-agent otvoren u novom tabu: ") + tabTitleFor(ss)); } catch (e) {}
    }
  }
  function openSubagentTab(ss, meta) {
    ss = String(ss || "");
    if (!ss) return;
    if (meta) _subTabSet(ss, Object.assign({}, meta, { sub: true, sub_sid: ss }));
    ensureTab(ss);
    openTabSession(ss);
    renderSessionTabs();
  }
  function _renderSubBanner(info) {
    var sid = String(getSid() || "");
    var isSub = sid.startsWith("sub-");
    var inp = $("input");
    if (inp) {
      inp.readOnly = false;  /* SUB_STEER_V1: child threads can be steered */
      inp.placeholder = isSub ? "Steer this subagent (message goes to child session)…" : "Ask GAMACODE…";
    }
    var sendBtn = $("send");
    if (sendBtn) sendBtn.disabled = false;
    var chat = document.querySelector(".chat-col.main.spacer");
    var b = $("subBanner");
    if (!isSub) { if (b && b.parentNode) b.parentNode.removeChild(b); return; }
    if (!chat) return;
    if (!b) { b = el("div", "sub-banner"); b.id = "subBanner"; chat.insertBefore(b, chat.firstChild); }
    var d = info || _subTabGet(sid) || {};
    b.textContent = "";
    var top = el("div", "sub-banner-top");
    top.appendChild(el("span", "msg-badge", "SUB " + (_uiLang() === "en" ? "agent" : "agent")));
    top.appendChild(el("span", "sub-banner-role", String(d.role || d.agent || "general")));
    top.appendChild(el("span", "sub-banner-model", "model: " + (_shortModelName(d.model || "") || "—")));
    var st = String(d.status || "running");
    top.appendChild(el("span", "sub-banner-status " + st, st === "running" ? "● live" : (st === "done" ? "✓ done" : st)));
    if (d.parent_sid) {
      var back = el("button", "linkbtn", "↩ " + (_uiLang() === "en" ? "Parent" : "Roditelj"));
      back.type = "button";
      back.onclick = function (ev) { if (ev) ev.preventDefault(); openTabSession(d.parent_sid); };
      top.appendChild(back);
    }
    if (st === "running") {
      var stop = el("button", "linkbtn", "⏹ Stop");
      stop.type = "button";
      stop.onclick = function (ev) {
        if (ev) { ev.preventDefault(); ev.stopPropagation(); }
        stop.disabled = true; stop.textContent = "Stopping…";
        fetchJSON("/subagents/cancel", { method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ id: sid }), timeout: 8000 }).then(function () {
          if (typeof showToast === "function") showToast("Subagent stopped");
          loadAgentsView();
        }).catch(function () { stop.disabled = false; stop.textContent = "⏹ Stop"; });
      };
      top.appendChild(stop);
    }
    b.appendChild(top);
    var desc = String(d.description || d.task || "").replace(/\s+/g, " ").trim().slice(0, 180);
    if (desc) b.appendChild(el("div", "sub-banner-task", desc));
  }
  var PIN_KEY = "gama.pins";
  var THEME_KEY = "gama_theme", THEME_DEFAULT = "light";
  var THEME_NAMES = [
    "default", "midnight", "nord", "dracula", "solarized", "gruvbox",
    "monokai", "tokyo", "catppuccin", "one-dark", "github", "paper",
    "sepia", "ocean", "forest", "sunset", "rose", "amber", "slate",
    "contrast", "matrix", "cyberpunk", "mint", "lavender"
  ];
  /* UI_THEMES_V2: only two clean themes (light/white and dark); old names
     are mapped to light for localStorage compatibility. */
  var THEMES = ["light", "dark"];
  var THEME_LABELS = { light: "Light", dark: "Dark" };
  var KEYBINDS_KEY = "gama.keybinds";
  var KEYBIND_DEFAULTS = {
    palette: "ctrl+k", "new": "ctrl+n", model: "ctrl+m", stop: "escape", help: "ctrl+/"
  };
  var NOTIFY_KEY = "gama.notify";
  var PREVIEW_FW_KEY = "gama_preview_fullwidth";  /* JCODE_PREVIEW_FULLWIDTH_V1 */
  /* CONTEXT_WINDOWS_V1: mirror server-side CONTEXT_LIMITS (gama_harness.py) za ctx %. */
  var CONTEXT_WINDOWS = {
    "gpt-4o": 128000, "gpt-4o-mini": 128000, "gpt-4": 8192,
    "claude": 200000, "claude-3": 200000, "claude-sonnet": 200000, "claude-opus": 200000,
    "deepseek": 64000, "deepseek-chat": 64000, "deepseek-flash": 64000,
    "gemini": 1000000, "qwen": 128000, "mistral": 32000, "llama": 128000
  };
  /* Image upload is not supported in /chat on this server (no image field) — the button stays hidden. */
  var IMAGE_SUPPORTED = true;
  var _filesSearchOk = null;
  var _agentStatus = {};        // sid -> {sid, state, tool, last_ms}
  var _agentStatusSig = "";     // avoid sidebar re-render if the status doesn't change
  var _agentsAvailable = null;  // null = unknown, true = works, false = 404/no endpoint
  var _attBySid = {};           // ATT_PER_SESSION_V1: attached files per session (no cross-tab leak)
  function _attFiles(sid) {
    sid = String(sid || getSid() || "_");
    if (!_attBySid[sid]) _attBySid[sid] = [];
    return _attBySid[sid];
  }

  function $(id) { return document.getElementById(id); }
  function el(tag, cls, text) {
    var n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined && text !== null) n.textContent = String(text);
    return n;
  }
  function frag() { return document.createDocumentFragment(); }
  function nearBottom(box) {
    if (!box) return true;
    return (box.scrollHeight - box.scrollTop - box.clientHeight) < 48;
  }
  /* STICK_BOTTOM_V1: the conversation FOLLOWS the bottom by itself. Scroll listener remembers
     whether the user is at the bottom; MutationObserver (childList+subtree+charData) after
     EVERY change (stream line, tool card, panel above bubble) returns to the bottom
     if stick is enabled. User scrolls up -> stick=false (pause),
     returns to the bottom -> stick=true (resumes). No more "nearBottom caught
     it so it forever runs away" because distance is not computed BEFORE content growth. */
  var _stick = true, _stickRaf = false, _userWant = false, _lastSnap = 0, _lastStickD = 0;
  function stickJump(box) {
    if (!box) return;
    _lastSnap = Date.now();
    try { box.scrollTop = box.scrollHeight; } catch (e) {}
  }
  function stickForce() {
    _stick = true; _userWant = false;
    stickJump($("log"));
  }
  /* STICK_BOTTOM_V1: the bottom is followed unless the USER scrolled (wheel/touch/
     keyboard/scrollbar). Programmatic drift (scroll anchoring, content-visibility
     resize, inserting panels ABOVE) does NOT disable stick — snap back to the bottom (throttle
     90ms). Return to the bottom -> stick=true; scroll up -> stick=false (pause). */
  window.__stickState = function () {  /* dijagnostika */
    var box = $("log");
    return { stick: _stick, raf: _stickRaf, userWant: _userWant,
             dist: box ? Math.round(box.scrollHeight - box.scrollTop - box.clientHeight) : -1,
             ov: box ? getComputedStyle(box).overflowY : "?" };
  };
  function stickInit() {
    var box = $("log");
    if (!box || box.__stickInit) return;
    box.__stickInit = 1;
    /* STICK_SCROLL_FIX_V1: only an upward wheel/touch/key scroll pauses following.
       Clicking a tool card or typing must NOT disable auto-scroll. */
    box.addEventListener("wheel", function (ev) { if (ev && Number(ev.deltaY) < 0) _userWant = true; }, { passive: true });
    try {  /* STICK_POINTER_PAUSE_V1: pointer/touch drag (incl. scrollbar thumb) pauses follow on move upward */
      var _ptrY0 = null;
      box.addEventListener("pointerdown", function (ev) { try { _ptrY0 = ev.clientY; } catch (ePD0) {} }, { passive: true });
      box.addEventListener("pointermove", function (ev) {
        try { if (_ptrY0 !== null && ev.buttons && ev.clientY > _ptrY0 + 6) { _userWant = true; } } catch (ePM0) {}
      }, { passive: true });
      box.addEventListener("pointerup", function () { _ptrY0 = null; }, { passive: true });
    } catch (ePP) {}
    var _touchY = 0;
    box.addEventListener("touchstart", function (ev) { try { _touchY = ev.touches[0].clientY; } catch (eT) {} }, { passive: true });
    box.addEventListener("touchmove", function (ev) { try { if (ev.touches[0].clientY > _touchY + 4) _userWant = true; } catch (eT2) {} }, { passive: true });
    box.addEventListener("keydown", function (ev) {
      if (ev && (ev.key === "PageUp" || ev.key === "ArrowUp" || ev.key === "Home")) _userWant = true;
    }, { passive: true });
    box.addEventListener("scroll", function () {
      var d = box.scrollHeight - box.scrollTop - box.clientHeight;
      var prevH = box.__lastSh || 0;
      var _lt = box.__lastTop;
      var _chNow = box.clientHeight;
      var _resized = (box.__lastCh !== undefined && _chNow !== box.__lastCh);  /* STICK_RESIZE_GUARD_V1 */
      if (_userWant) {
        if (d <= 16 && (d < _lastStickD || d <= 2)) {
          _stick = true; _userWant = false;   /* korisnik se vratio na dno -> prati */
        } else {
          _stick = false;
        }
        _lastStickD = d;
        box.__lastSh = box.scrollHeight;
        box.__lastTop = box.scrollTop;
        return;
      }
      if (_stick) {
        if (d > 48) {
          /* STICK_USER_VS_GROWTH_V1: ignore programmatic snap/growth within 150ms of stickJump
             and viewport-height changes (keyboard/resize); only real upward user scroll pauses follow. */
          var _recentSnap = (Date.now() - _lastSnap) < 150;
          var _movedUp = (_lt !== undefined) && (box.scrollTop < _lt - 2);
          if (_resized || (_recentSnap && !_movedUp)) {
            stickJump(box);
          } else {
            _stick = false;
            _userWant = true;
          }
        } else if (d > 2) {
          stickJump(box);
        }
      } else if (d <= 16 && box.scrollHeight >= prevH) {
        _stick = true;
      }
      _lastStickD = d;
      box.__lastSh = box.scrollHeight;
      box.__lastTop = box.scrollTop;
      box.__lastCh = _chNow;
    }, { passive: true });
    /* STICK_VIEWPORT_REPIN_V1: mobile keyboard / resize re-pins bottom only if following */
    try {
      var _stickRepin = function () {
        if (!_stick || _userWant) return;
        setTimeout(function () {
          try { if (_stick && !_userWant) { var _lb = $("log"); if (_lb) stickJump(_lb); } } catch (eRP0) {}
        }, 60);
      };
      window.addEventListener("resize", _stickRepin, { passive: true });
      if (window.visualViewport && window.visualViewport.addEventListener) {
        var _vvApply = function () {
          try {
            if (window.visualViewport) {
              document.documentElement.style.setProperty("--vvh", Math.round(window.visualViewport.height) + "px");
            }
          } catch (eVV0) {}
          try { _stickRepin(); } catch (eVV1) {}
        };
        window.visualViewport.addEventListener("resize", _vvApply, { passive: true });
        window.visualViewport.addEventListener("scroll", _vvApply, { passive: true });
        try { _vvApply(); } catch (eVV2) {}
      }
    } catch (eRP) {}
    if (typeof MutationObserver === "undefined") return;
    new MutationObserver(function () {
      if (!_stick || _stickRaf) return;
      _stickRaf = true;
      (window.requestAnimationFrame || function (f) { setTimeout(f, 16); })(function () {
        _stickRaf = false;
        if (_stick) stickJump(box);
      });
    }).observe(box, { childList: true, subtree: true, characterData: true });
  }

  function token() {
    /* TOKEN_FALLBACK_V1 (2026-12-02): the token field is filled only later in init();
       terminal/share opened before that must take the token from localStorage. */
    try {
      var v = ($("token") && $("token").value) || "";
      if (!v) { try { v = localStorage.getItem(TOKEN_KEY) || ""; } catch (e2) {} }
      return String(v || "").trim();
    } catch (e) { return ""; }
  }
  function newSid() {
    var r = "";
    try { if (window.crypto && crypto.randomUUID) r = crypto.randomUUID(); } catch (e) {}
    if (!r) r = "web-" + Date.now().toString(36) + "-" + Math.random().toString(36).slice(2, 10);
    return r;
  }
  function getSid() {
    var s = null;
    try { s = localStorage.getItem(SID_KEY); } catch (e) {}
    if (!s) { s = newSid(); try { localStorage.setItem(SID_KEY, s); } catch (e2) {} }
    return s;
  }
  function _syncUrlSid(s) {
    try {
      if (String(s || "").length < 4) return;
      var u = new URL(location.href);
      u.searchParams.set("sid", String(s));
      history.replaceState(null, "", u.pathname + "?" + u.searchParams.toString() + u.hash);
    } catch (eUS0) {}
  }
  function setSid(s) {
    try { localStorage.setItem(SID_KEY, s); } catch (e) {}
    _syncUrlSid(s);
    try { _tabsSyncDebounced(); } catch (eTS4) {}
    try { $("sidLabel").textContent = s; } catch (e2) {}
    var n = $("slSid");
    if (n) { n.textContent = "sid: " + String(s || "").slice(0, 8); n.title = String(s || ""); }
  }
  function headers(extra) {
    var h = extra || {}, t = token();
    if (t) h["X-Token"] = t;
    return h;
  }
  function fmtTime(ts) {
    var d = ts ? new Date(ts) : new Date();
    try {
      return d.toLocaleTimeString("bs-BA", { hour: "2-digit", minute: "2-digit" });
    } catch (e) {
      return d.toTimeString().slice(0, 5);
    }
  }
  function relTime(ts) {
    var n = Number(ts) || 0;
    if (!n) return "";
    if (n < 1e12) n = n * 1000;  // TS_UNIT_V1: /sessions vraca sekunde, ne ms
    var s = Math.max(0, Math.round((Date.now() - n) / 1000));
    if (s < 60) return s + "s";
    if (s < 3600) return Math.round(s / 60) + "m";
    if (s < 86400) return Math.round(s / 3600) + "h";
    return Math.round(s / 86400) + "d";
  }
  function fmtDate(ts) {
    var n = Number(ts) || 0;
    if (!n) return "";
    var d = new Date(n);
    try {
      return d.toLocaleDateString("bs-BA", { day: "2-digit", month: "2-digit", year: "2-digit" });
    } catch (e) {
      return d.toISOString().slice(0, 10);
    }
  }

  /* ---- banners / auth ---- */
  function showAuthBanner(msg) {
    try {
      var b = $("authBanner");
      if (!b) return;
      if (msg) b.textContent = msg;
      b.hidden = false;
      var body = document.body;
      if (body) body.classList.remove("has-token");
    } catch (e) {}
  }
  function hideAuthBanner() {
    try { var b = $("authBanner"); if (b) b.hidden = true; } catch (e) {}
  }
  function showOnboard(msg) {
    try {
      var b = $("onboardBanner");
      if (!b) return;
      if (msg) b.textContent = msg;
      b.hidden = !msg;
    } catch (e) {}
  }
  function applyTokenVisibility() {
    try {
      var body = document.body;
      if (!body) return;
      var saved = "";
      try { saved = localStorage.getItem(TOKEN_KEY) || ""; } catch (e) {}
      var has = !!(token() || saved);
      if (has) body.classList.add("has-token");
      else body.classList.remove("has-token");
      var c = $("connectToken");
      if (c) c.hidden = has;
    } catch (e) {}
  }
  /* DEVICE_AUTO_AUTH_V1 (20.12.2026): the installed app works without a token/link.
     On start (and on every 401/403) it requests a fresh long-lived admin token from /device/auth. */
  var _deviceAuthPromise = null;
  var _authGate = null;
  function deviceId() {
    try {
      var d = localStorage.getItem("gama_device_id") || "";
      if (!d) {
        try { d = (crypto.randomUUID && crypto.randomUUID()) || ""; } catch (e0) {}
        if (!d) d = "dev-" + Date.now().toString(36) + "-" + Math.random().toString(36).slice(2, 10);
        localStorage.setItem("gama_device_id", d);
      }
      return d;
    } catch (e) { return "dev"; }
  }
  function autoDeviceAuth() {
    if (_deviceAuthPromise) return _deviceAuthPromise;
    var _acDA = (typeof AbortController !== "undefined") ? new AbortController() : null;
    var _tmDA = _acDA ? setTimeout(function () { try { _acDA.abort(); } catch (eDA) {} }, 8000) : null;
    _deviceAuthPromise = fetch("/device/auth?did=" + encodeURIComponent(deviceId()), {
      cache: "no-store", headers: { "Accept": "application/json" },
      signal: _acDA ? _acDA.signal : undefined
    }).then(function (r) { if (_tmDA) clearTimeout(_tmDA); return r; }, function (e) {
      if (_tmDA) clearTimeout(_tmDA); throw e;
    })
      .then(function (r) {
        return r.text().then(function (txt) {
          var j = null; try { j = txt ? JSON.parse(txt) : null; } catch (e) {}
          if (!r.ok || !j || !j.ok || !j.token) throw new Error("device auth " + r.status);
          return j;
        });
      })
      .then(function (j) {
        function _applyDevTok(tok) {
          try { localStorage.setItem(TOKEN_KEY, tok); } catch (e) {}
          try { if (!localStorage.getItem(SID_KEY) && j.sid) localStorage.setItem(SID_KEY, j.sid); } catch (eS) {}
          try { if ($("token")) $("token").value = tok; } catch (e2) {}
          try { applyTokenVisibility(); } catch (e3) {}
          hideAuthBanner();
        }
        var _oldTok = "";
        try { _oldTok = localStorage.getItem(TOKEN_KEY) || ""; } catch (eOld) {}
        if (!_oldTok || _oldTok === j.token) {
          _applyDevTok(j.token);
          _deviceAuthPromise = null;
          return j;
        }
        /* DEVICE_AUTH_REFRESH_INVALID_V1: keep a WORKING existing (possibly scoped) token,
           but replace a stale/expired/revoked token (e.g. after server restart) with the fresh device token */
        return fetch("/models", { cache: "no-store", headers: { "X-Token": _oldTok, "Accept": "application/json" } })
          .then(function (rr) {
            if (rr && (rr.status === 401 || rr.status === 403)) {
              _applyDevTok(j.token);
              var j2 = Object.assign({}, j, { refreshed: true });
              _deviceAuthPromise = null;
              return j2;
            }
            _applyDevTok(_oldTok);  /* valid token preserved */
            _deviceAuthPromise = null;
            return j;
          })
          .catch(function () {
            _applyDevTok(_oldTok);
            _deviceAuthPromise = null;
            return j;
          });
      })
      .catch(function (e) { _deviceAuthPromise = null; throw e; });
    return _deviceAuthPromise;
  }
  function _authRetryable(url) {
    try {
      var u = String(url || "");
      return u.indexOf("/device/auth") < 0 && u.indexOf("/join") < 0 && u.indexOf("/health") < 0;
    } catch (e) { return false; }
  }
  function tokenFromUrl() {
    try {
      var u = new URL(window.location.href);
      var hp = new URLSearchParams(String(u.hash || "").replace(/^#/, ""));
      var t = (hp.get("token") || "").trim();
      if (t) {
        localStorage.setItem(TOKEN_KEY, t);
        hp.delete("token");
        var rest = hp.toString();
        window.history.replaceState({}, "", u.pathname + (u.search ? u.search : "") + (rest ? "#" + rest : ""));
      }
    } catch (e) {}
  }
  function focusToken() {
    try {
      document.body.classList.remove("has-token");
      var t = $("token");
      if (t) { t.hidden = false; }
      var vis = t && t.offsetParent !== null;
      if (vis) { try { t.focus(); t.select && t.select(); } catch (e0) {} return; }
      /* MOBILE_TOKEN_PROMPT_V1: on the phone #token is hidden by CSS -> prompt */
      var tv = window.prompt("GAMA token (X-Token):", token() || "");
      if (tv === null) return;
      tv = String(tv).trim();
      try { localStorage.setItem(TOKEN_KEY, tv); } catch (e1) {}
      if (t) { t.value = tv; try { t.dispatchEvent(new Event("change")); } catch (e2) {} }
      applyTokenVisibility();
      if (tv) { hideAuthBanner(); try { ping(); loadStats(); loadSessions(); } catch (e3) {} }
      else showAuthBanner();
    } catch (e) {}
  }

  function profileFromUrl() {
    try {
      var u = new URL(window.location.href);
      var pf = (u.searchParams.get("profile") || "").trim().toLowerCase();
      if (pf) {
        localStorage.setItem("gama.profile", pf);
        u.searchParams.delete("profile");
        window.history.replaceState({}, "", u.pathname + (u.search ? u.search : "") + u.hash);
      }
    } catch (e) {}
  }
  function currentProfile() {
    try { return localStorage.getItem("gama.profile") || ""; } catch (e) { return ""; }
  }
  function fetchJSON(url, opts, _retried) {
    if (!opts || !opts.headers) { opts = opts || {}; opts.headers = opts.headers || {}; }
    var _pf = currentProfile();
    if (_pf && !opts.headers["X-Gama-Profile"]) opts.headers["X-Gama-Profile"] = _pf;
    opts = opts || {};
    opts.headers = headers(opts.headers);
    var _timeout = 0;
    try { _timeout = Number(opts.timeout || 0); } catch (e) {}
    try { delete opts.timeout; } catch (e2) {}
    var _ac = null, _tm = null;
    if (_timeout > 0 && typeof AbortController !== "undefined" && !opts.signal) {
      _ac = new AbortController();
      opts.signal = _ac.signal;
      _tm = setTimeout(function () { try { _ac.abort(); } catch (e) {} }, _timeout);
    }
    function _clear() { if (_tm) { clearTimeout(_tm); _tm = null; } }
    function _norm(e) {
      if (_ac && e && (e.name === "AbortError" || e.code === 20)) {
        var t = new Error("timeout");
        t.timeout = true;
        return t;
      }
      return e;
    }
    if (!_retried && _authGate && _authRetryable(url)) {
      var _gopts = { headers: {}, method: opts.method, body: opts.body, timeout: _timeout };
      try {
        Object.keys(opts.headers || {}).forEach(function (_hk) {
          if (_hk.toLowerCase() !== "x-token") _gopts.headers[_hk] = opts.headers[_hk];
        });
      } catch (eGH) {}
      _clear();
      return _authGate.then(function () { return fetchJSON(url, _gopts, true); });
    }
    return fetch(url, opts).then(function (res) {
      return res.text().then(function (txt) {
        var j = null;
        try { j = txt ? JSON.parse(txt) : null; } catch (e) {}
        if (!res.ok) {
          var err = new Error("HTTP " + res.status + (j && j.err ? ": " + j.err : ""));
          err.status = res.status; err.body = j;
          if (res.status === 401 && !_retried && _authRetryable(url)) {
            err._reauth = true;
          }  /* AUTH_REAUTH_401_V1: 403 with body is a real authorization error */
          throw err;
        }
        return j;
      });
    }).then(function (v) { _clear(); return v; }, function (e) {
      _clear();
      if (e && e._reauth) {
        return autoDeviceAuth().then(function () {
          return fetchJSON(url, { headers: {}, method: opts.method, body: opts.body }, true);
        }).catch(function () {
          showAuthBanner("Lost connection to server — check network (token is obtained automatically).");
          throw _norm(e);
        });
      }
      throw _norm(e);
    });
  }

  /* ---- local history ---- */
  function loadLog() {
    try { return JSON.parse(localStorage.getItem(LOG_KEY) || "[]") || []; } catch (e) { return []; }
  }
  function _draftKey(sid) { return "gama_draft_" + String(sid || ""); }
  function _inputDraftKey(sid) { return "gama_input_draft_" + String(sid || ""); }
  function saveInputDraft(sid) {
    try {
      var inp = $("input");
      if (!inp) return;
      var k = _inputDraftKey(sid || getSid()), v = String(inp.value || "");
      if (v.trim()) localStorage.setItem(k, v.slice(0, 20000));
      else localStorage.removeItem(k);
    } catch (e) {}
  }
  function loadInputDraft(sid) {
    try {
      var inp = $("input");
      if (!inp) return;
      var v = localStorage.getItem(_inputDraftKey(sid || getSid())) || "";
      inp.value = v;
      try { autoGrow(); } catch (e1) {}
      try { updateMentionMenu(); } catch (e2) {}
    } catch (e) {}
  }
  var _draftTs = 0;
  function saveDraft(sid, text) {
    try {
      var k = _draftKey(sid);
      if (text) localStorage.setItem(k, String(text).slice(0, 20000));
      else localStorage.removeItem(k);
    } catch (e) {}
  }
  function restoreDraft() {
    try {
      var sid = getSid(), t = localStorage.getItem(_draftKey(sid));
      if (!t) return;
      var lb = $("log");
      if (lb && lb.children.length > 0) return;  /* DRAFT_NO_RACE_V1: server history already rendered */
      appendMsg("bot", el("div", "bubble md", String(t)));
      appendMsg("bot", el("div", "bubble muted", "(answer was in progress — saved on reload)"));
      localStorage.removeItem(_draftKey(sid));
    } catch (e) {}
  }

  function saveLog(role, text, sidArg) {
    var all = loadLog();
    all.push({ sid: sidArg || getSid(), role: role, text: String(text).slice(0, 8000), ts: Date.now() });
    if (all.length > LOG_MAX) all = all.slice(all.length - LOG_MAX);
    try { localStorage.setItem(LOG_KEY, JSON.stringify(all)); } catch (e) {}
    try { if (role === "user" && (!sidArg || sidArg === getSid())) touchSid(text); } catch (e2) {}
  }
  function restoreLog() {
    var sid = getSid(), all = loadLog(), box = $("log");
    if (!box) return;
    _stashEphemeral(box);
    box.textContent = "";
    try { box._histSig = ""; box._histSid = ""; } catch (eHS) {}
    all.filter(function (m) { return m && m.sid === sid; }).slice(-40).forEach(function (m) {
      addMessage(m.role === "user" ? "user" : "bot", m.text, { ts: m.ts });
    });
    /* LIVE_TURN_KEEP_V1: return to a session with a local turn still running -> re-attach
       the live bubble (status, reasoning, tool cards, streamed text) instead of losing it. */
    try {
      var _lw = _liveTurnWrap(sid);
      if (_lw && _lw.dataset && _lw.dataset.finalized !== "1") box.appendChild(_lw);
    } catch (eLW0) {}
    _restoreEphemeral(box, [], sid);
    updateEmpty();
    stickForce();
  }

  function updateEmpty() {
    var box = $("log"), empty = $("empty");
    if (!box || !empty) return;
    var has = !!box.querySelector(".msg");
    empty.hidden = has;
    box.hidden = !has;
    try { box.style.display = has ? "" : "none"; } catch (e) {}
    if (!has) renderRecentSessions();
  }
  function appendMsg(role, node) {
    var wrap = el("div", "msg " + role);
    wrap.appendChild(node);
    var box = $("log");
    if (box) { box.appendChild(wrap); if (_stick) stickJump(box); }  /* STICK_BOTTOM_FIX_V1 */
    updateEmpty();
    return wrap;
  }
  /* BOT_AUDIO_V1: [FILE: ...mp3|ogg|wav] in the response -> player (fetch with token -> blob URL) */
  function renderBotImages(bubble, text) {
    try {
      var re = /\[FILE:\s*([^\]\r\n]+\.(?:png|jpg|jpeg|webp|gif))\]/gi, m, seen = {};
      while ((m = re.exec(String(text || ""))) !== null) {
        var path = m[1].trim();
        if (seen[path]) continue;
        seen[path] = 1;
        (function (pth) {
          fetch("/download?path=" + encodeURIComponent(pth), { headers: headers({}) })
            .then(function (r) { if (!r.ok) throw new Error("img " + r.status); return r.blob(); })
            .then(function (b) {
              var im = document.createElement("img");
              im.className = "msg-img";
              im.src = URL.createObjectURL(b);
              im.alt = "screenshot";
              bubble.appendChild(im);
            }).catch(function () {});
        })(path);
      }
    } catch (e) {}
  }

  function renderBotAudio(bubble, text) {
    try {
      var re = /\[FILE:\s*([^\]\r\n]+\.(?:mp3|ogg|wav|m4a))\]/gi, m, seen = {};
      while ((m = re.exec(String(text || ""))) !== null) {
        var path = m[1].trim();
        if (seen[path]) continue;
        seen[path] = 1;
        (function (pth) {
          var url = "/download?path=" + encodeURIComponent(pth);
          fetch(url, { headers: headers({}) }).then(function (r) {
            if (!r.ok) throw new Error("download " + r.status);
            return r.blob();
          }).then(function (b) {
            var a = document.createElement("audio");
            a.controls = true;
            a.className = "audio-msg";
            a.src = URL.createObjectURL(b);
            bubble.appendChild(a);
          }).catch(function () {});
        })(path);
      }
    } catch (e) {}
  }

  function createAudioPlayer(url) {
    var player = el("div", "audio-player");
    var audio = new Audio(url);
    var btn = el("button", "", "▶");
    btn.type = "button";
    var progress = el("div", "progress-bar");
    var fill = el("div", "progress-fill");
    progress.appendChild(fill);
    var lbl = el("span", "time-lbl", "00:00");
    btn.addEventListener("click", function () {
      if (audio.paused) {
        var _pr = audio.play();
        if (_pr && _pr.catch) _pr.catch(function (eAP) {
          btn.textContent = "▶";
          try { if (typeof showToast === "function") showToast("Audio could not play: " + ((eAP && eAP.message) || "blocked")); } catch (eAP2) {}
        });
        else btn.textContent = "⏸";
      }
      else { audio.pause(); btn.textContent = "▶"; }
    });
    audio.addEventListener("timeupdate", function () {
      if (audio.duration) {
        var pct = (audio.currentTime / audio.duration) * 100;
        fill.style.width = pct + "%";
        var m = Math.floor(audio.currentTime / 60);
        var s = Math.floor(audio.currentTime % 60);
        lbl.textContent = (m < 10 ? "0" : "") + m + ":" + (s < 10 ? "0" : "") + s;
      }
    });
    audio.addEventListener("ended", function () {
      btn.textContent = "▶"; fill.style.width = "0%"; lbl.textContent = "00:00";
    });
    progress.addEventListener("click", function (ev) {
      var r = progress.getBoundingClientRect();
      var pct = (ev.clientX - r.left) / r.width;
      if (audio.duration) { audio.currentTime = pct * audio.duration; }
    });
    player.appendChild(btn); player.appendChild(progress); player.appendChild(lbl);
    return player;
  }

  function lastUserText() {
    var nodes = document.querySelectorAll("#log .msg.user .bubble");
    var n = nodes[nodes.length - 1];
    var txt = n ? String(n.textContent || "").trim() : "";
    if (txt) return txt;
    var all = loadLog(), sid = getSid();
    for (var i = all.length - 1; i >= 0; i--) {
      var m = all[i];
      if (m && m.sid === sid && m.role === "user" && m.text) return String(m.text);
    }
    return "";
  }
  /* EDIT_RESEND_UI_V1: edit a user message in place, POST /message/edit, reload history, then resend. */
  function editAndResend(bubble, opts) {
    opts = opts || {};
    var sid = String(opts.sid || getSid() || "");
    var idx = Number(opts.msgIndex);
    if (!sid || !isFinite(idx) || idx < 0) { showToast("Edit unavailable"); return; }
    var wrap = bubble && bubble.parentNode;
    if (!wrap) return;
    var st = null;
    try { st = _sess(sid); } catch (eES0) {}
    if (st && (st.sending || st.es || st.remoteActive)) {
      showToast("Wait for the current response or stop it first");
      return;
    }
    var existing = wrap.querySelector(".edit-resend-box");
    if (existing) {
      var exTa = existing.querySelector("textarea");
      if (exTa) { exTa.focus(); try { exTa.setSelectionRange(exTa.value.length, exTa.value.length); } catch (eES1) {} }
      return;
    }
    var orig = "";
    if (bubble.firstChild && bubble.firstChild.nodeType === 3) orig = String(bubble.firstChild.textContent || "");
    else orig = String(bubble.textContent || "");
    var box = el("div", "edit-resend-box");
    var ta = document.createElement("textarea");
    ta.className = "edit-resend-input";
    ta.value = orig;
    ta.rows = Math.max(2, Math.min(12, orig.split("\n").length + 1));
    ta.setAttribute("aria-label", "Edit message text");
    box.appendChild(ta);
    var row = el("div", "edit-resend-actions");
    var save = el("button", "btn primary edit-resend-save", "Save & resend");
    save.type = "button";
    var cancel = el("button", "btn edit-resend-cancel", "Cancel");
    cancel.type = "button";
    function closeBox() { try { if (box.parentNode) box.parentNode.removeChild(box); } catch (eES2) {} }
    cancel.onclick = function (ev) { if (ev) ev.preventDefault(); closeBox(); };
    save.onclick = function (ev) {
      if (ev) ev.preventDefault();
      var txt = String(ta.value || "").trim();
      if (!txt) { showToast("Message text is required"); ta.focus(); return; }
      save.disabled = true; save.textContent = "Saving…";
      fetchJSON("/message/edit", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ sid: sid, index: idx, text: txt })
      }).then(function (r) {
        if (!r || r.ok === false) throw new Error((r && r.err) || "edit failed");
        closeBox();
        return fetchJSON("/session?sid=" + encodeURIComponent(sid), { timeout: 8000 }).then(function (j) {
          if (j && Array.isArray(j.msgs)) { try { renderHistory(j); } catch (eERH) {} }
          setTimeout(function () {
            try { send(txt, sid, [], { preserveInput: true }); } catch (eESND) {}
          }, 30);
        });
      }).catch(function (e) {
        save.disabled = false; save.textContent = "Save & resend";
        showToast("Edit failed: " + ((e && e.message) || "error"));
      });
    };
    row.appendChild(save); row.appendChild(cancel);
    box.appendChild(row);
    wrap.appendChild(box);
    ta.focus();
    try { ta.setSelectionRange(ta.value.length, ta.value.length); } catch (eES3) {}
  }
  function makeMsgActions(bubble, role, opts) {
    opts = opts || {};
    var row = el("div", "msg-actions");
    function mk(label, title, fn) {
      var b = el("button", "msg-action", label);
      b.type = "button";
      b.title = title;
      b.setAttribute("aria-label", title);
      b.addEventListener("click", function (ev) {
        if (ev) { ev.preventDefault(); ev.stopPropagation(); }
        fn();
      });
      return b;
    }
    row.appendChild(mk("Copy", "Copy text", function () {
      var txt = String(bubble.textContent || "").trim();
      if (!txt) { showToast("Nothing to copy"); return; }
      showToast(copyText(txt) ? "Copied" : "Copy failed");
    }));
    if (opts.history && opts.msgIndex !== undefined && opts.msgIndex !== null) {
      if (role === "user") {
        row.appendChild(mk("Edit & resend", "Edit this message and resend (drops later messages)", function () {
          editAndResend(bubble, { sid: opts.sid || getSid(), msgIndex: opts.msgIndex });
        }));
        row.appendChild(mk("Fork before", "Fork session before this message", function () {
          forkSession(opts.sid || getSid(), Number(opts.msgIndex));
        }));
        if (opts.rewindTurn !== undefined && opts.rewindTurn !== null) {
          row.appendChild(mk("Rewind here", "Rewind session (messages + files) to before this turn", function () {
            rewindTo(opts.sid || getSid(), Number(opts.rewindTurn));
          }));
        }
      } else {
        row.appendChild(mk("Fork here", "Fork session up to this message", function () {
          forkSession(opts.sid || getSid(), Number(opts.msgIndex) + 1);
        }));
      }
    }
    if (role !== "user") {
      row.appendChild(mk("Retry", "Retry last prompt", function () {
        var txt = lastUserText();
        if (!txt) { showToast("No prompt to retry"); return; }
        send(txt, null, null, { preserveInput: true });
      }));
      row.appendChild(mk("Edit", "Edit last prompt", function () {
        var txt = lastUserText();
        if (!txt) { showToast("No prompt to edit"); return; }
        var inp = $("input");
        if (!inp) return;
        inp.value = txt;
        autoGrow();
        inp.focus();
        try { inp.setSelectionRange(txt.length, txt.length); } catch (e) {}
      }));
    }
    return row;
  }
  /* ATTACH_MEDIA_RENDER_V1 (2026-12-24): render uploaded images/audio/files in chat + history. */
  var _attachUrlCache = {};
  function _attachFetchUrl(path, cb) {
    try {
      if (!path) { cb(""); return; }
      if (_attachUrlCache[path]) { cb(_attachUrlCache[path]); return; }
      fetch("/download?path=" + encodeURIComponent(path), { headers: headers({}) }).then(function (r) {
        if (!r.ok) throw new Error("HTTP " + r.status);
        return r.blob();
      }).then(function (b) {
        var u = URL.createObjectURL(b);
        _attachUrlCache[path] = u;
        cb(u);
      }).catch(function () { cb(""); });
    } catch (e) { cb(""); }
  }
  function renderAttachmentInto(parent, f) {
    if (!parent || !f) return;
    var isImg = !!(f.is_image || /^image\//.test(String(f.mime || "")));
    var isAud = !!(f.is_audio || /^audio\//.test(String(f.mime || "")));
    if (isImg) {
      var img = el("img", "attachment-sent-img");
      img.alt = String(f.filename || "image");
      img.style.maxWidth = "220px"; img.style.maxHeight = "220px";
      img.style.minWidth = "48px"; img.style.minHeight = "48px";  /* IMG_MIN_THUMB_V1 */
      img.style.borderRadius = "6px"; img.style.display = "block"; img.style.marginTop = "6px";
      if (f.local_url) img.src = f.local_url;
      else if (f.path) _attachFetchUrl(f.path, function (u) { if (u) img.src = u; });
      parent.appendChild(img);
      if (f.filename) {
        var cap = el("div", "attachment-sent-name", "[img] " + String(f.filename));
        cap.style.fontSize = "11px"; cap.style.opacity = ".7"; parent.appendChild(cap);
      }
    } else if (isAud) {
      var holder = el("div", "attachment-sent-audio");
      if (f.local_url) holder.appendChild(createAudioPlayer(f.local_url));
      else if (f.path) _attachFetchUrl(f.path, function (u) { if (u) holder.appendChild(createAudioPlayer(u)); });
      if (f.filename) {
        var capA = el("div", "attachment-sent-name", "[audio] " + String(f.filename));
        capA.style.fontSize = "11px"; capA.style.opacity = ".7"; holder.appendChild(capA);
      }
      parent.appendChild(holder);
    } else {
      var chip = el("div", "attachment-sent-chip", "[file] " + String(f.filename || "file"));
      chip.style.cssText = "display:inline-block;margin-top:6px;margin-right:6px;padding:3px 8px;border-radius:999px;border:1px solid var(--c-line,#d0d7e2);font-size:12px;";
      parent.appendChild(chip);
    }
  }
  function addMessage(role, content, opts) {
    opts = opts || {};
    var wrap = el("div", "msg " + (role === "user" ? "user" : "bot"));
    try { wrap.dataset.ts = String(opts.ts || Date.now()); } catch (eDT) {}
    var head = el("div", "msg-head");
    head.appendChild(el("span", "msg-badge", role === "user" ? "ti" : "GAMA"));
    if (opts.model) head.appendChild(el("span", "msg-badge", String(opts.model)));
    if (opts.via) head.appendChild(el("span", "msg-badge", "via " + String(opts.via)));
    head.appendChild(el("span", "msg-time", fmtTime(opts.ts)));
    wrap.appendChild(head);
    var bubble = el("div", "bubble");
    if (role === "user" || opts.plain) {
      bubble.textContent = content === undefined || content === null ? "" : String(content);
      if (opts.files && Array.isArray(opts.files)) {
        opts.files.forEach(function (f) { try { renderAttachmentInto(bubble, f); } catch (eATR) {} });
      }
    } else {
      bubble.classList.add("md");
      bubble.appendChild(renderMarkdown(content === undefined || content === null ? "" : String(content)));
    }
    wrap.appendChild(bubble);
    try { wrap.appendChild(makeMsgActions(bubble, role, opts)); } catch (eAct0) {}
    if (opts.meta) wrap.appendChild(el("div", "meta", opts.meta));
    var box = $("log");
    if (box) { box.appendChild(wrap); if (_stick) stickJump(box); }  /* STICK_RESPECT_V1 */
    updateEmpty();
    return { wrap: wrap, bubble: bubble };
  }
  function sayUser(text, sidArg, filesArg) {
    var _sf = filesArg ? [].concat(filesArg) : [].concat(_attFiles(sidArg || getSid()));
    var m = addMessage("user", text, { ts: Date.now(), files: _sf });
    /* STICK_PAUSE_V1: if the user scrolled up and is viewing an older part of the conversation,
       the new message goes to the bottom of the list (nothing scrolls under them), and the response
       is attached right below it — no "GAMA is answering something else". */
    /* SENDMSG_NO_YANK_V1: addMessage already appended without scrolling when user is reading up */
    saveLog("user", text, sidArg);
  }
  function sayBot(text) { addMessage("bot", text, { ts: Date.now() }); saveLog("bot", text); }

  /* ---- safe markdown ---- */
  function safeUrl(u) {
    var s = String(u || "").trim();
    if (/^https?:\/\//i.test(s) || /^mailto:/i.test(s)) return s;
    return null;
  }
  function inlineInto(parent, text) {
    var buf = "", i = 0, n = text.length;
    function flush() { if (buf) { parent.appendChild(document.createTextNode(buf)); buf = ""; } }
    while (i < n) {
      var ch = text.charAt(i);
      if (ch === "`") {
        var end = text.indexOf("`", i + 1);
        if (end > i + 1) { flush(); parent.appendChild(el("code", null, text.slice(i + 1, end))); i = end + 1; continue; }
      }
      if (ch === "*" && text.charAt(i + 1) === "*") {
        var be = text.indexOf("**", i + 2);
        if (be > i + 2) {
          flush();
          var strong = el("strong");
          inlineInto(strong, text.slice(i + 2, be));
          parent.appendChild(strong); i = be + 2; continue;
        }
      }
      if (ch === "*" && !/[\s*]/.test(text.charAt(i + 1) || "")) {
        var ie = text.indexOf("*", i + 1);
        var _embody = ie > i + 1 ? text.slice(i + 1, ie) : "";
        if (ie > i + 1 && !/\s/.test(_embody.charAt(0)) && !/\s/.test(_embody.charAt(_embody.length - 1))
                && _embody.indexOf("*") < 0 && !/\s/.test(text.charAt(ie - 1))) {
          flush();
          var em = el("em");
          inlineInto(em, _embody);
          parent.appendChild(em); i = ie + 1; continue;
        }
      }
      if (ch === "_" && !/[A-Za-z0-9]/.test(text.charAt(i - 1) || "") && text.charAt(i + 1) && !/\s/.test(text.charAt(i + 1))) {
        var ue = text.indexOf("_", i + 1);
        if (ue > i + 1 && !/\s/.test(text.charAt(ue - 1)) && !/[A-Za-z0-9]/.test(text.charAt(ue + 1) || "")) {
          flush();
          var emu = el("em");
          inlineInto(emu, text.slice(i + 1, ue));
          parent.appendChild(emu); i = ue + 1; continue;
        }
      }
      if (ch === "[") {
        var close = text.indexOf("]", i + 1);
        if (close > i + 1 && text.charAt(close + 1) === "(") {
          var endp = -1, depth = 0;
          for (var _pi = close + 2; _pi < text.length; _pi++) {
            if (text.charAt(_pi) === "(") depth++;
            else if (text.charAt(_pi) === ")") {
              if (depth === 0) { endp = _pi; break; }
              depth--;
            }
          }
          if (endp > close + 2) {
            var href = safeUrl(text.slice(close + 2, endp));
            if (href) {
              flush();
              var a = el("a", null, text.slice(i + 1, close));
              a.href = href; a.target = "_blank"; a.rel = "noopener noreferrer";
              parent.appendChild(a); i = endp + 1; continue;
            }
          }
        }
      }
      buf += ch; i++;
    }
    flush();
  }
  function paragraphs(lines) {
    var out = [], cur = [];
    function flush() {
      if (!cur.length) return;
      var p = el("p");
      for (var k = 0; k < cur.length; k++) {
        if (k) p.appendChild(el("br"));
        inlineInto(p, cur[k]);
      }
      out.push(p); cur = [];
    }
    lines.forEach(function (line) {
      if (/^\s*$/.test(line)) flush();
      else cur.push(line.replace(/^\s+/, ""));
    });
    flush();
    return out;
  }
  function renderMarkdown(text) {
    var root = el("div", "md");
    var lines = String(text).replace(/\r\n?/g, "\n").split("\n");
    var i = 0, block = [];
    function flushBlock() {
      if (!block.length) return;
      paragraphs(block).forEach(function (p) { root.appendChild(p); });
      block = [];
    }
    while (i < lines.length) {
      var line = lines[i];
      var fence = /^\s*```([\w#+.-]*)\s*$/.exec(line);
      if (fence) {
        flushBlock();
        var lang = fence[1] || "text";
        var code = [];
        i++;
        while (i < lines.length && !/^\s*```\s*$/.test(lines[i])) { code.push(lines[i]); i++; }
        i++;
        root.appendChild(codeBlock(lang, code.join("\n")));
        continue;
      }
      var h = /^(#{1,6})\s+(.*)$/.exec(line);
      if (h) {
        flushBlock();
        var hd = el("h" + h[1].length);
        inlineInto(hd, h[2]);
        root.appendChild(hd); i++; continue;
      }
      /* MD_TABLE_V1: GFM tabele */
      if (line.indexOf("|") >= 0 && i + 1 < lines.length && /^\s*\|?\s*:?-{2,}/.test(lines[i + 1])) {
        flushBlock();
        function _cells(ln) {
          var t = String(ln).trim();
          if (t.charAt(0) === "|") t = t.slice(1);
          if (t.charAt(t.length - 1) === "|") t = t.slice(0, -1);
          return t.split("|").map(function (c) { return c.trim(); });
        }
        var heads = _cells(line);
        var tbl = el("table");
        var thead = el("thead"); var htr = el("tr");
        heads.forEach(function (c) { var th = el("th"); inlineInto(th, c); htr.appendChild(th); });
        thead.appendChild(htr); tbl.appendChild(thead);
        var tb = el("tbody");
        i += 2;
        while (i < lines.length && lines[i].indexOf("|") >= 0 && !/^\s*$/.test(lines[i])) {
          var cells = _cells(lines[i]);
          var tr = el("tr");
          for (var ci = 0; ci < Math.max(heads.length, cells.length); ci++) {
            var td = el("td"); inlineInto(td, cells[ci] || ""); tr.appendChild(td);
          }
          tb.appendChild(tr); i++;
        }
        tbl.appendChild(tb);
        var tblWrap = el("div", "md-table-wrap");
        tblWrap.appendChild(tbl);
        root.appendChild(tblWrap);
        continue;
      }
      if (/^\s*[-*+]\s+/.test(line)) {
        flushBlock();
        var ul = el("ul");
        while (i < lines.length && /^\s*[-*+]\s+/.test(lines[i])) {
          var li = el("li");
          inlineInto(li, lines[i].replace(/^\s*[-*+]\s+/, ""));
          ul.appendChild(li); i++;
        }
        root.appendChild(ul); continue;
      }
      if (/^\s*\d+[.)]\s+/.test(line)) {
        flushBlock();
        var ol = el("ol");
        while (i < lines.length && /^\s*\d+[.)]\s+/.test(lines[i])) {
          var li2 = el("li");
          inlineInto(li2, lines[i].replace(/^\s*\d+[.)]\s+/, ""));
          ol.appendChild(li2); i++;
        }
        root.appendChild(ol); continue;
      }
      if (/^\s*>\s?/.test(line)) {
        flushBlock();
        var bq = el("blockquote");
        inlineInto(bq, line.replace(/^\s*>\s?/, ""));
        root.appendChild(bq); i++; continue;
      }
      block.push(line); i++;
    }
    flushBlock();
    return root;
  }
  function _legacyCopy(t) {
    try {
      var ta = document.createElement("textarea");
      ta.value = t;
      ta.setAttribute("aria-hidden", "true");
      ta.style.position = "fixed"; ta.style.opacity = "0";
      document.body.appendChild(ta); ta.select();
      var ok = false;
      try { ok = document.execCommand("copy"); } catch (e3) { ok = false; }
      document.body.removeChild(ta);
      return ok;
    } catch (e2) { return false; }
  }
  function copyText(t) {
    try {
      if (navigator.clipboard && navigator.clipboard.writeText) {
        try {
          var pr = navigator.clipboard.writeText(String(t === undefined || t === null ? "" : t));
          if (pr && pr.catch) pr.catch(function () { _legacyCopy(t); });  /* COPY_CATCH_V1: no unhandled rejection */
          return true;
        } catch (e) {}
      }
    } catch (e0) {}
    return _legacyCopy(t);
  }
  /* SYNTAX_HL_V1: lightweight offline highlighter (no CDN, DOM text nodes -> no XSS) */
  var _HL_SETS = {
    python: "def class import from as return if elif else for while try except finally with lambda yield pass break continue raise in is not and or None True False async await global nonlocal assert del",
    js: "function const let var return if else for while do switch case break continue new class extends import export from default async await try catch finally throw typeof instanceof in of null undefined true false this super yield delete void",
    javascript: "function const let var return if else for while do switch case break continue new class extends import export from default async await try catch finally throw typeof instanceof in of null undefined true false this super yield delete void",
    typescript: "function const let var return if else for while do switch case break continue new class extends implements interface type enum import export from default async await try catch finally throw typeof keyof as null undefined true false this super public private protected readonly",
    ts: "function const let var return if else for while do switch case break continue new class extends implements interface type enum import export from default async await try catch finally throw typeof keyof as null undefined true false this super public private protected readonly",
    json: "true false null",
    bash: "if then else elif fi for while do done case esac function in export local readonly return exit set unset source alias",
    sh: "if then else elif fi for while do done case esac function in export local readonly return exit set unset source alias",
    html: "html head body script style div span a img title meta link button input form section header footer main",
    css: "important media keyframes import from to and not only",
  };
  function _hlLang(l) {
    var x = String(l || "").toLowerCase().trim().split(/\s+/)[0];
    if (x === "py") return "python";
    if (x === "javascript") return "js";
    if (x === "ts" || x === "tsx") return "typescript";
    if (x === "sh" || x === "shell") return "bash";
    if (_HL_SETS[x]) return x;
    return "";
  }
  function highlightCode(code, lang) {
    var frag = document.createDocumentFragment();
    var src = String(code === undefined || code === null ? "" : code);
    var l = _hlLang(lang);
    if (!l) { frag.appendChild(document.createTextNode(src)); return frag; }
    var kw = {};
    String(_HL_SETS[l] || _HL_SETS.js).split(/\s+/).forEach(function (w) { if (w) kw[w] = 1; });
    var rx = /("(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|`(?:\\.|[^`\\])*`|\/\/[^\n]*|#[^\n]*|\/\*[\s\S]*?\*\/|\b\d+(?:\.\d+)?\b|\b[A-Za-z_$][A-Za-z0-9_$]*\b|[+\-*\/%=<>!&|^~?:]+)/g;
    var last = 0, m;
    function addText(t) { if (t) frag.appendChild(document.createTextNode(t)); }
    function addTok(t, cls) {
      if (!cls) { addText(t); return; }
      var sp = document.createElement("span");
      sp.className = cls;
      sp.textContent = t;
      frag.appendChild(sp);
    }
    while ((m = rx.exec(src)) !== null) {
      addText(src.slice(last, m.index));
      var tok = m[0], cls = "";
      if (tok.indexOf("//") === 0 || tok.charAt(0) === "#" || tok.indexOf("/*") === 0) cls = "tok-com";
      else if (tok.charAt(0) === '"' || tok.charAt(0) === "'" || tok.charAt(0) === "`") cls = "tok-str";
      else if (/^\d/.test(tok)) cls = "tok-num";
      else if (/^[A-Za-z_$]/.test(tok)) {
        if (kw[tok]) cls = "tok-kw";
        else {
          var rest = src.slice(rx.lastIndex);
          if (/^\s*\(/.test(rest)) cls = "tok-fn";
        }
      } else cls = "tok-op";
      addTok(tok, cls);
      last = rx.lastIndex;
    }
    addText(src.slice(last));
    return frag;
  }
  function codeBlock(lang, code) {
    var box = el("div", "codeblock");
    var head = el("div", "code-head");
    head.appendChild(el("span", "code-lang", lang || "text"));
    var b = el("button", "code-copy", "Copy");
    b.type = "button";
    b.onclick = function () {
      var ok = copyText(code);
      b.textContent = ok ? "Copied" : "Copy";
      try { showToast(ok ? "Code copied" : "Copy failed"); } catch (e) {}
      setTimeout(function () { b.textContent = "Copy"; }, 1200);
    };
    head.appendChild(b);
    box.appendChild(head);
    var pre = el("pre");
    var codeEl = document.createElement("code");
    codeEl.appendChild(highlightCode(code, lang));
    pre.appendChild(codeEl);
    box.appendChild(pre);
    return box;
  }

  /* ---- output validation badge (feature-detect: only if backend returns it) ---- */
  function validationFlag(j) {
    function yes(v) {
      return v === true || v === "validated" || v === "syntax_ok" || v === "ok";
    }
    if (!j || typeof j !== "object") return false;
    if (yes(j.validated) || yes(j.syntax_ok) || yes(j.syntax)) return true;
    var v = j.validation;
    if (v && typeof v === "object" && (v.ok === true || v.valid === true || v.validated === true)) return true;
    if (yes(v)) return true;
    var traj = j.trajectory || j.tools;
    if (Array.isArray(traj)) {
      for (var i = 0; i < traj.length; i++) {
        var t = traj[i];
        if (t && (yes(t.validated) || yes(t.syntax_ok) || yes(t.syntax))) return true;
      }
    }
    return false;
  }
  function applyValidatedBadge(bubble, j) {
    try {
      if (!bubble || !validationFlag(j)) return;
      var heads = bubble.querySelectorAll(".codeblock .code-head");
      for (var i = 0; i < heads.length; i++) {
        if (heads[i].querySelector(".code-validated")) continue;
        var badge = el("span", "code-validated", "Validate");
        badge.title = "Syntax checked (validated)";
        var copy = heads[i].querySelector(".code-copy");
        if (copy) heads[i].insertBefore(badge, copy);
        else heads[i].appendChild(badge);
      }
    } catch (e) {}
  }

  /* ---- model picker ---- */
  var _models = [];
  function denySet(j) {
    var raw = j && (j.deny || j.denied || j.denylist);
    if (!raw) return null;
    var arr = Array.isArray(raw) ? raw : String(raw).split(",");
    var out = {};
    arr.forEach(function (x) {
      var s = String(x || "").trim().toLowerCase();
      if (s) out[s] = 1;
    });
    return out;
  }
  function healthyValue(v) {
    if (v === true || v === false || v === null) return v;
    return undefined;
  }
  function modelList(j) {
    if (!j) return [];
    var arr = Array.isArray(j) ? j : (Array.isArray(j.data) ? j.data :
      (Array.isArray(j.models) ? j.models : []));
    var deny = denySet(j);
    var out = arr.filter(function (m) {
      if (!m || !m.id) return false;
      if (deny && deny[String(m.id).trim().toLowerCase()]) return false;
      return true;
    }).map(function (m) {
      return {
        id: String(m.id),
        provider: String(m.provider || m.owner || m.engine || "other"),
        context: (m.context !== undefined && m.context !== null) ? m.context :
          (m.context_length !== undefined ? m.context_length : m.ctx),
        reasoning: !!(m.reasoning || m.reasoning_effort || m.supports_reasoning),
        reasoningLevels: Array.isArray(m.reasoning_effort) ? m.reasoning_effort.map(String) :
                         (Array.isArray(m.reasoning) ? m.reasoning.map(String) : null),
        healthy: healthyValue(m.healthy)
      };
    });
    /* BYOK release: model list comes from server/provider; no synthetic models. */
    out.sort(function (a, b) {
      // DEEPSEEK_FIRST_V1 (2026-11-14): DeepSeek (Pro/4.1) uvijek na vrhu liste
      function rank(m) {
        var t = (m.id + " " + m.provider).toLowerCase();
        if (t.indexOf("deepseek") < 0) return 9;
        var r = 0;
        if (t.indexOf("pro") >= 0) r -= 2;
        if (t.indexOf("4.1") >= 0 || t.indexOf("v4") >= 0) r -= 2;
        if (t.indexOf("flash") >= 0) r += 1;
        return r;
      }
      var ra = rank(a), rb = rank(b);
      if (ra !== rb) return ra - rb;
      return String(a.id).localeCompare(String(b.id));
    });
    return out;
  }
  function healthState(m) {
    if (!m) return undefined;
    if (m.healthy === false) return "down";
    if (m.healthy === true) return "up";
    if (m.healthy === null) return "unknown";
    return undefined;
  }
  function ctxLabel(v) {
    if (v === undefined || v === null || v === "") return "";
    var n = Number(v);
    if (!isNaN(n) && n > 0) {
      if (n >= 1000000) return Math.round(n / 1000000) + "M ctx";
      if (n >= 1000) return Math.round(n / 1000) + "k ctx";
      return n + " ctx";
    }
    return String(v) + " ctx";
  }
  function modelOption(m) {
    var st = healthState(m);
    var prefix = st === "up" ? "● " : (st === "down" ? "○ " : (st === "unknown" ? "◌ " : ""));
    var bits = [m.id];
    var c = ctxLabel(m.context);
    if (c) bits.push(c);
    if (m.reasoning) bits.push("[reasoning]");
    var o = el("option", null, prefix + bits.join(" · "));
    o.value = m.id;
    if (st) o.setAttribute("data-health", st);
    if (st === "down") {
      o.disabled = true;
      o.title = "nedostupan";
      if (o.setAttribute) o.setAttribute("title", "nedostupan");
    }
    return o;
  }
  function renderModels(q) {
    var sel = $("model"), wrap = $("modelWrap");
    if (!sel) return;
    var _prevVal = String(sel.value || "");
    q = String(q || "").trim().toLowerCase();
    var visible = _models.filter(function (m) {
      if (!q) return true;
      return (m.id + " " + m.provider).toLowerCase().indexOf(q) >= 0;
    });
    sel.textContent = "";
    if (!_models.length) { if (wrap) wrap.style.display = "none"; return; }
    if (wrap) wrap.style.display = "";
    var def = el("option", null, "auto (default)");
    def.value = "";
    sel.appendChild(def);
    var groups = [], byName = {};
    // DEEPSEEK_FIRST_V1: grupa "deepseek" ide prva
    visible = visible.slice().sort(function (a, b) {
      var da = (a.provider || "").toLowerCase().indexOf("deepseek") >= 0 ? 0 : 1;
      var db = (b.provider || "").toLowerCase().indexOf("deepseek") >= 0 ? 0 : 1;
      return da - db;
    });
    visible.forEach(function (m) {
      // DEEPSEEK_FIRST_V1: svi DeepSeek modeli u jednu grupu na vrhu
      var key = (String(m.id).toLowerCase().indexOf("deepseek") >= 0) ? "deepseek" : (m.provider || "other");
      if (!byName[key]) { byName[key] = []; groups.push(key); }
      byName[key].push(m);
    });
    groups.sort(function (a, b) {
      if (a === "deepseek" && b !== "deepseek") return -1;
      if (b === "deepseek" && a !== "deepseek") return 1;
      return String(a).localeCompare(String(b));
    }).forEach(function (key) {
      var g = el("optgroup");
      g.label = key;
      byName[key].forEach(function (m) { g.appendChild(modelOption(m)); });
      sel.appendChild(g);
    });
    if (!visible.length && _models.length && wrap) {
      var none = el("option", null, "no results");
      none.value = "";
      sel.appendChild(none);
    }
    try {  // DS_V41_LABEL: lijep label za default model
      for (var _i = 0; _i < sel.options.length; _i++) {
        if (sel.options[_i].value === "deepseek-flash") sel.options[_i].textContent = "DeepSeek V4.1 Flash";
        if (sel.options[_i].value === "deepseek-v4-pro") sel.options[_i].textContent = "DeepSeek V4 Pro";
      }
    } catch (e) {}
    try {
      var _hasPrev = Array.prototype.some.call(sel.options, function (o) { return o.value === _prevVal && !o.disabled; });
      sel.value = _hasPrev ? _prevVal : "";
    } catch (e2) {}
    updateModelChip();
  }
  function modelById(id) {
    id = String(id || "");
    for (var i = 0; i < _models.length; i++) {
      if (_models[i].id === id) return _models[i];
    }
    return null;
  }
  function healthList(j) {
    if (!j) return [];
    if (Array.isArray(j)) return j;
    if (Array.isArray(j.models)) return j.models;
    if (Array.isArray(j.data)) return j.data;
    return [];
  }
  function applyHealth(list) {
    var changed = 0;
    list.forEach(function (h) {
      if (!h || !h.id) return;
      var rec = modelById(h.id);
      if (!rec) return;
      var v = healthyValue(h.healthy);
      if (v === undefined && h.status !== undefined) {
        var hs = String(h.status).toLowerCase();
        v = (hs === "ok" || hs === "up" || hs === "healthy" || hs === "true") ? true :
            ((hs === "error" || hs === "down" || hs === "fail" || hs === "false") ? false : null);
      }
      if (v === undefined && h.ok !== undefined) v = (h.ok === true ? true : (h.ok === false ? false : null));
      if (v === undefined) return;
      if (rec.healthy !== v) { rec.healthy = v; changed++; }
    });
    return changed;
  }
  function refreshModelHealth() {
    return fetchJSON("/models/health?limit=30", { timeout: 5000 }).then(function (j) {
      var list = healthList(j);
      if (!list.length) return;
      if (applyHealth(list) > 0) {
        var q = "";
        try { q = $("modelSearch").value || ""; } catch (e) {}
        renderModels(q);
      }
    }).catch(function () { /* /models/health is optional: older server doesn't have it */ });
  }
  function loadModels() {
    function done() {
      refreshModelHealth();
      try {  // MODEL_RESTORE_V1: restore saved model via value + label (not fake text)
        var _s = $("model");
        if (_s) {
          var _saved = localStorage.getItem(MODEL_LAST_KEY) || localStorage.getItem("gama_model") || "";
          var _has = Array.prototype.some.call(_s.options, function (o) { return o.value === _saved && !o.disabled; });
          _s.value = _has ? _saved : (Array.prototype.some.call(_s.options, function (o) { return o.value === "auto"; }) ? "auto" : (_s.options[0] ? _s.options[0].value : ""));
          syncModelPillLabel(); updateModelChip();
        }
      } catch (e) {}
    }
    return fetchJSON("/models/rich").then(function (j) {
      _models = modelList(j);
      if (!_models.length) throw new Error("rich empty");
      renderModels("");
      done();
    }).catch(function () {
      return fetchJSON("/models").then(function (j) {
        _models = modelList(j);
        renderModels("");
        done();
      }).catch(function () {
        return fetchJSON("/v1/models").then(function (j) {
          _models = modelList(j);
          renderModels("");
          done();
        }).catch(function () {
          var wrap = $("modelWrap");
          if (wrap) wrap.style.display = "none";
        });
      });
    });
  }
  function modelValue() {
    try { return ($("model").value || "").trim(); } catch (e) { return ""; }
  }
  function updateModelChip() {
    var id = modelValue();
    var rec = modelById(id);
    var st = healthState(rec);
    var dot = st === "up" ? "● " : (st === "down" ? "○ " : (st === "unknown" ? "◌ " : ""));
    var label = dot + (id || "auto");
    try {
      var chip = $("modelChip");
      if (chip) {
        chip.textContent = label;
        if (st) chip.setAttribute("data-health", st);
        else chip.removeAttribute("data-health");
        chip.title = st === "down" ? "nedostupan" : "Active model";
      }
      var sel = $("model");
      if (sel) {
        if (st) sel.setAttribute("data-health", st);
        else sel.removeAttribute("data-health");
      }
    } catch (e) {}
    slSet("slModel", "model: " + (id || "auto"));
  }

  /* ---- sessions ---- */
  var _remoteSessions = [], _sessionsLoading = false, _searchHits = [], _ssTimer = null, _ssSeq = 0, _sessionsDirty = false;
  var _sessionFilter = "all";
  function loadSids() {
    try {
      var a = JSON.parse(localStorage.getItem(SIDS_KEY) || "[]");
      return Array.isArray(a) ? a : [];
    } catch (e) { return []; }
  }
  function saveSids(list) {
    try { localStorage.setItem(SIDS_KEY, JSON.stringify(list.slice(0, SIDS_MAX))); } catch (e) {}
  }
  function loadPins() {
    try {
      var p = JSON.parse(localStorage.getItem(PIN_KEY) || "{}");
      return p && typeof p === "object" ? p : {};
    } catch (e) { return {}; }
  }
  function savePins(p) {
    try { localStorage.setItem(PIN_KEY, JSON.stringify(p || {})); } catch (e) {}
  }
  function touchSid(preview) {
    var sid = getSid(), now = Date.now(), list = loadSids(), rec = null;
    for (var i = 0; i < list.length; i++) {
      if (list[i] && list[i].sid === sid) { rec = list[i]; break; }
    }
    if (!rec) { rec = { sid: sid, ts: now, preview: "" }; list.push(rec); }
    rec.ts = now;
    if (preview !== undefined && preview !== null) rec.preview = String(preview).slice(0, 90);
    list.sort(function (a, b) { return ((b && b.ts) || 0) - ((a && a.ts) || 0); });
    saveSids(list);
    renderSessionList();
    syncSessionSelect();
  }
  function mergedSessions() {
    var map = {}, order = [];
    function put(rec) {
      if (!rec || !rec.sid) return;
      var sid = String(rec.sid);
      if (!map[sid]) { map[sid] = { sid: sid, ts: 0, n: 0, name: "", title: "", preview: "", last: "" }; order.push(sid); }
      var cur = map[sid];
      if (rec.ts && Number(rec.ts) > (cur.ts || 0)) cur.ts = Number(rec.ts);
      if (rec.n !== undefined && rec.n !== null) cur.n = Number(rec.n) || cur.n;
      if (rec.name) cur.name = String(rec.name);
      if (rec.title) cur.title = String(rec.title);
      if (rec.last) cur.last = String(rec.last);
      if (rec.preview) cur.preview = String(rec.preview);
    }
    loadSids().forEach(put);
    _remoteSessions.forEach(put);
    _searchHits.forEach(put);
    var sid = getSid();
    if (!map[sid]) { put({ sid: sid, ts: Date.now() }); }
    var arr = order.map(function (s) { return map[s]; });
    var pins = loadPins();
    arr.sort(function (a, b) {
      var pa = pins[a.sid] ? 1 : 0, pb = pins[b.sid] ? 1 : 0;
      if (pa !== pb) return pb - pa;
      return (b.ts || 0) - (a.ts || 0);
    });
    return arr;
  }
  function sessionTitle(r) {
    return r.name || r.title || r.preview || r.last || "New session";
  }

  /* ---- SESSION_TABS_V1 / EMPTY_STATE_V1 (2026-11-14) ---- */
  function loadTabs() {
    var raw = [];
    try { raw = JSON.parse(localStorage.getItem(TABS_KEY) || "[]"); } catch (e) { raw = []; }
    if (!Array.isArray(raw)) raw = [];
    var out = [], seen = {};
    raw.forEach(function (v) {
      var sid = String(v || "");
      if (!sid || seen[sid]) return;
      seen[sid] = 1;
      out.push(sid);
    });
    return out.slice(0, TABS_MAX);
  }
  function saveTabs(list) {
    var out = [], seen = {};
    (list || []).forEach(function (v) {
      var sid = String(v || "");
      if (!sid || seen[sid]) return;
      seen[sid] = 1;
      out.push(sid);
    });
    if (out.length > TABS_MAX) out = out.slice(0, TABS_MAX);
    try { localStorage.setItem(TABS_KEY, JSON.stringify(out)); } catch (e) {}
    try { _tabsSyncDebounced(); } catch (eTS0) {}
    return out;
  }
  var _tabsSyncT = null, _tabsSyncReady = false, _tabsDirty = false;
  function _tabsMarkReady() {
    _tabsSyncReady = true;
    if (_tabsDirty) { _tabsDirty = false; _tabsSyncDebounced(); }
  }
  function _tabsSyncDebounced() {
    if (!_tabsSyncReady) { _tabsDirty = true; return; }  /* TAB_SYNC_DIRTY_V1 */
    if (_tabsSyncT) return;
    _tabsSyncT = setTimeout(function () {
      _tabsSyncT = null;
      _tabsDirty = false;
      try {
        if (!token()) return;
        var _tl = loadTabs();
        var _ta = (_tl.indexOf(getSid()) !== -1) ? getSid() : (_tl[0] || "");
        fetchJSON("/ui/tabs", { method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ tabs: _tl, active: _ta }), timeout: 5000 }).catch(function () {});
      } catch (eTS1) {}
    }, 500);
  }
  var _hadLocalTabs = null;
  function _tabsSyncFromServer() {
    try {
      if (!token()) {
        /* TAB_SYNC_WAIT_AUTH_V1: autoDeviceAuth runs async at init */
        try {
          if (_authGate && _authGate.then) {
            _authGate.then(function () {
              if (token()) _tabsSyncFromServer();
              else _tabsMarkReady();
            }, function () { _tabsMarkReady(); });
            return;
          }
        } catch (eTG) {}
        _tabsMarkReady(); return;
      }
      if (_hadLocalTabs && localStorage.getItem(TABS_KEY) && loadTabs().length) { _tabsMarkReady(); return; }
      fetchJSON("/ui/tabs", { timeout: 5000 }).then(function (j) {
        if (!j || !j.ok || !Array.isArray(j.tabs) || !j.tabs.length) { _tabsMarkReady(); return; }
        if (_hadLocalTabs && localStorage.getItem(TABS_KEY) && loadTabs().length) { _tabsMarkReady(); return; }
        _tabsMarkReady();
        /* keep ?sid= deep link precedence */
        var _usid = _bootUrlSid || "";
        var _tabs = j.tabs.filter(function (x) { return /^[A-Za-z0-9._:-]{4,160}$/.test(String(x)); }).slice(0, 20);
        if (_usid && _tabs.indexOf(_usid) === -1) _tabs.push(_usid);
        var _act = _usid || _hadLocalSid || String(j.active || "");  /* preserve explicit local sid */
        if (_hadLocalSid && _tabs.indexOf(_hadLocalSid) === -1) _tabs.push(_hadLocalSid);
        if (_tabs.indexOf(_act) === -1) _act = _tabs[_tabs.length - 1] || "";
        if (_act) setSid(_act);
        saveTabs(_tabs);
        if (_act) {
          ensureTab(_act);
          renderSessionTabs();
          try { refreshCurrentSession(); } catch (eTS2) {}
        }
      }).catch(function () { _tabsMarkReady(); });
    } catch (eTS3) {}
  }
  function tabTitleFor(sid) {
    if (String(sid || "").startsWith("sub-")) {
      var sm = _subTabGet(sid);
      var _st = "sub " + (sm.role || "agent");
      if (sm.model) _st += " · " + _shortModelName(sm.model);
      if (sm.description) _st += " · " + String(sm.description).slice(0, 34);
      return _st;
    }
    for (var i = 0; i < _remoteSessions.length; i++) {
      var r = _remoteSessions[i];
      if (r && r.sid === sid && (r.name || r.title)) return String(r.name || r.title);
    }
    var all = loadLog();
    for (var j = 0; j < all.length; j++) {
      var m = all[j];
      if (m && m.sid === sid && m.role === "user" && m.text) return String(m.text).slice(0, 40);
    }
    var sids = loadSids();
    for (var k = 0; k < sids.length; k++) {
      if (sids[k] && sids[k].sid === sid && sids[k].preview) return String(sids[k].preview);
    }
    return "New session";
  }
  var _closedTabs = [];  /* TAB_REOPEN_V1 */
  function ensureTab(sid) {
    sid = String(sid || getSid());
    var list = loadTabs(), _active = getSid();
    if (list.indexOf(sid) === -1) {
      list.push(sid);
      while (list.length > TABS_MAX) {
        var _evIdx = -1;
        for (var _ei = 0; _ei < list.length; _ei++) {
          var _c = list[_ei];
          if (_c !== sid && _c !== _active && String(_c).startsWith("sub-")) { _evIdx = _ei; break; }
        }
        if (_evIdx < 0) {
          for (var _ej = 0; _ej < list.length; _ej++) {
            if (list[_ej] !== sid && list[_ej] !== _active) { _evIdx = _ej; break; }
          }
        }
        if (_evIdx < 0) break;  /* never evict the active tab */
        _closedTabs.push(list.splice(_evIdx, 1)[0]);
        if (_closedTabs.length > 20) _closedTabs.shift();
      }
      saveTabs(list);
      renderSessionTabs();
    }
    return list;
  }
  function reopenClosedTab() {
    while (_closedTabs.length) {
      var s = _closedTabs.pop();
      if (loadTabs().indexOf(s) === -1) { ensureTab(s); openTabSession(s); return true; }
    }
    return false;
  }
  function renderSessionTabs() {
    var list = $("sessionTabsList");
    if (!list) return;
    var tabs = loadTabs();
    try { var _tb = document.querySelector(".topbar"); if (_tb) _tb.classList.toggle("many-tabs", tabs.length >= 4); } catch (eMT) {}
    var active = getSid();
    try {
      var multi = tabs.length > 1;
      ["tabPrev", "tabNext"].forEach(function (id) {
        var b = $(id);
        if (b) { if (multi) b.removeAttribute("hidden"); else b.setAttribute("hidden", "hidden"); }
      });
    } catch (eNav) {}
    if (!tabs.length) { ensureTab(active); return; }
    if (tabs.indexOf(active) === -1) { ensureTab(active); tabs = loadTabs(); }
    try {
      var _pins0 = loadPins();
      tabs = tabs.slice().sort(function (a, b) {  /* PINNED_TABS_FIRST_V1 */
        return ((_pins0[b] ? 1 : 0) - (_pins0[a] ? 1 : 0));
      });
    } catch (ePT0) {}
    var tpl = $("sessionTabTpl");
    var tplNode = null;
    try { if (tpl && tpl.content && tpl.content.firstElementChild) tplNode = tpl.content.firstElementChild; } catch (e) {}
    list.textContent = "";
    tabs.forEach(function (sid) {
      var node = null;
      if (tplNode) {
        try { node = tplNode.cloneNode(true); } catch (e) { node = null; }
      }
      if (!node) {
        node = el("button", "session-tab");
        node.type = "button";
        node.appendChild(el("span", "st-title"));
        node.appendChild(el("span", "st-close", "×"));
      }
      var isActive = sid === active;
      node.classList.toggle("active", isActive);
      node.setAttribute("role", "tab");
      node.setAttribute("aria-selected", isActive ? "true" : "false");
      node.setAttribute("data-sid", sid);
      if (String(sid).startsWith("sub-")) {
        var _sm = _subTabGet(sid);
        node.classList.add("sub-tab", "sub-" + String(_sm.status || "running"));
      }
      node.title = sid;
      var title = node.querySelector(".st-title");
      var _ttl = tabTitleFor(sid);
      var _pins = loadPins();
      if (_pins[sid]) { node.classList.add("pinned-tab"); _ttl = "📌 " + _ttl; }
      if (title) { title.textContent = _ttl; title.title = _ttl; }
      if (title) title.ondblclick = function (ev) { if (ev) { ev.preventDefault(); ev.stopPropagation(); } togglePin(sid); renderSessionTabs(); };
      try {
        var _tst = _sess(sid);
        if (_tst.sending || _tst.remoteActive) node.classList.add("tab-running");
      } catch (eTBS) {}
      node.title = _ttl + " · " + sid;
      node.onclick = function (ev) {
        if (ev) ev.preventDefault();
        openTabSession(sid);
      };
      var close = node.querySelector(".st-close");
      if (close) {
        close.setAttribute("role", "button");
        close.setAttribute("tabindex", "0");
        close.setAttribute("aria-label", "Close tab");
        close.title = "Close tab";
        close.onkeydown = function (ev) {
          if (ev && (ev.key === "Enter" || ev.key === " ")) { ev.preventDefault(); ev.stopPropagation(); removeTab(sid); }
        };
        close.onclick = function (ev) {
          if (ev) { ev.preventDefault(); ev.stopPropagation(); }
          removeTab(sid);
          return false;
        };
      }
      list.appendChild(node);
    });
    _scrollActiveTabIntoView();
    try { setTimeout(_scrollActiveTabIntoView, 0); } catch (eSTA) {}
  }
  function _scrollActiveTabIntoView() {
    try {
      var list = $("sessionTabsList");
      if (!list) return;
      var act = list.querySelector(".session-tab.active");
      if (!act) return;
      var lr = list.getBoundingClientRect(), ar = act.getBoundingClientRect();
      if (!lr.width || !ar.width) return;
      if (ar.left < lr.left - 1 || ar.right > lr.right + 1) {
        var delta = (ar.left - lr.left) - Math.max(0, (list.clientWidth - ar.width) / 2);
        list.scrollLeft = Math.max(0, list.scrollLeft + delta);
      }
    } catch (eSCA) {}
  }
  var _sessionOpenSeq = 0;
  function switchRelativeTab(dir) {
    var tabs = loadTabs();
    if (!tabs.length) return;
    var cur = getSid(), idx = tabs.indexOf(cur);
    if (idx < 0) idx = 0;
    var next = tabs[(idx + (dir < 0 ? -1 : 1) + tabs.length) % tabs.length];
    if (next && next !== cur) openTabSession(next);
  }
  function openTabSession(sid) {
    if (!sid) return;
    ensureTab(sid);
    openSession(sid);
    renderSessionTabs();
    renderRecentSessions();
    try {
      var tabs = loadTabs(), cur = getSid();
      Array.prototype.forEach.call(document.querySelectorAll(".session-tab"), function (n) {
        if (n && n.getAttribute("data-sid") === cur && n.scrollIntoView) {
          try { n.scrollIntoView({ inline: "nearest", block: "nearest" }); } catch (e1) {}
        }
      });
    } catch (e) {}
  }
  function removeTab(sid) {
    sid = String(sid || "");
    var tabs = loadTabs(), idx = tabs.indexOf(sid);
    if (idx === -1) { renderSessionTabs(); return; }
    var wasActive = (sid === getSid());
    _closedTabs.push(tabs.splice(idx, 1)[0]);
    if (_closedTabs.length > 20) _closedTabs.shift();
    saveTabs(tabs);
    if (wasActive) {
      if (tabs.length) openTabSession(tabs[Math.min(idx, tabs.length - 1)]);
      else newSessionTab();
    } else {
      renderSessionTabs();
    }
    renderRecentSessions();
  }
  function _newBlankTab() {
    try { hideMenu(); } catch (eHM0) {}
    try { saveInputDraft(getSid()); } catch (eD0) {}
    var s = newSid();
    setSid(s);
    try { _renderSubBanner(); } catch (eBlankSub) {}
    ensureTab(s);
    _sessionOpenSeq++;
    try { _stashEphemeral($("log")); } catch (eStB) {}
    if ($("log")) { $("log").textContent = ""; try { $("log")._histSig = ""; $("log")._histSid = ""; } catch (eHSg) {} }
    if ($("input")) $("input").value = "";
    try { renderAttachments(); } catch (eRAtB) {}  /* NEW_TAB_CLEAR_ATTACH_V1 */
    saveInputDraft(s);
    renderTodo(null);
    touchSid("");
    closeSidebar();
    updateEmpty();
    renderSessionTabs();
    renderRecentSessions();
    try { syncComposerState(); stickForce(); } catch (eSC0) {}
    try { var inp = $("input"); if (inp) inp.focus(); } catch (e) {}
  }
  /* NEW_SESSION_BLANK_V1: + New session / + tab ALWAYS creates a fresh empty conversation.
     (Use the explicit Fork action to copy the current conversation into a new session.) */
  function newSessionTab() {
    _newBlankTab();
    try { if (_sessionTreeOpen) setTimeout(loadSessionTree, 400); } catch (eSTN) {}
  }

  function renderRecentSessions() {
    var box = $("recentSessions");
    if (!box) return;
    var cur = getSid();
    var list = mergedSessions().filter(function (r) { return r.sid !== cur; }).slice(0, 6);
    box.textContent = "";
    if (!list.length) { box.hidden = true; return; }
    box.hidden = false;
    list.forEach(function (r) {
      var row = el("button", "rs-item");
      row.type = "button";
      row.setAttribute("data-sid", r.sid);
      row.appendChild(el("span", "rs-title", sessionTitle(r)));
      row.appendChild(el("span", "rs-date", r.ts ? fmtDate(r.ts) : ""));
      row.onclick = function (ev) {
        if (ev) ev.preventDefault();
        openTabSession(r.sid);
      };
      box.appendChild(row);
    });
  }

  function renderSessionList() {
    var box = $("sessionList"), count = $("sessionCount");
    if (!box) return;
    var q = "";
    try { q = ($("sessionSearch").value || "").trim().toLowerCase(); } catch (e) {}
    var pins = loadPins();
    var cutoff = Date.now() - 7 * 24 * 3600 * 1000;
    var list = mergedSessions().filter(function (r) {
      if (_sessionFilter === "pinned" && !pins[r.sid]) return false;
      if (_sessionFilter === "recent" && !((r.ts || 0) >= cutoff)) return false;
      if (!q) return true;
      /* SEARCH_HITS_KEEP_V1: server search may match message bodies not present locally */
      for (var _hi = 0; _hi < _searchHits.length; _hi++) {
        if (_searchHits[_hi] && String(_searchHits[_hi].sid) === String(r.sid)) return true;
      }
      return (sessionTitle(r) + " " + r.sid + " " + r.last).toLowerCase().indexOf(q) >= 0;
    });
    var sk = $("sessionSkeleton");
    if (sk) sk.hidden = !(_sessionsLoading && !list.length);
    box.textContent = "";
    if (count) { count.textContent = String(list.length); count.hidden = !list.length; }
    if (!list.length) {
      var msg = q ? "No sessions to search."
        : (_sessionFilter === "pinned" ? "No pinned sessions."
        : (_sessionFilter === "recent" ? "No sessions in the last 7 days."
        : "No sessions — start a New chat."));
      box.appendChild(el("p", "hint", msg));
      return;
    }
    var active = getSid();
    list.forEach(function (r) {
      var row = el("div", "session-row" + (r.sid === active ? " active" : ""));
      row.setAttribute("role", "listitem");
      row.setAttribute("aria-selected", r.sid === active ? "true" : "false");
      var main = el("button", "session-main");
      main.type = "button";
      var trow = el("span", "session-title-row");
      var stateEl = agentBadge(r.sid);
      if (stateEl) trow.appendChild(stateEl);
      trow.appendChild(el("span", "session-title", sessionTitle(r)));
      var bits = [];
      if (r.n) bits.push(r.n + " msgs");
      if (r.ts) bits.push(relTime(r.ts));
      var meta = el("span", "session-meta", bits.join(" · ") || r.sid.slice(0, 12));
      main.appendChild(trow); main.appendChild(meta);
      main.onclick = function () { openSession(r.sid); };
      row.appendChild(main);
      var acts = el("div", "session-acts");
      if (loadPins()[r.sid]) {
        var pin = el("button", "session-pin", "★");
        pin.type = "button"; pin.title = "Unpin"; pin.setAttribute("aria-label", "Unpin session");
        pin.onclick = function (ev) { ev.stopPropagation(); togglePin(r.sid); };
        acts.appendChild(pin);
      } else {
        var pin2 = el("button", "session-pin", "☆");
        pin2.type = "button"; pin2.title = "Pin"; pin2.setAttribute("aria-label", "Pin session");
        pin2.onclick = function (ev) { ev.stopPropagation(); togglePin(r.sid); };
        acts.appendChild(pin2);
      }
      var rn = el("button", null, "✎");
      rn.type = "button"; rn.title = "Rename"; rn.setAttribute("aria-label", "Rename session");
      rn.onclick = function (ev) { ev.stopPropagation(); renameSession(r.sid); };
      acts.appendChild(rn);
      var del = el("button", null, "×");
      del.type = "button"; del.title = "Delete session"; del.setAttribute("aria-label", "Delete session");
      del.onclick = function (ev) { ev.stopPropagation(); removeSession(r.sid); };
      acts.appendChild(del);
      row.appendChild(acts);
      box.appendChild(row);
    });
  }
  /* SESSION_TREE_UI_V1: Branches view over GET /session/tree (nodes parent_sid / edges). */
  var _sessionTreeOpen = false;
  var _sessionTreeSeq = 0;
  var _SESSION_TREE_KEY = "gama_session_tree_open";
  var _SESSION_TREE_MAX_DEPTH = 32;
  function _sessionTreeSaveOpen() {
    try { localStorage.setItem(_SESSION_TREE_KEY, _sessionTreeOpen ? "1" : "0"); } catch (e) {}
  }
  function _sessionTreeLoadOpen() {
    try { return localStorage.getItem(_SESSION_TREE_KEY) === "1"; } catch (e) { return false; }
  }
  function _sessionTreeShort(sid) { return String(sid || "").slice(0, 12); }
  function _sessionTreeSetToggle(open) {
    var btn = $("sessionTreeToggle"), box = $("sessionTree");
    if (btn) {
      btn.setAttribute("aria-expanded", open ? "true" : "false");
      btn.title = open ? "Hide session branches" : "Show session branches";
    }
    if (box && !open) box.hidden = true;
  }
  function loadSessionTree() {
    var box = $("sessionTree");
    if (!_sessionTreeOpen || !box) return;
    var mySeq = ++_sessionTreeSeq;
    fetchJSON("/session/tree", { timeout: 8000 }).then(function (j) {
      if (mySeq !== _sessionTreeSeq) return;  /* SESSION_TREE_STALE_GUARD_V1 */
      if (!_sessionTreeOpen) return;
      if (!j || j.ok === false || !Array.isArray(j.nodes)) throw new Error("session/tree: bad payload");
      renderSessionTree(j);
    }).catch(function () {
      if (mySeq !== _sessionTreeSeq) return;
      var b2 = $("sessionTree");
      if (b2) { b2.textContent = ""; b2.hidden = true; }
      _sessionTreeOpen = false;
      _sessionTreeSaveOpen();
      _sessionTreeSetToggle(false);
    });
  }
  function renderSessionTree(data) {
    var box = $("sessionTree");
    if (!box) return;
    var nodesIn = (data && Array.isArray(data.nodes)) ? data.nodes : [];
    var byId = Object.create(null), order = [];  /* SESSION_TREE_PROTO_GUARD_V1 */
    nodesIn.forEach(function (n) {
      if (!n || n.sid === undefined || n.sid === null) return;
      var sid = String(n.sid);
      if (!sid || byId[sid]) return;
      byId[sid] = {
        sid: sid,
        parent_sid: (n.parent_sid !== undefined && n.parent_sid !== null) ? String(n.parent_sid) : "",
        ts: n.ts,
        title: (n.title !== undefined && n.title !== null) ? String(n.title) : ""
      };
      order.push(sid);
    });
    var edgeParent = Object.create(null);
    if (data && Array.isArray(data.edges)) {
      data.edges.forEach(function (e) {
        if (e && e.from !== undefined && e.from !== null && e.to !== undefined && e.to !== null) {
          edgeParent[String(e.to)] = String(e.from);
        }
      });
    }
    var children = Object.create(null);
    order.forEach(function (sid) {
      var p = byId[sid].parent_sid || edgeParent[sid] || "";
      if (!p || p === sid || !byId[p]) p = "";  /* orphan / missing parent -> root */
      byId[sid]._parent = p;
      if (p) {
        if (!children[p]) children[p] = [];
        children[p].push(sid);
      }
    });
    function _tsOf(sid) { return Number(byId[sid].ts) || 0; }
    Object.keys(children).forEach(function (k) {
      children[k] = children[k].slice().sort(function (a, b) {
        return (_tsOf(a) - _tsOf(b)) || (a < b ? -1 : (a > b ? 1 : 0));
      });
    });
    var roots = [], seenRoot = Object.create(null);
    function _addRoot(sid) {
      if (byId[sid] && !seenRoot[sid]) { seenRoot[sid] = 1; roots.push(sid); }
    }
    if (data && Array.isArray(data.roots)) {
      data.roots.forEach(function (r) { if (r !== undefined && r !== null) _addRoot(String(r)); });
    }
    order.forEach(function (sid) { if (!byId[sid]._parent) _addRoot(sid); });
    var active = getSid();
    var rendered = 0, visited = Object.create(null);
    box.textContent = "";
    function _makeRow(sid, depth) {
      var node = byId[sid];
      var row = el("div", "session-tree-row");
      row.setAttribute("role", "treeitem");
      row.setAttribute("data-sid", sid);
      row.setAttribute("data-depth", String(depth));
      row.setAttribute("aria-level", String(depth + 1));
      try { row.style.setProperty("--st-depth", String(depth)); } catch (eD) {}
      if (sid === active) {
        row.className += " active";
        row.setAttribute("aria-current", "true");
        row.setAttribute("aria-selected", "true");
      }
      var main = el("button", "session-tree-main");
      main.type = "button";
      main.title = node.title || sid;
      main.setAttribute("aria-label", "Open session " + (node.title || sid));
      if (sid === active) main.setAttribute("aria-current", "true");
      main.appendChild(el("span", "session-tree-title", node.title || _sessionTreeShort(sid)));
      var metaTxt = node.ts ? relTime(node.ts) : (node.title ? _sessionTreeShort(sid) : "");
      if (metaTxt) main.appendChild(el("span", "session-tree-meta", metaTxt));
      main.onclick = function (ev) {
        if (ev) { ev.preventDefault(); ev.stopPropagation(); }
        openSession(sid);
        try { closeSidebar(); } catch (eCS) {}
      };
      row.appendChild(main);
      var forkBtn = el("button", "session-tree-fork", "⑂");
      forkBtn.type = "button";
      forkBtn.title = "Fork session";
      forkBtn.setAttribute("aria-label", "Fork session");
      forkBtn.onclick = function (ev) {
        if (ev) { ev.preventDefault(); ev.stopPropagation(); }
        try { forkSession(sid); } catch (eF) {}
        try { setTimeout(loadSessionTree, 600); } catch (eFT) {}
      };
      row.appendChild(forkBtn);
      box.appendChild(row);
      rendered++;
    }
    function _walk(sid, depth, pathSeen) {
      if (!byId[sid] || visited[sid]) return;
      if (depth > _SESSION_TREE_MAX_DEPTH) return;  /* SESSION_TREE_CYCLE_GUARD_V1 */
      visited[sid] = 1;
      pathSeen[sid] = 1;
      _makeRow(sid, depth);
      var kids = children[sid] || [];
      for (var i = 0; i < kids.length; i++) {
        var c = kids[i];
        if (pathSeen[c] || visited[c]) continue;  /* cycle guard */
        _walk(c, depth + 1, pathSeen);
      }
      delete pathSeen[sid];
    }
    for (var ri = 0; ri < roots.length; ri++) _walk(roots[ri], 0, Object.create(null));
    for (var oi = 0; oi < order.length; oi++) if (!visited[order[oi]]) _walk(order[oi], 0, Object.create(null));
    if (!rendered) box.appendChild(el("p", "session-tree-empty", "No branches yet."));
    var cnt = $("sessionTreeCount");
    if (cnt) { cnt.textContent = String(rendered); cnt.hidden = !rendered; }
    box.hidden = !_sessionTreeOpen;
  }
  function syncSessionSelect() {
    var sel = $("sessions");
    if (!sel) return;
    var list = mergedSessions(), sid = getSid();
    sel.textContent = "";
    list.forEach(function (r) {
      var o = el("option", null, (sessionTitle(r) + " · " + r.sid).slice(0, 120));
      o.value = r.sid;
      sel.appendChild(o);
    });
    sel.value = sid;
  }

  /* ---- agents status (P0, feature-detect) ---- */
  function agentStateKind(v) {
    var s = String(v || "").toLowerCase();
    if (s === "working" || s === "running" || s === "busy") return "working";
    if (s === "blocked" || s === "approval" || s === "waiting" || s === "pending") return "blocked";
    return "idle";
  }
  function agentStateEmoji(kind) {  /* STATE_SYMBOLS_V1: no tofu emoji */
    if (kind === "working") return "●";
    if (kind === "blocked") return "◐";
    return "○";
  }
  function parseAgentStatus(j) {
    var arr = j && Array.isArray(j.agents) ? j.agents : null;
    if (!arr) return null;
    var out = [];
    arr.forEach(function (a) {
      if (!a || !a.sid) return;
      var kind = agentStateKind(a.state);
      out.push({
        sid: String(a.sid),
        state: kind,
        tool: a.tool ? String(a.tool) : "",
        last_ms: (a.last_ms === undefined || a.last_ms === null) ? null : Number(a.last_ms)
      });
    });
    return out;
  }
  function agentStatusMap(list) {
    var map = {};
    (list || []).forEach(function (a) { if (a && a.sid) map[a.sid] = a; });
    return map;
  }
  function agentTooltip(a) {
    var bits = [String(a.state)];
    if (a.tool) bits.push(a.tool);
    if (a.last_ms !== null && a.last_ms !== undefined && !isNaN(a.last_ms)) bits.push(a.last_ms + "ms");
    return bits.join(" · ");
  }
  function agentBadge(sid) {
    var a = _agentStatus[String(sid)];
    if (!a) return null;
    var b = el("span", "session-state", agentStateEmoji(a.state));
    b.setAttribute("data-state", a.state);
    b.setAttribute("aria-label", "agent: " + a.state);
    b.title = agentTooltip(a);
    return b;
  }
  function applyAgentStatus(list) {
    _agentStatus = agentStatusMap(list);
    var sig = "";
    try {
      sig = JSON.stringify((list || []).map(function (a) {
        return [a.sid, a.state, a.tool, a.last_ms];
      }));
    } catch (e) { sig = String(Date.now()); }
    if (sig !== _agentStatusSig) {
      _agentStatusSig = sig;
      renderSessionList();
    }
    var blocked = (list || []).filter(function (a) { return a.state === "blocked"; });
    try { document.body.classList.toggle("agent-blocked", blocked.length > 0); } catch (e) {}
    var b = $("approvalBanner");
    if (!b) return;
    try {  // APPROVAL_OWN_SID_V1: banner only for my session, not others'/stale
      blocked = blocked.filter(function (x) { return String(x.sid || "") === String(getSid()); });
    } catch (e) {}
    if (blocked.length) {
      var who = blocked[0];
      b.textContent = "Agent waiting for approval: " + who.sid.slice(0, 12) + (who.tool ? " · " + who.tool : "");
      b.hidden = false;
      b.setAttribute("data-blocked", "1");
    } else {
      b.hidden = true;
      b.removeAttribute("data-blocked");
    }
  }
  function refreshAgentStatus() {
    if (_agentsAvailable === false) return null;
    return fetchJSON("/agents/status", { timeout: 4000 }).then(function (j) {
      _agentsAvailable = true;
      applyAgentStatus(parseAgentStatus(j) || []);
    }).catch(function (e) {
      if (e && e.status === 404) {
        _agentsAvailable = false;
        applyAgentStatus([]);
      }
      /* endpoint is optional: all other errors are silently ignored */
    });
  }

  /* AGENTS_VIEW_V1 (22.12.2026): Antigravity-style roster — all sessions + live agent state. */
  var _avPoll = null;
  function _avEl(tag, cls, txt) {
    var n = document.createElement(tag);
    if (cls) n.className = cls;
    if (txt !== undefined && txt !== null) n.textContent = String(txt);
    return n;
  }
  function agentsModalOpen() { var m = $("agentsModal"); return !!(m && !m.hidden); }
  function _avTime(ts) {
    if (!ts) return "";
    var d = Math.max(0, Math.floor(Date.now() / 1000) - Number(ts));
    if (d < 60) return "now";
    if (d < 3600) return Math.floor(d / 60) + "m";
    if (d < 86400) return Math.floor(d / 3600) + "h";
    return Math.floor(d / 86400) + "d";
  }
  var _avFilter = "all", _avLastData = null, _avSeq = 0, _avStopping = {};
  function renderAgentsView(j, subs, jobs) {
    var body = $("agentsBody"); if (!body) return;
    _avLastData = { j: j, subs: subs, jobs: jobs };
    var rows = (j && Array.isArray(j.agents)) ? j.agents : [];
    var meta = $("agentsMeta");
    if (meta) {
      var c = (j && j.counts) || {};
      var srun = (subs && subs.running) || 0;
      meta.textContent = (rows.length || 0) + " shown · working " + (c.working || 0) + " · waiting " + (c.blocked || 0) + " · subagents " + srun + " running";
    }
    while (body.firstChild) body.removeChild(body.firstChild);
    var subList = [];
    if (subs) {
      var seen = {};
      (subs.background || []).forEach(function (b) { if (b && b.id) { seen[b.id] = true; subList.push(b); } });
      (subs.active || []).forEach(function (a) {
        if (!a) return;
        var k = a.sub_sid || a.id || "";
        if (!k) return;
        if (seen[k] || seen[a.bg_id]) return;
        seen[k] = true; subList.push(a);
      });
      subList.sort(function (x, y) { return (y.status === "running" ? 1 : 0) - (x.status === "running" ? 1 : 0) || (y.ts || 0) - (x.ts || 0); });
    }
    /* AGENTS_FILTERS_V1: filter chips + per-row summaries */
    try {
      var fbar = _avEl("div", "av-filters");
      fbar.style.cssText = "display:flex;gap:6px;flex-wrap:wrap;padding:4px 0 8px";
      [["all", "All"], ["working", "Working"], ["blocked", "Needs input"], ["done", "Done"], ["sub", "Subagents"]].forEach(function (fk) {
        var fb = _avEl("button", "btn av-filter" + (_avFilter === fk[0] ? " active" : ""), fk[1]);
        fb.type = "button";
        fb.setAttribute("data-av-filter", fk[0]);
        fb.style.cssText = _avFilter === fk[0] ? "font-weight:700;border-color:var(--acc2)" : "";
        fb.onclick = function () { _avFilter = fk[0]; if (_avLastData) renderAgentsView(_avLastData.j, _avLastData.subs, _avLastData.jobs); };
        fbar.appendChild(fb);
      });
      body.appendChild(fbar);
    } catch (eAF) {}
    var _jobs = (jobs && Array.isArray(jobs.jobs)) ? jobs.jobs : (jobs && jobs.job_id ? [jobs] : []);
    if (_jobs.length) {  /* BG_JOBS_ALWAYS_VISIBLE_V1 */
      body.appendChild(_avEl("div", "av-group", "Background jobs (" + _jobs.length + ")"));
      _jobs.slice(-30).reverse().forEach(function (jb) {
        var jid = String(jb.job_id || jb.job_id === 0 ? jb.job_id : "");
        var state = String(jb.state || "");
        var running = state === "running";
        var jrow = _avEl("div", "av-row " + (running ? "working" : "idle"));
        jrow.setAttribute("data-job-id", jid);
        var jm = _avEl("span", "av-main");
        jm.appendChild(_avEl("span", "av-title", "job " + jid.slice(0, 12) + " · " + (state || "?") + (jb.sid ? " · sid " + String(jb.sid).slice(0, 12) : "")));
        var jprev = _avEl("span", "av-prev", jb.say ? String(jb.say).slice(0, 160) : "");
        jm.appendChild(jprev);
        jrow.appendChild(jm);
        var openB = _avEl("button", "btn", "Open");
        openB.type = "button"; openB.style.marginLeft = "6px";
        openB.onclick = function () { closeAgentsModal(); if (jb.sid) { try { openSession(jb.sid); } catch (eJO) {} } };
        jrow.appendChild(openB);
        var peekB = _avEl("button", "btn", "Peek");
        peekB.type = "button"; peekB.style.marginLeft = "6px";
        peekB.onclick = function (ev) {
          ev.stopPropagation(); peekB.disabled = true;
          var _peekP = fetchJSON("/bgjobs?id=" + encodeURIComponent(jid), { timeout: 8000 });
          _peekP.then(function (d) {
            peekB.disabled = false;
            jprev.textContent = String((d && (d.say || d.err || d.state)) || "no result").slice(0, 400);
          }).catch(function () { peekB.disabled = false; });
        };
        jrow.appendChild(peekB);
        if (running) {
          var cj = _avEl("button", "btn", "Cancel");
          cj.type = "button"; cj.style.marginLeft = "6px";
          cj.onclick = function (ev) {
            ev.stopPropagation(); cj.disabled = true;
            fetchJSON("/job/" + encodeURIComponent(jid) + "/cancel", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}", timeout: 8000 }).then(function (rj) {
              if (typeof showToast === "function") showToast((rj && rj.ok) ? ("Job cancelled: " + jid.slice(0, 18)) : ("Cancel failed: " + String((rj && rj.err) || "error")));
              cj.disabled = false;
              loadAgentsView();
            }).catch(function () { cj.disabled = false; });
          };
          jrow.appendChild(cj);
        }
        body.appendChild(jrow);
      });
    }
    if (_avFilter === "all" || _avFilter === "sub") {
    if (subList.length) {
      body.appendChild(_avEl("div", "av-group", "Subagents (" + subList.length + ")"));
      subList.slice(0, 30).forEach(function (a) {
        var running = (a.status === "running");
        var wrap = _avEl("div", "av-row " + (running ? "working" : "idle"));
        wrap.setAttribute("role", "button");
        wrap.setAttribute("tabindex", "0");
        wrap.style.cursor = "pointer";
        wrap.style.textAlign = "left";
        wrap.setAttribute("data-sub-sid", String(a.sub_sid || a.id || ""));
        var main = _avEl("span", "av-main");
        main.appendChild(_avEl("span", "av-title", "sub " + String(a.role || a.agent || "general") + " · " + String(a.status || "") +
          (a.model ? " · " + _shortModelName(a.model) : "") + " ↗"));
        var _sidShort = String(a.id || a.sub_sid || "").slice(0, 16);
        main.appendChild(_avEl("span", "av-sub", _sidShort + (a.description ? " · " + a.description : "") + (a.task ? " · " + String(a.task).slice(0, 120) : "")));
        if (a.say) main.appendChild(_avEl("span", "av-prev", String(a.say).slice(0, 200)));
        wrap.appendChild(main);
        wrap.addEventListener("click", function (ev) {
          if (ev) ev.preventDefault();
          var ss = String(a.sub_sid || a.id || "");
          closeAgentsModal();
          if (ss) openSubagentTab(ss, { role: a.role || a.agent || "general", model: a.model || "",
            description: a.description || "", parent_sid: a.parent_sid || "", status: a.status || "done", task: a.task || "" });
        });
        if (running) {
          var cb = _avEl("button", "btn", "Stop");
          cb.type = "button"; cb.style.marginLeft = "8px";
          cb.setAttribute("data-cancel-sub", String(a.bg_id || a.id || a.sub_sid || ""));
          cb.addEventListener("click", function (ev) {
            ev.stopPropagation(); cb.disabled = true; cb.textContent = "Stopping…";
            var cid = String(a.bg_id || a.id || a.sub_sid || "");
            fetchJSON("/subagents/cancel", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ id: cid }), timeout: 8000 }).then(function () {
              if (typeof showToast === "function") showToast("Subagent stopped: " + cid.slice(0, 24));
              loadAgentsView();
            }).catch(function () { cb.disabled = false; cb.textContent = "Stop"; });
          });
          wrap.appendChild(cb);
        }
        body.appendChild(wrap);
      });
    }
    }
    if (!rows.length && !subList.length) { body.appendChild(_avEl("div", "av-empty", "No active sessions.")); return; }
    if (!rows.length || _avFilter === "sub") return;
    var groups = [["blocked", "Needs you"], ["working", "Working"], ["idle", "Recent"]];
    groups.forEach(function (g) {
      if (_avFilter === "sub") return;
      if (_avFilter === "working" && g[0] !== "working") return;
      if (_avFilter === "blocked" && g[0] !== "blocked") return;
      if (_avFilter === "done" && g[0] !== "idle") return;
      var list = rows.filter(function (a) { return agentStateKind(a && a.state) === g[0]; });
      if (!list.length) return;
      body.appendChild(_avEl("div", "av-group", g[1] + " (" + list.length + ")"));
      list.forEach(function (a) {
        var kind = agentStateKind(a && a.state);
        var b = _avEl("div", "av-row " + kind);
        b.setAttribute("role", "button");
        b.setAttribute("tabindex", "0");
        b.setAttribute("data-sid", String(a.sid || ""));
        b.setAttribute("aria-label", "Open session " + String((a && (a.name || a.title)) || a.sid || ""));
        /* AGENTS_VIEW_DETAILS_V1: rich title, live badge, path, stop button */
        var _avTt = "sid: " + String(a.sid || "");
        if (a.name || a.title) _avTt += " · " + String(a.name || a.title);
        if (a.last) _avTt += " · " + String(a.last).replace(/\s+/g, " ").slice(0, 300);
        if (a.path) _avTt += " · path: " + String(a.path);
        b.setAttribute("title", _avTt);
        var dot = _avEl("span", "av-dot"); b.appendChild(dot);
        var main = _avEl("span", "av-main");
        var title = String((a && (a.name || a.title)) || a.sid || "(untitled)");
        var titleRow = _avEl("span", "av-title-row");
        titleRow.appendChild(_avEl("span", "av-title", title));
        if (a.live === true) titleRow.appendChild(_avEl("span", "av-live-badge", "live"));
        main.appendChild(titleRow);
        var subBits = (String(a.sid || "") !== title) ? [String(a.sid || "").slice(0, 16)] : [];
        if (a.state) subBits.push(kind === "blocked" ? "waiting for approval" : kind === "working" ? "working" : "idle");
        if (a.tool) subBits.push(a.tool);
        var subLine = _avEl("span", "av-sub");
        subLine.appendChild(document.createTextNode(subBits.join(" · ")));
        if (a.path) {
          var _avP = String(a.path);
          var _avPShort = _avP.length > 60 ? ("…" + _avP.slice(-59)) : _avP;
          var _avPathEl = _avEl("span", "av-path", " · " + _avPShort);
          _avPathEl.setAttribute("title", _avP);
          subLine.appendChild(_avPathEl);
        }
        main.appendChild(subLine);
        if (a.last) main.appendChild(_avEl("span", "av-prev", String(a.last).replace(/\s+/g, " ")));
        b.appendChild(main);
        var metaTxt = _avTime(a.ts) + (a.n ? "\n" + a.n + " msgs" : "");
        if (a.last_ms && Number(a.last_ms) > 0) metaTxt += " · " + Number(a.last_ms) + "ms";
        var m = _avEl("span", "av-meta", metaTxt);
        b.appendChild(m);
        if (kind === "working" || kind === "blocked") {
          (function (aRow, sidStr) {
            var sb = _avEl("button", "btn av-stop-btn", "Stop");
            sb.type = "button";
            sb.setAttribute("data-stop-sid", sidStr);
            sb.setAttribute("aria-label", "Stop session " + sidStr);
            if (_avStopping[sidStr]) sb.disabled = true;
            sb.addEventListener("click", function (ev) {
              if (ev) { ev.stopPropagation(); ev.preventDefault(); }
              if (_avStopping[sidStr]) return;
              var _okC = true;
              try { _okC = window.confirm("Stop session " + sidStr + "?"); } catch (eSC) { _okC = true; }
              if (!_okC) return;
              _avStopping[sidStr] = true;
              sb.disabled = true;
              fetchJSON("/stop", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ sid: sidStr }),
                timeout: 8000
              }).then(function (rj) {
                delete _avStopping[sidStr];
                if (typeof showToast === "function") {
                  showToast((rj && rj.stopped) ? ("Stop requested: " + sidStr.slice(0, 18)) : "No active turn");
                }
                if (agentsModalOpen()) loadAgentsView();
              }).catch(function (e) {
                delete _avStopping[sidStr];
                if (typeof showToast === "function") {
                  showToast("Stop failed: " + ((e && e.body && e.body.err) || (e && e.message) || "error"));
                }
                sb.disabled = false;
                if (agentsModalOpen()) loadAgentsView();
              });
            });
            aRow.appendChild(sb);
          })(b, String(a.sid || ""));
        }
        b.addEventListener("click", function () {
          var sid = String(a.sid || "");
          closeAgentsModal();
          if (sid) { try { openSession(sid); } catch (e) {} }
        });
        body.appendChild(b);
      });
    });
  }
  function loadAgentsView() {
    if (!token()) return;
    var _seq = ++_avSeq;
    Promise.all([
      fetchJSON("/agents/view?limit=60", { timeout: 6000 }).catch(function () { return {}; }),
      fetchJSON("/subagents/status", { timeout: 5000 }).catch(function () { return {}; }),
      fetchJSON("/bgjobs", { timeout: 5000 }).catch(function () { return {}; })
    ]).then(function (res) {
      if (_seq !== _avSeq || !agentsModalOpen()) return;
      var j = res[0] || {}, subs = res[1] || {}, jobs = res[2] || {};
      if (j && j.ok === false && j.err) {
        var body = $("agentsBody");
        if (body) { while (body.firstChild) body.removeChild(body.firstChild); body.appendChild(_avEl("div", "av-empty", "Error: " + j.err)); }
        return;
      }
      var _avKey = "", _avCls = "";
      try {
        var _ae0 = document.activeElement;
        if (_ae0 && _ae0.getAttribute) {
          _avKey = _ae0.getAttribute("data-sid") || _ae0.getAttribute("data-sub-sid") || _ae0.getAttribute("data-job-id") || "";
          if (!_avKey && _ae0.getAttribute("data-stop-sid")) _avKey = "stop:" + _ae0.getAttribute("data-stop-sid");
          if (!_avKey && _ae0.classList && _ae0.classList.contains("av-filter")) { _avKey = "filter:" + (_ae0.getAttribute("data-av-filter") || ""); }
          if (!_avKey && _ae0.closest) {
            try {
              var _arow0 = _ae0.closest(".av-row");
              if (_arow0) _avKey = _arow0.getAttribute("data-sid") || _arow0.getAttribute("data-sub-sid") || _arow0.getAttribute("data-job-id") || "";
            } catch (eAFR) {}
          }
        }
      } catch (eAF0) {}
      renderAgentsView(j, subs, jobs);
      try {  /* AGENTS_FOCUS_KEEP_V1: 5s poll must not steal focus */
        if (_avKey) {
          var _sel = _avKey.indexOf("filter:") === 0
            ? '#agentsBody .av-filter[data-av-filter="' + _avKey.slice(7) + '"]'
            : (_avKey.indexOf("stop:") === 0
              ? '#agentsBody [data-stop-sid="' + _avKey.slice(5) + '"]'
              : '#agentsBody [data-sid="' + _avKey + '"], #agentsBody [data-sub-sid="' + _avKey + '"], #agentsBody [data-job-id="' + _avKey + '"]');
          var _ne = document.querySelector(_sel);
          if (!_ne && _avKey.indexOf("stop:") === 0) _ne = document.querySelector('#agentsBody [data-sid="' + _avKey.slice(5) + '"]');
          if (_ne) { try { _ne.focus({ preventScroll: true }); } catch (eAF1) { _ne.focus(); } }
        }
      } catch (eAF2) {}
    }).catch(function (e) {
      if (_seq !== _avSeq || !agentsModalOpen()) return;
      var body = $("agentsBody");
      if (body) { while (body.firstChild) body.removeChild(body.firstChild); body.appendChild(_avEl("div", "av-empty", "Failed to load agents.")); }
    });
  }
  function openAgentsModal() {
    var m = $("agentsModal"); if (!m) return;
    m.hidden = false;
    var btn = $("agentsBtn"); if (btn) btn.setAttribute("aria-expanded", "true");
    loadAgentsView();
    if (_avPoll) { try { clearInterval(_avPoll); } catch (e) {} }
    _avPoll = setInterval(function () { if (agentsModalOpen() && !document.hidden) loadAgentsView(); }, 5000);
    try { var c = $("agentsClose"); if (c) c.focus(); } catch (e2) {}
  }
  function closeAgentsModal() {
    var m = $("agentsModal"); if (!m) return;
    _avSeq++;
    m.hidden = true;
    var btn = $("agentsBtn"); if (btn) btn.setAttribute("aria-expanded", "false");
    if (_avPoll) { try { clearInterval(_avPoll); } catch (e) {} _avPoll = null; }
  }

  function loadSessions() {
    renderSessionList();
    syncSessionSelect();
    if (_sessionsLoading) { _sessionsDirty = true; return; }  /* SESSIONS_RELOAD_DIRTY_V1 */
    _sessionsLoading = true;
    renderSessionList();
    var _hideBench = true;
    try { _hideBench = localStorage.getItem("gama_hide_bench") !== "0"; } catch (e) {}
    fetchJSON("/sessions" + (_hideBench ? "?bench=0" : ""), { timeout: 6000 }).then(function (j) {
      var arr = j && Array.isArray(j.sessions) ? j.sessions : (Array.isArray(j) ? j : []);
      _remoteSessions = arr.filter(function (x) { return x && x.sid; }).map(function (x) {
        try { if (x.ts !== undefined && x.ts !== null && Number(x.ts) < 1e12) x.ts = Number(x.ts) * 1000; } catch (eTSn) {}
        return x;
      });  /* SESSION_TS_UNITS_V1 */
      _sessionsLoading = false;
      renderSessionList();
      syncSessionSelect();
      renderSessionTabs();
      renderRecentSessions();
      try { if (_sessionTreeOpen) loadSessionTree(); } catch (eSTL) {}
      if (_sessionsDirty) { _sessionsDirty = false; try { loadSessions(); } catch (eSD1) {} }
    }).catch(function () { _sessionsLoading = false; renderSessionList(); if (_sessionsDirty) { _sessionsDirty = false; try { loadSessions(); } catch (eSD2) {} } });
  }
  (function () {
    var _cb = document.getElementById("hideBench");
    if (!_cb) return;
    try { _cb.checked = localStorage.getItem("gama_hide_bench") !== "0"; } catch (e) {}
    _cb.addEventListener("change", function () {
      try { localStorage.setItem("gama_hide_bench", _cb.checked ? "1" : "0"); } catch (e) {}
      if (typeof loadSessions === "function") loadSessions();
    });
  })();
  function scheduleSessionSearch(q) {
    q = String(q || "").trim();
    if (_ssTimer) { clearTimeout(_ssTimer); _ssTimer = null; }
    var _mySeq = ++_ssSeq;  /* SEARCH_STALE_GUARD_V1 */
    if (!q) {
      if (_searchHits.length) { _searchHits = []; renderSessionList(); }
      return;
    }
    _ssTimer = setTimeout(function () {
      fetchJSON("/sessions/search?q=" + encodeURIComponent(q), { timeout: 4000 }).then(function (j) {
        if (_mySeq !== _ssSeq) return;  /* ignore stale response */
        _searchHits = (j && Array.isArray(j.sessions)) ? j.sessions.filter(function (x) { return x && x.sid; }) : [];
        renderSessionList();
      }).catch(function () {});
    }, 250);
  }
  function loadTodos() {
    var sid = getSid();
    if (!sid) return;
    var myEpoch = _todoEpoch;
    fetchJSON("/todos?sid=" + encodeURIComponent(sid), { timeout: 4000 }).then(function (j) {
      if (getSid() !== sid || myEpoch !== _todoEpoch) return;  /* TODOS_STALE_GUARD_V1 + epoch guard */
      if (j && Array.isArray(j.items)) {
        if (j.items.length) renderTodo(j);
        else { try { renderTodo(null); } catch (eTZ) {} }
      }
    }).catch(function () {});
  }
  function togglePin(sid) {
    var p = loadPins();
    if (p[sid]) delete p[sid]; else p[sid] = Date.now();
    savePins(p);
    renderSessionList();
    showToast(p[sid] ? "Session pinned" : "Session unpinned");
  }

  /* ---- toast + meni opcija (MORE_MENU_V1 / COMPOSER_MENU_V1) ---- */
  var _toastTimer = null;
  function hideToast() {
    var t = $("toast");
    if (_toastTimer) { clearTimeout(_toastTimer); _toastTimer = null; }
    if (!t) return;
    t.classList.remove("show");
    t.classList.remove("has-action");
    _toastTimer = setTimeout(function () { t.hidden = true; _toastTimer = null; }, 160);
  }
  function showToast(text, opts) {
    var t = $("toast");
    if (!t) return;
    opts = opts || {};
    if (_toastTimer) { clearTimeout(_toastTimer); _toastTimer = null; }
    t.textContent = "";
    t.appendChild(el("span", "toast-text", String(text || "")));
    if (opts.action) {
      var b = el("button", "toast-action", String(opts.action));
      b.type = "button";
      b.addEventListener("click", function (ev) {
        if (ev) { ev.preventDefault(); ev.stopPropagation(); }
        var fn = opts.onAction;
        hideToast();
        if (typeof fn === "function") { try { fn(); } catch (e) {} }
      });
      t.appendChild(b);
    }
    t.hidden = false;
    try { t.classList.toggle("has-action", !!opts.action); t.classList.add("show"); } catch (e) {}
    _toastTimer = setTimeout(function () {
      try { t.classList.remove("show"); t.classList.remove("has-action"); } catch (e) {}
      _toastTimer = setTimeout(function () { t.hidden = true; _toastTimer = null; }, 160);
    }, Number(opts.ms || 1500));
  }
  function setMenuOpen(btn, menu, open) {
    if (!menu) return;
    menu.hidden = !open;
    if (btn) { try { btn.setAttribute("aria-expanded", open ? "true" : "false"); } catch (e) {} }
  }
  function closeMore() {
    setMenuOpen($("moreBtn"), $("moreMenu"), false);
    setMenuOpen($("composerMoreBtn"), $("composerMenu"), false);
  }
  function toggleMore(which) {
    var btn = which === "composer" ? $("composerMoreBtn") : $("moreBtn");
    var menu = which === "composer" ? $("composerMenu") : $("moreMenu");
    if (!menu) return;
    var open = menu.hidden;
    closeMore();
    setMenuOpen(btn, menu, open);
    try {  /* COMPOSER_MENU_FIT_V1: never overlap topbar/statusline when tall */
      if (open && which === "composer") {
        var _tb0 = document.querySelector(".topbar"), _sl0 = $("statusline"), _fm0 = $("sendForm");
        var _topMin = 8;
        if (_tb0) _topMin = Math.max(_topMin, _tb0.getBoundingClientRect().bottom);
        if (_sl0 && _sl0.offsetParent !== null) _topMin = Math.max(_topMin, _sl0.getBoundingClientRect().bottom);
        var _avail = (_fm0 ? _fm0.getBoundingClientRect().top : (window.innerHeight || 850)) - _topMin - 12;
        if (_avail > 140) menu.style.setProperty("max-height", Math.min(620, Math.floor(_avail)) + "px", "important");
        menu.style.setProperty("overflow-y", "auto", "important");
      } else if (which === "composer") {
        menu.style.removeProperty("max-height");
      }
    } catch (eCMF) {}
  }
  function lastBotText() {
    var nodes = document.querySelectorAll("#log .msg.bot .bubble");
    if (!nodes.length) nodes = document.querySelectorAll("#log .msg.bot");
    var n = nodes[nodes.length - 1];
    return n ? String(n.textContent || "").trim() : "";
  }
  function copyLastAnswer() {
    var txt = lastBotText();
    if (!txt) { showToast("No answer to copy"); return; }
    showToast(copyText(txt) ? "Answer copied" : "Copy failed");
  }
  function clearContext() {
    try { if (sendIsStop()) stopRun(); } catch (eCC0) {}
    showToast("Clearing context…");
    send("/clear");
  }
  // UNDO_TURN_V1: revert ALL file changes since the last user message (harness /undo_turn)
  function undoLastTurn() {
    var sid = getSid();
    if (!sid) { showToast("No session to undo"); return; }
    var pfx = ""; try { pfx = String(location.pathname || "").replace(/\/ui.*$/, ""); } catch (e0) {}
    showToast("Reverting last message changes…");
    fetchJSON(pfx + "/undo_turn", {
      method: "POST", timeout: 30000,
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ sid: sid })
    }).then(function (j) {
      if (!j) throw new Error("no response");
      if (j.ok === false && j.err) throw new Error(j.err);
      var rv = (j.reverted || []).length;
      var sk = (j.skipped || []).length;
      var msg = rv ? ("Files reverted: " + rv + (sk ? (", skipped: " + sk) : "")) : "No changes to revert";
      if (sk) { try { console.warn("undo_turn skipped:", j.skipped); } catch (e1) {} }
      showToast(msg);
      try { if (typeof loadChanges === "function") loadChanges(); } catch (e2) {}
    }).catch(function (e) {
      showToast("Undo failed: " + ((e && e.message) ? e.message : String(e)));
    });
  }
  /* ELEVATED_V1: session permission level (full / superadmin) via /grant */
  var _grant = { active: false, level: "", exp: 0 };
  function grantPill() { return $("slGrant"); }
  function applyGrantUI() {
    try {
      var b = $("mSuperadmin");
      if (b) b.textContent = "Superadmin: " + (_grant.level === "superadmin" ? "ON" : (_grant.active ? "full (" + _grant.level + ")" : "off"));
      var g = grantPill();
      if (g) {
        if (_grant.active) {
          g.textContent = "🔓 " + _grant.level + " " + Math.max(0, Math.round(_grant.exp / 3600)) + "h";
          g.className = "sl-grant on";
          g.title = "Permissions: " + _grant.level + " — expires in " + Math.max(0, Math.round(_grant.exp / 60)) + " min";
        } else { g.textContent = ""; g.className = "sl-grant"; }
      }
    } catch (e) {}
  }
  function refreshGrant() {
    /* product build: no session grant/superadmin endpoint */
    applyGrantUI();
    return Promise.resolve(_grant);
  }
  function toggleSessionAccess() {
    var sid = getSid(), on = _grant.level !== "superadmin";
    var msg = on
      ? "Enable elevated controls for this session?"
      : "Disable superadmin for this session?";
    if (!window.confirm(msg)) return;
    fetchJSON("/grant", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ sid: sid, level: on ? "superadmin" : "none", ttl_s: 12 * 3600 })
    }).then(function (r) {
      _grant = { active: !!(r && r.active), level: (r && r.level) || "", exp: (r && r.expires_in_s) || 0 };
      applyGrantUI();
      if (typeof showToast === "function") showToast(_grant.active ? ("Superadmin ON (" + _grant.level + ")") : "Gates restored");
      appendMsg("bot", el("div", "bubble muted", "Session permissions: " + (_grant.active ? (_grant.level + ", remaining " + Math.round(_grant.exp / 3600) + " h") : "standard gates") + " · proof: POST /grant ok=" + !!(r && r.ok)));
    }).catch(function (e) {
      if (typeof showToast === "function") showToast("error: " + e);
    });
  }

  function _syncComposerMenuState() {
    try {
      var cm = $("composerMenu");
      if (!cm) return;
      var bt = $("bgToggle");
      if (bt) {
        bt.textContent = (window.__bgMode ? "■ " : "▶ ") + "Run in background" + (window.__bgMode ? " (on)" : "");
        bt.setAttribute("aria-pressed", window.__bgMode ? "true" : "false");
      }
      function mark(action, on, label) {
        var it = cm.querySelector('[data-more="' + action + '"]');
        if (!it) return;
        it.setAttribute("aria-pressed", on ? "true" : "false");
        it.classList.toggle("active", !!on);
        if (label) it.textContent = label + (on ? " (on)" : "");
      }
      var recOn = !!(_micRec && _micRec.state === "recording");
      var liveOn = !!(typeof _micLive !== "undefined" && _micLive && _micLive.on);
      mark("voice", voiceOutOn(), "▷ Voice reply");
      var itMic = cm.querySelector('[data-more="mic"]');
      if (itMic) {
        itMic.setAttribute("aria-pressed", recOn ? "true" : "false");
        itMic.classList.toggle("active", recOn);
        itMic.textContent = recOn ? "■ Stop recording" : "● Record voice";
      }
      var itLive = cm.querySelector('[data-more="live"]');
      if (itLive) {
        itLive.setAttribute("aria-pressed", liveOn ? "true" : "false");
        itLive.classList.toggle("active", liveOn);
        itLive.textContent = liveOn ? "■ Stop live conversation" : "◎ Live conversation";
      }
      var pv = $("previewBtn");
      mark("preview", !!(pv && pv.getAttribute("aria-pressed") === "true"), "◉ Live screen preview");
      var chip = $("micStateChip");
      if (chip) {
        if (recOn) {
          chip.hidden = false; chip.style.display = "inline-flex";
          chip.textContent = "⏹ Stop";
          chip.title = _uiLang() === "en" ? "Stop microphone recording" : "Zaustavi snimanje mikrofona";
        } else if (liveOn) {
          chip.hidden = false; chip.style.display = "inline-flex";
          chip.textContent = "⏹ Stop live";
          chip.title = _uiLang() === "en" ? "Stop live conversation" : "Zaustavi live razgovor";
        } else {
          chip.hidden = true; chip.style.display = "none";
        }
      }
    } catch (eSCM) {}
  }

  function runMoreAction(action) {
    closeMore();
    if (action === "model") {
      var mp = $("modelPill");
      if (mp) { try { mp.click(); } catch (e) {} }
      return;
    }
    if (action === "chat" || action === "metrics" || action === "admin" || action === "fleet" || action === "system") {
      try { switchTab(action); } catch (e) {}
      return;
    }
    if (action === "agents") { openAgentsModal(); return; }  /* AGENTS_VIEW_V1 */
    if (action === "mcpsettings") { openMcpSettings(); return; }  /* MCP_SETTINGS_PANEL_V1 */
    if (action === "superadmin") { toggleSessionAccess(); return; }
    if (action === "perm_mode") { cyclePermissionMode(); return; }
    var b = null;
    if (action === "theme") { b = $("themeBtn"); if (b) b.click(); }
    else if (action === "help") { toggleHelp(); }
    else if (action === "context") { toggleCtx(); }
    else if (action === "token") { focusToken(); }
    else if (action === "rename") { b = $("renameSession"); if (b) b.click(); else renameSession(getSid()); }
    else if (action === "fork") { b = $("forkSession"); if (b) b.click(); else forkSession(getSid()); }
    else if (action === "share") { b = $("shareSession"); if (b) b.click(); else shareSession(getSid()); }
    else if (action === "export") { b = $("exportSession"); if (b) b.click(); else exportSession(getSid()); }
    else if (action === "export_md") { exportSession(getSid(), "md"); }
    else if (action === "export_html") { exportSession(getSid(), "html"); }
    else if (action === "import") { openImportModal(); }
    else if (action === "sr") { toggleSrMode(); }
    else if (action === "undo_turn") { undoLastTurn(); }
    else if (action === "delete") { b = $("deleteSession"); if (b) b.click(); else deleteSession(); }
    else if (action === "worktree") {
      if (window._wtBusy) { try { showToast("Worktree operation already in progress…"); } catch (eWTB0) {} return; }
      window._wtBusy = true;
      var _ws = getSid();
      try { if (typeof showToast === "function") showToast("Checking worktree…"); } catch (eWTB1) {}
      fetchJSON("/session/worktree", { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ sid: _ws, action: "status" }), timeout: 8000 }).then(function (r) {
        var _cur = (r && r.worktree) || "";
        var _act = _cur ? "remove" : "create";
        if (_cur && !window.confirm("Remove session worktree?\n" + _cur)) return;
        return fetchJSON("/session/worktree", { method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ sid: _ws, action: _act }), timeout: 60000 });
      }).then(function (r2) {
        if (!r2) return;
        if (r2.ok) {
          var _msg = r2.worktree ? ("⎇ Worktree: " + r2.worktree + (r2.branch ? " · " + r2.branch : "")) : ("Worktree removed");
          try { appendMsg("bot", el("div", "bubble muted", _msg)); } catch (eWT1) {}
          if (typeof showToast === "function") showToast(_msg);
        } else {
          if (typeof showToast === "function") showToast("Worktree: " + (r2.err || "failed"));
        }
      }).catch(function (e) { if (typeof showToast === "function") showToast("Worktree: " + ((e && e.message) || "error")); })
        .then(function () { window._wtBusy = false; }, function () { window._wtBusy = false; });
    }
    else if (action === "savepreset") {
      try {
        var _pf = currentProfile() || "auto";
        var _pr = { model: modelValue() || "auto", effort: reasoningEffort() };
        localStorage.setItem("gama_profile_preset_" + _pf, JSON.stringify(_pr));
        if (typeof showToast === "function") showToast("Saved model+effort preset for profile: " + _pf);
      } catch (eSP0) {}
    }
    else if (action === "push") { enableWebPush(); }
    else if (action === "camera") {
      var _ci = $("cameraInput");
      if (_ci) _ci.click(); else { try { if (typeof showToast === "function") showToast("Camera input is not available"); } catch (eCam0) {} }
    }
    else if (action === "timeline") { cycleTimelinePreset(); }
    else if (action === "expand") { expandAllSteps(); }
    else if (action === "transcript") { openTranscript(); }
    else if (action === "clear") { clearContext(); }
    else if (action === "copy") { copyLastAnswer(); }
    else if (action === "newtab") { newSessionTab(); }
    else if (action === "focus") {  // FOCUS_MODE_V1: sakrij status/live/sid trake
      document.body.classList.toggle("focus-mode");
      try { localStorage.setItem("gama_focus", document.body.classList.contains("focus-mode") ? "1" : "0"); } catch (e) {}
      if (typeof showToast === "function") showToast(document.body.classList.contains("focus-mode") ? "Focus mode on" : "Focus mode off");
    }
    else if (action === "mic" || action === "live" || action === "voice" || action === "preview" || action === "undo_edit") {
      if ((action === "mic" || action === "live") && (!navigator.mediaDevices || !window.MediaRecorder)) {
        try { showToast(_uiLang() === "en" ? "Microphone needs HTTPS/localhost and permission" : "Mikrofon nije dostupan (potreban HTTPS i dozvola)"); } catch (eMic0) {}
        return;
      }
      var _map = { mic: "micBtn", live: "liveBtn", voice: "voiceBtn", preview: "previewBtn", undo_edit: "undoEditBtn" };
      var _bb = $(_map[action]);
      if (!_bb || _bb.hidden) {
        try { showToast(_uiLang() === "en" ? "This option is not available on this device" : "Ova opcija nije dostupna na ovom uređaju"); } catch (eOpt) {}
        return;
      }
      try { _bb.click(); } catch (eC) {}
      if (action === "voice") {
        try { showToast(voiceOutOn() ? "Voice reply ON" : "Voice reply OFF"); } catch (eVT) {}
      }
      setTimeout(function () { try { _syncComposerMenuState(); } catch (eS1) {} }, 40);
    }
    else if (action === "files" || action === "terminal" || action === "split") {
      var _map2 = { files: "devFilesBtn", terminal: "termBtn", split: "splitBtn" };
      var _bb2 = $(_map2[action]);
      if (_bb2) { try { _bb2.click(); } catch (eC2) {} }
    }
    else if (action === "takeover") {
      try { stopRun(); } catch (eTOm) {}
      try { showTakeover(false); } catch (eTOm2) {}
      try { if (typeof showToast === "function") showToast(_uiLang() === "en" ? "You took over control — agent stopped" : "Preuzeo si kontrolu — agent zaustavljen"); } catch (eTOm3) {}
      return;
    }
    else if (action === "install") {
      var ib = $("installAppBtn");
      if (ib && !ib.hidden) { try { ib.click(); } catch (eIBm) {} }
      else { try { if (typeof showToast === "function") showToast(_uiLang() === "en" ? "Use your browser menu → Install app / Add to Home Screen" : "Koristi meni pregledača → Instaliraj aplikaciju"); } catch (eIBm2) {} }
      return;
    }
    else if (action === "bg") {
      window.__bgMode = !window.__bgMode;
      try { _syncComposerMenuState(); } catch (eBG2) {}
      if (typeof showToast === "function") showToast(window.__bgMode ? "Background mode on (one-shot)" : "Background mode off");
    }
  }
  var _PERM_MODES = ["yolo", "acceptEdits", "ask", "plan", "default"];
  function _permLabel(mode) {
    var bs = (_uiLang() !== "en");
    var L = bs ? { yolo: "Yolo (sve dozvoljeno)", acceptEdits: "Prihvati izmjene", ask: "Pitaj prije izmjena", plan: "Samo plan (read-only)", "default": "Samo pravila" }
               : { yolo: "Yolo (allow all)", acceptEdits: "Accept edits", ask: "Ask before changes", plan: "Plan only", "default": "Rules only" };
    return L[mode] || mode;
  }
  function _permApplyUI(mode) {
    if (!mode) return;
    ["permModeSelect", "permModeMenu"].forEach(function (id) {
      var elx = $(id);
      if (elx && elx.value !== mode) elx.value = mode;
    });
    var b = $("permModeBtn");
    if (b) { b.setAttribute("data-mode", mode); b.textContent = "Permissions: " + _permLabel(mode); }
  }
  function syncPermissionMode() {
    fetchJSON("/permissions/mode", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ sid: getSid() }), timeout: 6000
    }).then(function (j) {
      if (j && j.mode) _permApplyUI(j.mode);
    }).catch(function () {});
  }
  function setPermissionMode(mode) {
    fetchJSON("/permissions/mode", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ sid: getSid(), mode: mode })
    }).then(function (j) {
      if (j && j.ok) {
        var m = j.mode || mode;
        _permApplyUI(m);
        if (typeof showToast === "function") showToast((_uiLang() === "en" ? "Permissions: " : "Dozvole: ") + _permLabel(m));
      } else if (j && j.err && typeof showToast === "function") showToast((_uiLang() === "en" ? "Permissions: " : "Dozvole: ") + String(j.err).slice(0, 90));
    }).catch(function (e) { if (typeof showToast === "function") showToast("Permissions: " + ((e && e.message) || "error")); });
  }
  function cyclePermissionMode() {
    var sel = $("permModeSelect") || $("permModeMenu");
    var cur = sel ? sel.value : "acceptEdits";
    var i = _PERM_MODES.indexOf(cur);
    setPermissionMode(_PERM_MODES[(i + 1) % _PERM_MODES.length]);
  }
  function initOptionMenus() {
    var mb = $("moreBtn"), mm = $("moreMenu");
    if (mb && mm) {
      mb.addEventListener("click", function (ev) { ev.stopPropagation(); toggleMore("more"); try { refreshGrant(); } catch (e0) {} });
      mm.addEventListener("click", function (ev) {
        var t = ev.target;
        var item = t && t.closest ? t.closest("[data-more]") : null;
        if (item) { ev.stopPropagation(); runMoreAction(item.getAttribute("data-more")); }
      });
    }
    var cb = $("composerMoreBtn"), cm = $("composerMenu");
    if (cb && cm) {
      cb.addEventListener("click", function (ev) { ev.stopPropagation(); toggleMore("composer"); });
      cm.addEventListener("click", function (ev) {
        var t = ev.target;
        var item = t && t.closest ? t.closest("[data-more]") : null;
        if (item) { ev.stopPropagation(); runMoreAction(item.getAttribute("data-more")); }
      });
    }
    document.addEventListener("click", function (ev) {
      var t = ev.target;
      if (mm && !mm.hidden && !(t && t.closest && (t.closest("#moreMenu") || t.closest("#moreBtn")))) closeMore();
      if (cm && !cm.hidden && !(t && t.closest && (t.closest("#composerMenu") || t.closest("#composerMoreBtn")))) closeMore();
    });
    var sf = $("sessionFilter");
    if (sf) sf.addEventListener("click", function (ev) {
      var t = ev.target;
      var item = t && t.closest ? t.closest("[data-filter]") : null;
      if (!item) return;
      _sessionFilter = item.getAttribute("data-filter") || "all";
      Array.prototype.forEach.call(sf.querySelectorAll("[data-filter]"), function (x) {
        var on = x === item;
        x.classList.toggle("active", on);
        x.setAttribute("aria-pressed", on ? "true" : "false");
      });
      renderSessionList();
    });
  }
  var _subWatchTimers = {};
  function _subWatchStop(sid) {
    try { if (_subWatchTimers[sid]) { clearInterval(_subWatchTimers[sid]); delete _subWatchTimers[sid]; } } catch (e) {}
  }
  /* SUBAGENT_DELEGATION_CARD_V1: OpenCode-style task cards in the parent chat.
     Each child session gets a card with model/status, inline "Vidi rad" stream/tool trace
     and a "↗ Tab" button opening its full child session tab. */
  var _delegations = {};
  var _delegationStreams = {};
  function _delegationHost(sid) {
    if (String(sid || "") !== String(getSid() || "")) return null;  /* never attach another tab's card */
    try {
      var w = _activeTurnWrap;
      if (w && document.body.contains(w) && String(sid || "") === String(getSid() || "")) {
        /* Never hide delegation cards inside the collapsed Steps <details>. */
        return w;
      }
    } catch (e) {}
    var lb = $("log");
    if (!lb) return null;
    var host = document.getElementById("delegationHost");
    if (!host) { host = el("div", "delegation-host"); host.id = "delegationHost"; lb.appendChild(host); }
    return host;
  }
  function _delegationRenderBody(ss, card) {
    var body = card.querySelector(".delegation-body");
    if (!body) return;
    if (body.dataset.loaded === "1") return;
    body.dataset.loaded = "1";
    body.textContent = "";
    var hint = el("div", "dlg-inline-head", (_uiLang() === "en" ? "Live child work (stream, reasoning, tools)" : "Rad pod-agenta uživo (stream, reasoning, alati)") + " · " + ss);
    body.appendChild(hint);
    var tabLink = el("button", "linkbtn", "↗ " + (_uiLang() === "en" ? "Open full session tab" : "Otvori puni tab sesije"));
    tabLink.type = "button"; tabLink.onclick = function (ev) { if (ev) ev.preventDefault(); openSubagentTab(ss); };
    hint.appendChild(tabLink);
    var liveBox = el("div", "dlg-live");
    body.appendChild(liveBox);
    var toolBox = el("div", "dlg-tools");
    body.appendChild(toolBox);
    var textBox = el("div", "dlg-text");
    body.appendChild(textBox);
    var liveTextEl = el("div", "dlg-live-text");
    liveTextEl.style.cssText = "white-space:pre-wrap;font-size:12px;opacity:.9;";
    body.appendChild(liveTextEl);
    var statusEl = el("div", "dlg-live-status");
    body.appendChild(statusEl);
    var textBuf = "", reasonBuf = "", flushT = null;
    function _flushDlg() {
      flushT = null;
      try {
        if (textBuf) { try { liveTextEl.textContent = ""; liveTextEl.appendChild(renderMarkdown(textBuf)); } catch (eMd) { liveTextEl.textContent = textBuf; } }
        if (reasonBuf) { liveBox.textContent = ""; liveBox.appendChild(el("div", "dlg-reason", reasonBuf)); }
      } catch (eFl) {}
    }
    function _schedDlg() { if (!flushT) flushT = setTimeout(_flushDlg, 100); }
    function _dlgRefreshFinal() {
      fetchJSON("/session?sid=" + encodeURIComponent(ss), { timeout: 6000 }).then(function (j) {
        if (!j || !Array.isArray(j.msgs)) return;
        try {
          textBox.textContent = ""; toolBox.textContent = "";
          var _lastSay = "";
          j.msgs.forEach(function (m) {
            if (m.role === "assistant") {
              _lastSay = String(m.content || "");
              var t = el("div", "dlg-answer", _lastSay);
              textBox.appendChild(t);
              (m.receipts || []).forEach(function (r) { var rn = makeStepReceiptNode(r); if (rn) toolBox.appendChild(rn); });
            }
            (m.steps || []).forEach(function (s) { try { toolBox.appendChild(renderToolCard(s)); } catch (e) {} });
          });
          var _st2 = String((j.subagent || {}).status || (j.active ? "running" : "done"));
          if (_st2 === "done" || !j.active) statusEl.textContent = (_uiLang() === "en" ? "Finished" : "Završeno");
          if (_lastSay) {
            var _card = _delegations[getSid()] && _delegations[getSid()][ss];
            if (_card) _renderDelegationCard({ sub_sid: ss, parent_sid: getSid(), status: _st2, ok: (j.subagent || {}).ok !== false, say: _lastSay.slice(0, 400) }, getSid());
          }
        } catch (eRFd) {}
      }).catch(function () {});
    }
    fetchJSON("/session?sid=" + encodeURIComponent(ss), { timeout: 6000 }).then(function (j) {
      if (!j || !Array.isArray(j.msgs)) return;
      j.msgs.forEach(function (m) {
        if (m.role === "assistant") {
          var t = el("div", "dlg-answer");
          t.textContent = String(m.content || "").slice(0, 6000);
          textBox.appendChild(t);
          (m.receipts || []).forEach(function (r) { var rn = makeStepReceiptNode(r); if (rn) toolBox.appendChild(rn); });
        }
        (m.steps || []).forEach(function (s) { try { toolBox.appendChild(renderToolCard(s)); } catch (e) {} });
      });
      if (j.subagent) { _subTabSet(ss, j.subagent); _renderDelegationCard(j.subagent, j.subagent.parent_sid || getSid()); }
      if (!j.active) {
        statusEl.textContent = (_uiLang() === "en" ? "Finished" : "Završeno") + " · " + String((j.subagent || {}).model || "");
        return;
      }
      var dst = { sending: true, seq: 0, es: null };
      _delegationStreams[ss] = dst;
      var _dlgTools = {}, _dlgSeq = 0;
      function _dlgTool(d) {
        try {
          var _typ = String((d && d.type) || "");
          var _nm = String((d && (d.name || d.tool)) || "tool");
          var _k = (d && d.id !== undefined && d.id !== null) ? ("id:" + d.id) : null;
          if (_typ === "step_receipt") {
            try { var _rn = makeStepReceiptNode(d); if (_rn) body.appendChild(_rn); } catch (eSRd) {}
            return;
          }
          if (_typ === "compaction") {
            try { var _cm = makeCompactionMarkerNode(d); if (_cm) body.appendChild(_cm); } catch (eCMd) {}
            return;
          }
          if (_typ === "tool_progress" || _typ === "tool_output") {
            try {
              var _lv = toolBox.querySelector(".tool-live") || body.querySelector(".tool-live");
              if (!_lv) {
                _lv = el("div", "tool-live");
                _lv.style.cssText = "font-size:11px;color:var(--muted,#8b949e);padding:2px 8px 4px 24px;white-space:pre-wrap;max-height:80px;overflow:auto;";
                toolBox.appendChild(_lv);
              }
              var _lt = _typ === "tool_output" ? ("$ " + String(d.text || "").replace(/\s+$/, "")) : ("args: " + String(d.chars || 0) + " B");
              _lv.textContent = (_lv.textContent ? _lv.textContent + "\n" : "") + _lt;
              if (_lv.textContent.length > 1000) _lv.textContent = "…" + _lv.textContent.slice(-1000);
              _lv.scrollTop = _lv.scrollHeight;
            } catch (eLVd) {}
            return;
          }
          if (_typ === "tool_result") {
            var _pk = (_k && _dlgTools[_k]) ? _k : null;
            if (!_pk) { for (var _q in _dlgTools) { if (_dlgTools[_q] && _dlgTools[_q].name === _nm) { _pk = _q; break; } } }
            if (_pk && _dlgTools[_pk].node && typeof _dlgTools[_pk].node.__result === "function" && !(d && typeof d.diff === "string" && d.diff.length)) {
              try { _dlgTools[_pk].node.__result(d); } catch (e0) { try { toolBox.appendChild(renderToolCard(d)); } catch (e1) {} }
              delete _dlgTools[_pk];
              return;
            }
            if (_pk && _dlgTools[_pk].node && _dlgTools[_pk].node.parentNode) _dlgTools[_pk].node.parentNode.removeChild(_dlgTools[_pk].node);
            if (_pk) delete _dlgTools[_pk];
            toolBox.appendChild((d && typeof d.diff === "string" && d.diff.length) ? renderDiffCard(d) : renderToolCard(d));
          } else {
            if (_k && _dlgTools[_k]) return;
            var _n = renderToolCard(d);
            try { _dlgTools[_k || ("s:" + (++_dlgSeq))] = { node: _n, name: _nm }; } catch (e2) {}
            toolBox.appendChild(_n);
          }
        } catch (e3) {}
      }
      openStream(ss, function () {},
        function (d) { _dlgTool(d); },
        undefined, dst, function () { textBuf = ""; liveTextEl.textContent = ""; },
        function (txt) { reasonBuf += String(txt || ""); _schedDlg(); },
        function (d) {
          if (d.type === "gama_text" && d.text) { textBuf += String(d.text); _schedDlg(); }
          /* reasoning arrives via onReason; avoid duplicating it here */
          else if (d.type === "status") statusEl.textContent = String(d.text || "");
          else if (d.type === "subagent_done" || d.type === "subagent_child_done") {
            _flushDlg();
            var _stD = String(d.status || (d.ok === false ? "failed" : "done"));
            statusEl.textContent = (_uiLang() === "en" ? "Finished" : "Završeno") + (d.ok === false ? " (failed)" : "");
            _subTabSet(ss, { status: _stD, ok: d.ok !== false });
            try { if (dst.es) dst.es.close(); } catch (e) {}
            _delegationStreams[ss] = null;
            _dlgRefreshFinal();
            if (getSid() !== ss) {
              try { _renderDelegationCard({ sub_sid: ss, parent_sid: getSid(), status: _stD, ok: d.ok !== false, say: String(d.say || d.summary || "").slice(0, 300) }, getSid()); } catch (eDC2) {}
            }
          }
        }).catch(function () {});
    }).catch(function () {});
  }
  function _renderDelegationCard(d, parentSid) {
    var ss = String((d && (d.sub_sid || d.id)) || "");
    if (!ss.startsWith("sub-")) return;
    var psid = String(parentSid || (d && d.parent_sid) || getSid() || "");
    var meta = Object.assign({}, _subTabGet(ss), d || {});
    if (!_delegations[psid]) _delegations[psid] = {};
    var card = _delegations[psid][ss];
    if (!card || !document.body.contains(card)) {
      var host = _delegationHost(psid);
      if (!host) return;
      card = el("details", "delegation-card");
      card.setAttribute("data-sub-sid", ss);
      var sum = el("summary", "delegation-sum");
      var body = el("div", "delegation-body");
      card.appendChild(sum); card.appendChild(body);
      host.appendChild(card);
      card.addEventListener("toggle", function () { if (card.open) _delegationRenderBody(ss, card); });
      _delegations[psid][ss] = card;
    }
    var st = String(d.status || (d.type === "subagent_done" ? ((d.ok === false) ? "failed" : "done") : (card.dataset.status || "running")));
    if (d.ok === false && (st === "done" || st === "running")) st = "failed";  /* SUB_FAILED_V1 */
    try { _subTabSet(ss, { status: st, ok: (d.ok !== false), parent_sid: psid, role: meta.role, model: meta.model, description: meta.description }); } catch (eSTm) {}
    if (st !== "running") {  /* SUB_STREAM_CLOSE_V1: child done event goes to parent sid */
      try {
        var _ds = _delegationStreams[ss];
        if (_ds && _ds.es) _ds.es.close();
        delete _delegationStreams[ss];
      } catch (eDSC) {}
    }
    card.dataset.status = st;
    var sumEl = card.querySelector(".delegation-sum");
    sumEl.textContent = "";
    sumEl.appendChild(el("span", "dlg-badge", "SUB"));
    sumEl.appendChild(el("span", "dlg-role", String(meta.role || "general")));
    sumEl.appendChild(el("span", "dlg-model", "model: " + (_shortModelName(meta.model || "") || "—")));
    sumEl.appendChild(el("span", "dlg-status " + st, st === "running" ? "● live" : (st === "done" ? "✓ done" : (st === "failed" ? "✗ failed" : st))));
    var task = String(meta.description || meta.task || "").replace(/\s+/g, " ").trim();
    if (task) sumEl.appendChild(el("span", "dlg-task", task.slice(0, 110)));
    var _resPrev = String((d && (d.say || d.summary)) || meta.say || meta.summary || "").replace(/\s+/g, " ").trim();
    if (_resPrev && st !== "running") {
      try {
        var _re = el("span", "dlg-result", _resPrev.slice(0, 120));
        _re.style.cssText = "opacity:.8;font-size:11px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;max-width:240px;";
        sumEl.appendChild(_re);
      } catch (eRe0) {}
    }
    var steerBtn = el("button", "linkbtn", "↩ " + (_uiLang() === "en" ? "Steer" : "Uputi"));
    steerBtn.type = "button";
    steerBtn.onclick = function (ev) {
      if (ev) { ev.preventDefault(); ev.stopPropagation(); }
      openSubagentTab(ss, meta);
      setTimeout(function () { var i = $("input"); if (i) i.focus(); }, 120);
    };
    steerBtn.addEventListener("click", function (ev) { ev.stopPropagation(); });
    sumEl.appendChild(steerBtn);
    var tabBtn = el("button", "linkbtn", "↗ " + (_uiLang() === "en" ? "Tab" : "Tab"));
    tabBtn.type = "button";
    tabBtn.onclick = function (ev) { if (ev) { ev.preventDefault(); ev.stopPropagation(); } openSubagentTab(ss, meta); };
    tabBtn.addEventListener("click", function (ev) { ev.stopPropagation(); });
    sumEl.appendChild(tabBtn);
    if (st === "running") {
      var stopBtn = el("button", "linkbtn", "⏹ Stop");
      stopBtn.type = "button";
      stopBtn.onclick = function (ev) {
        if (ev) { ev.preventDefault(); ev.stopPropagation(); }
        stopBtn.disabled = true;
        fetchJSON("/subagents/cancel", { method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ id: ss }), timeout: 8000 }).then(function () {
          if (typeof showToast === "function") showToast("Subagent stopped");
        }).catch(function () { stopBtn.disabled = false; });
      };
      stopBtn.addEventListener("click", function (ev) { ev.stopPropagation(); });
      sumEl.appendChild(stopBtn);
    }
    /* If user already opened this card, refresh its body on status change */
    if (card.open && st === "done") {
      var b = card.querySelector(".delegation-body");
      if (b) {
        var sEl = b.querySelector(".dlg-live-status");
        if (sEl && !String(sEl.textContent || "").length) sEl.textContent = (_uiLang() === "en" ? "Finished" : "Završeno");
      }
    }
  }
  function syncDelegations(sid, j) {
    if (String(sid || "") !== String(getSid() || "")) return;  /* no cross-tab cards */
    var list = [];
    ((j && j.active) || []).forEach(function (a) { if (a && a.parent_sid === sid) list.push(a); });
    ((j && j.background) || []).forEach(function (b) {
      if (!b) return;
      var bss = String(b.sub_sid || "");
      var st = String((_subTabGet(bss) || {}).parent_sid || "");
      if (bss && (st === sid || loadTabs().indexOf(bss) !== -1)) list.push(b);
    });
    list.slice(-8).forEach(function (a) {
      var ss = String(a.sub_sid || a.id || "");
      if (!ss.startsWith("sub-")) return;
      var meta = { sub: true, sub_sid: ss, parent_sid: sid, role: a.role || a.agent || "general",
        model: a.model || "", description: a.description || "", task: a.task || "",
        status: a.status || "running" };
      _subTabSet(ss, meta);
      if (meta.status === "running" && loadTabs().indexOf(ss) === -1) ensureTab(ss);
      _renderDelegationCard(meta, sid);
      renderSessionTabs();
    });
  }
  function loadDelegations(sid) {
    if (!sid || sid.startsWith("sub-") || String(sid) !== String(getSid() || "")) return;
    if (!_delegations[sid]) _delegations[sid] = {};
    Object.keys(_delegations[sid]).forEach(function (k) {
      if (_delegations[sid][k] && !document.body.contains(_delegations[sid][k])) delete _delegations[sid][k];
    });
    fetchJSON("/subagents/status", { timeout: 5000 }).then(function (j) { syncDelegations(sid, j); }).catch(function () {});
  }
  function _subWatchStart(sid) {
    sid = String(sid || getSid() || "");
    if (!sid || _subWatchTimers[sid]) return;
    var t0 = Date.now();
    function tick() {
      var _sending = !!(_sess(sid) && _sess(sid).sending);
      fetchJSON("/subagents/status", { timeout: 5000 }).then(function (j) {
        var n = 0;
        var _cur = (getSid() === sid);
        ((j && j.active) || []).forEach(function (x) {
          if (x && x.status === "running" && (x.parent_sid === sid || !x.parent_sid)) n++;
        });
        ((j && j.background) || []).forEach(function (x) {
          if (x && x.status === "running" && (x.parent_sid === sid || !x.parent_sid)) n++;
        });
        if (_cur) { try { syncDelegations(sid, j); } catch (eSD) {} }
        if (n > 0) {
          var sec = Math.round((Date.now() - t0) / 1000);
          if (_cur) { try { liveStatus("subagenti: " + n + " rade · " + sec + "s", {}); } catch (eLS) {} }
        } else if (!_sending) {
          _subWatchStop(sid);
        }
      }).catch(function () { if (!_sending) _subWatchStop(sid); });
    }
    _subWatchTimers[sid] = setInterval(tick, 2000);
    setTimeout(tick, 1000);
  }
  var _resumeTries = 0;
  function refreshResume() {
    var b = $("resumeChip");
    if (!b) return;
    if (!token()) {
      // RESUME_TOKEN_RETRY_CAP_V1: max 3 attempts (previously retried every 1.2 s forever)
      if (_resumeTries++ < 3) setTimeout(function () { try { refreshResume(); } catch (e) {} }, 1500);
      return;
    }
    _resumeTries = 0;
    var _wantSid = getSid();   // RESUME_SID_GUARD_V1: odgovor za stari sid ne smije pregaziti chip
    fetchJSON("/checkpoint?sid=" + encodeURIComponent(_wantSid), { timeout: 6000 })
      .then(function (j) {
        if (getSid() !== _wantSid) return;
        var _stR = _sess(_wantSid);
        if (_stR && (_stR.sending || _stR.es)) { b.hidden = true; return; }  /* RESUME_HIDE_BUSY_V1 */
        var c = (j && j.ok) ? j.checkpoint : null;
        if (c && (c.step || 0) > 0) {
          b.hidden = false;
          b.textContent = "▶ Resume (" + (c.step || 0) + ")";
          b.title = "Resume from saved state: " + String(c.task || "").slice(0, 90);
        } else { b.hidden = true; }
      }).catch(function () { b.hidden = true; });
  }
  var _resumeSend = false;   // RESUME_SEND_FLAG_V1 (no leaking global)
  function sendResume() {
    var inp = $("input");
    if (!inp) return;
    if (sendIsStop()) {
      /* RESUME_NO_INTERRUPT_V1: never stop running work from Resume; wait for it or use Stop explicitly */
      try { if (typeof showToast === "function") showToast(_uiLang() === "en" ? "Task is still running — wait for it to finish (or press Stop first)" : "Zadatak još radi — sačekaj da završi (ili prvo pritisni Stop)"); } catch (e0) {}
      return;
    }
    _resumeSend = true;
    inp.value = "Continue from where you stopped. Check existing files and finish the job.";
    try { if (typeof showToast === "function") showToast("Resuming from saved checkpoint…"); } catch (eT) {}
    var f = $("sendForm");
    if (f && typeof f.requestSubmit === "function") f.requestSubmit();
    else if (f) f.dispatchEvent(new Event("submit", { cancelable: true, bubbles: true }));
    try { $("resumeChip").hidden = true; } catch (e) {}
  }

  var _sessPollTimers = {};
  var _sessReqSeq = {};
  function _sessSeqNext(sid) { sid = String(sid || ""); _sessReqSeq[sid] = (_sessReqSeq[sid] || 0) + 1; return _sessReqSeq[sid]; }
  function _sessSeqCurrent(sid, seq) { return _sessReqSeq[String(sid || "")] === seq; }
  function _sessionPollStop(sid) {
    try { if (_sessPollTimers[sid]) { clearTimeout(_sessPollTimers[sid]); delete _sessPollTimers[sid]; } } catch (e) {}
  }
  /* TAB_RUNNING_POLL_V1: switching to/back to a running session must not blank or cut it;
     keep local log visible and poll /session until the assistant answer is stored. */
  var _liveSnap = { reasonOpen: null };
  function _clearLiveBubble() {
    try { var w = document.getElementById("livePartialWrap"); if (w && w.parentNode) w.parentNode.removeChild(w); } catch (e) {}
    try {
      var s2 = document.getElementById("liveStateWrap");
      if (s2) {
        var _pb = s2.querySelector(".live-state-partial");
        if (_pb && _pb.__lstream && _pb.__lstream.finish) { try { _pb.__lstream.finish(); } catch (eLBF) {} }
        if (s2.parentNode) s2.parentNode.removeChild(s2);
      }
    } catch (e2) {}
  }
  /* LIVE_STATE_SNAPSHOT_V1: when returning to (or reloading) a RUNNING session, restore its
     live status, reasoning, tool calls and partial answer from /session?sid=... instead of
     showing only a bare "Working…" placeholder. The visible DOM is updated by polling until
     the turn finishes and renderHistory() shows the saved answer + reasoning + Steps. */
  function _renderLiveSnapshot(live, j, sid) {
    try {
      if (!live || typeof live !== "object") return;
      if (sid && getSid() !== sid) return;   /* never draw another session's live state */
      var box = $("log"); if (!box) return;
      var _sid0 = String(sid || getSid() || "");
      try {
        var _cst = (typeof _sess === "function") ? _sess(_sid0) : null;
        /* LIVE_SNAP_NO_DUP_V2: while THIS client owns the running turn (local live wrap or
           /chat finalization in progress), never draw a second snapshot bubble beside it. */
        if (_cst && _cst.sending) return;
        var _lwt = _liveTurnWrap(_sid0);
        if (_lwt && (!_lwt.dataset || _lwt.dataset.finalized !== "1")) return;
        var _bs = box.querySelector(".msg .bubble.streaming");
        if (_bs && _cst && _cst.es) return;
      } catch (eSB) {}
      var wrap = document.getElementById("liveStateWrap");
      var _tools0 = Array.isArray(live.tools) ? live.tools : [];
      var _notes0 = Array.isArray(live.notes) ? live.notes.filter(function (x) { return x && String(x).trim(); }) : [];
      var _sig = JSON.stringify([live.phase, live.status, live.step, live.max_steps, live.elapsed_s, live.model,
                                 String(live.reasoning || ""), String(live.partial || ""), _tools0, _notes0]);
      var _sigKey = String(sid || getSid() || "") + "|" + _sig;
      if (wrap && _liveSnap.sig === _sigKey) return;
      _liveSnap.sig = _sigKey;
      var fresh = false;
      if (!wrap || wrap.parentNode !== box) {
        wrap = el("div", "msg bot live-state-msg");
        wrap.id = "liveStateWrap";
        box.appendChild(wrap);
        fresh = true;
      }
      var panel = wrap.querySelector(".live-state-panel");
      if (!panel) {
        panel = el("div", "live-state-panel");
        wrap.textContent = "";
        wrap.appendChild(panel);
        fresh = true;
      }
      /* LIVE_SNAP_INCREMENTAL_V1: update existing nodes in place; do not clear the whole wrap */
      var status = panel.querySelector(".lp-status.live-state-status");
      if (!status) {
        status = el("div", "lp-status live-state-status");
        panel.insertBefore(status, panel.firstChild);
      }
      var ph = String(live.phase || "thinking");
      status.setAttribute("data-phase", ph);
      var phaseEl = status.querySelector(".lp-phase");
      if (!phaseEl) { phaseEl = el("span", "lp-phase"); status.appendChild(phaseEl); }
      phaseEl.textContent = (ph === "tools" ? (_uiLang() === "en" ? "Tools" : "Alati") : (ph === "answering" ? (_uiLang() === "en" ? "Answering" : "Odgovor") : ph));
      var stxt = String(live.status || (ph === "tools" ? (_uiLang() === "en" ? "Running tools…" : "Pokrećem alate…") : (_uiLang() === "en" ? "Working…" : "Radi…")));
      var textEl = status.querySelector(".lp-text");
      if (!textEl) { textEl = el("span", "lp-text"); status.appendChild(textEl); if (!status.querySelector(".thinking-dots")) { var d0 = el("span", "thinking-dots lp-thinking-dots"); d0.setAttribute("aria-hidden", "true"); d0.appendChild(el("i")); d0.appendChild(el("i")); d0.appendChild(el("i")); status.appendChild(d0); } }
      if (textEl.textContent !== stxt) textEl.textContent = stxt;
      if (!status.querySelector(".thinking-dots")) {
        var dots = el("span", "thinking-dots lp-thinking-dots");
        dots.setAttribute("aria-hidden", "true");
        dots.appendChild(el("i")); dots.appendChild(el("i")); dots.appendChild(el("i"));
        status.appendChild(dots);
      }
      var meta = status.querySelector(".lp-meta");
      if (!meta) { meta = el("span", "lp-meta", ""); status.appendChild(meta); }
      var bits = [];
      try {
        var _mv0 = modelValue();
        var _mb = _shortModelBuild(live.model || (_mv0 && _mv0 !== "auto" ? _mv0 : "") || _healthInfo.model);
        if (_mb) bits.push(_mb); else if (live.model) bits.push(String(live.model));
      } catch (eMB0) {}
      if (live.elapsed_s !== undefined && live.elapsed_s !== null) bits.push(String(Number(live.elapsed_s).toFixed(1)) + " s");
      if (live.step) bits.push("step " + String(live.step) + (live.max_steps ? "/" + String(live.max_steps) : ""));
      var mstr = bits.join(" · ");
      if (meta.textContent !== mstr) meta.textContent = mstr;

      var rtxt = String(live.reasoning || "");
      var rdet = panel.querySelector("details.live-state-reason");
      if (rtxt) {
        if (!rdet) {
          rdet = el("details", "reasoning-block saved live-state-reason");
          rdet.open = (_liveSnap.reasonOpen === true);
          var rhead = el("summary", "reasoning-head saved-head");
          var rtog = el("span", "reasoning-toggle", rdet.open ? "▾" : "▸");
          rhead.appendChild(rtog);
          rhead.appendChild(el("span", "reasoning-label", reasoningLabel()));
          rdet.appendChild(rhead);
          var rbody = el("div", "reasoning-body");
          var rstream0 = el("div", "reasoning-stream");
          rstream0.style.whiteSpace = "pre-wrap";
          rbody.appendChild(rstream0);
          rdet.appendChild(rbody);
          rdet.addEventListener("toggle", function () {
            _liveSnap.reasonOpen = !!rdet.open;
            try { var _t = rdet.querySelector(".reasoning-toggle"); if (_t) _t.textContent = rdet.open ? "▾" : "▸"; } catch (eRT) {}
          });
          var _st = panel.querySelector("details.live-state-steps");
          var _pb0 = panel.querySelector(".live-state-partial");
          panel.insertBefore(rdet, _st || _pb0 || null);
        }
        var rstream = rdet.querySelector(".reasoning-stream");
        if (rstream && rstream.textContent !== rtxt) rstream.textContent = rtxt;
        try { var _rt2 = rdet.querySelector(".reasoning-toggle"); if (_rt2) _rt2.textContent = rdet.open ? "▾" : "▸"; } catch (eRT2) {}
      } else if (rdet) {
        try { rdet.parentNode.removeChild(rdet); } catch (eRDEL) {}
      }

      var tools = _tools0;
      var _nsig = JSON.stringify(_notes0);
      var tdet = panel.querySelector("details.live-state-steps");
      if (tools.length || _notes0.length) {
        if (!tdet) {
          tdet = el("details", "turn-steps live-state-steps");
          tdet.open = false;   /* OPENCODE_STEPS_V2: summary first, cards on demand */
          tdet.appendChild(el("summary", "turn-steps-sum", ""));
          var th0 = el("div", "tools");
          tdet.appendChild(th0);
          var _pb1 = panel.querySelector(".live-state-partial");
          panel.insertBefore(tdet, _pb1 || null);
        }
        var th = tdet.querySelector(".tools");
        if (!th) { th = el("div", "tools"); tdet.appendChild(th); }
        if (!tdet.__notesBox || !tdet.__notesBox.parentNode) {
          tdet.__notesBox = el("div", "live-state-notes");
          th.insertBefore(tdet.__notesBox, th.firstChild);
          tdet.__notesSig = null;
        }
        if (tdet.__notesSig !== _nsig) {
          tdet.__notesSig = _nsig;
          tdet.__notesBox.textContent = "";
          _notes0.forEach(function (nt) {
            var ns = el("div", "lp-say md");
            try { ns.appendChild(renderMarkdown(String(nt))); } catch (eLN0) { ns.textContent = String(nt); }
            tdet.__notesBox.appendChild(ns);
          });
        }
        /* LIVE_SNAP_CARDS_V2: append/patch only changed tool cards instead of wiping all */
        var _newSigs = [];
        for (var _ti = 0; _ti < tools.length; _ti++) { try { _newSigs.push(JSON.stringify(tools[_ti])); } catch (eSIG) { _newSigs.push(String(tools[_ti])); } }
        var _cards = tdet.__cards || (tdet.__cards = []);
        var _sigs = tdet.__toolSigs || (tdet.__toolSigs = []);
        var _fd = 0;
        while (_fd < _newSigs.length && _fd < _sigs.length && _newSigs[_fd] === _sigs[_fd]) _fd++;
        if (_fd < _cards.length) {
          for (var _di = _fd; _di < _cards.length; _di++) {
            try { if (_cards[_di] && _cards[_di].parentNode) _cards[_di].parentNode.removeChild(_cards[_di]); } catch (eRMC) {}
          }
          _cards.length = _fd;
        }
        for (var _tj = _fd; _tj < tools.length; _tj++) {
          var _tcN = null;
          try { _tcN = renderToolCard(tools[_tj]); } catch (eTC) {}
          if (_tcN) { th.appendChild(_tcN); _cards.push(_tcN); }
        }
        tdet.__toolSigs = _newSigs;
        var tsum = tdet.querySelector(".turn-steps-sum");
        if (tsum) {
          var _sminfo = _stepsSummary(tools, { withCounts: false });
          tsum.textContent = _sminfo.label;
          if (_sminfo.title) tsum.title = _sminfo.title;
          try { tdet.setAttribute("data-running", _sminfo.run > 0 ? "1" : "0"); } catch (eDR1) {}
        }
      } else if (tdet) {
        try { tdet.parentNode.removeChild(tdet); } catch (eTDEL) {}
      }

      var partial = String(live.partial || "");
      var pb = panel.querySelector(".live-state-partial");
      var _liveOn = !(live.phase === "done" || live.phase === "error");
      if (partial) {
        if (!pb) {
          pb = el("div", "bubble md live-state-partial");
          panel.appendChild(pb);
        }
        if (!pb.__lstream) {
          pb.__lstream = makeLineStream(pb);
          pb.__lstreamPrev = "";
        }
        if (partial.indexOf(pb.__lstreamPrev) === 0) {
          var _pdelta = partial.slice(pb.__lstreamPrev.length);
          if (_pdelta) { try { pb.__lstream.write(_pdelta); } catch (ePW) {} }
        } else {
          try { pb.__lstream.reset(); pb.__lstream.write(partial); } catch (ePW2) {}
        }
        pb.__lstreamPrev = partial;
        if (!_liveOn) { try { pb.__lstream.finish(); } catch (ePF) {} }
      } else if (pb) {
        try { if (pb.__lstream && pb.__lstream.finish) pb.__lstream.finish(); } catch (ePF2) {}
        try { pb.parentNode.removeChild(pb); } catch (ePDEL) {}
      }
      if (_stick) stickJump(box);
    } catch (eLS) {}
  }
  function _setLiveBubble(partial) {
    try {
      var box = $("log"); if (!box) return;
      var w = document.getElementById("livePartialWrap"), b = document.getElementById("livePartialBubble");
      if (!w || !b) {
        var shell = addMessage("bot", "", { ts: Date.now() });
        w = shell.wrap; b = shell.bubble;
        w.id = "livePartialWrap"; b.id = "livePartialBubble";
        b.classList.add("streaming");
      }
      var txt = String(partial || "");
      if (!txt) {
        b.classList.add("muted");
        b.textContent = (_uiLang() === "en" ? "Working…" : "Radi…");
      } else {
        b.classList.remove("muted");
        b.classList.add("md");
        b.textContent = "";
        try { b.appendChild(renderMarkdown(txt)); } catch (eMd) { b.textContent = txt; }
      }
      var lb = $("log");
      if (lb && _stick) stickJump(lb);
    } catch (e) {}
  }
  function _sessionPollStart(sid) {
    sid = String(sid || getSid() || "");
    if (!sid || _sessPollTimers[sid]) return;
    var tries = 0;
    function tick() {
      delete _sessPollTimers[sid];
      var st = _sess(sid);
      var _myReq = _sessSeqNext(sid);
      fetchJSON("/session?sid=" + encodeURIComponent(sid), { timeout: 6000 }).then(function (j2) {
        if (!_sessSeqCurrent(sid, _myReq)) return;  /* SESSION_REQ_RACE_V2: drop stale poll response */
        var _isCurTab = (getSid() === sid);
        if (!_isCurTab) {  /* POLL_BACKGROUND_KEEP_V1: keep following running turn after tab switch */
          var _actB = !!(j2 && (j2.active || j2.live));
          if (_actB && !st.sending) st.remoteActive = true;
          else if (!_actB) st.remoteActive = false;
          if ((_actB || st.sending) && tries < 3600) {
            tries++;
            _sessPollTimers[sid] = setTimeout(tick, 1500);
          }
          return;
        }
        var m2 = (j2 && j2.msgs) || [];
        var last = m2[m2.length - 1];
        var active = !!(j2 && (j2.active || j2.live));
        if (j2 && j2.subagent && String(sid).startsWith("sub-")) {
          _subTabSet(sid, j2.subagent);
          _renderSubBanner(j2.subagent);
          renderSessionTabs();
        }
        if (active && !st.sending && !st.remoteActive) {
          st.remoteActive = true;
          try { syncComposerState(); } catch (eRA0) {}
        } else if (!active && st.remoteActive) {
          st.remoteActive = false;
          try { syncComposerState(); } catch (eRA1) {}
        }
        if (m2.length && last && last.role === "assistant") {
          if (!st.sending) {
            /* POST_TURN_DOM_KEEP_V1: don't wipe plan/approval/usage/images ~1s after a
               locally rendered final answer just because the completion poll arrived. */
            var _finWrap = document.querySelector("#log .msg.bot[data-finalized='1']");
            var _localFinal = (_finWrap && _finWrap.__finalText) ? String(_finWrap.__finalText) : lastBotText();
            var _nf0 = function (x) { return String(x || "").replace(/[*_`#>]/g, "").replace(/\s+/g, " ").trim(); };  /* MARKDOWN_NORM_V1 */
            var _la = _nf0(_localFinal), _lb = _nf0(last.content);
            var _sameFinal = !!(_la && _lb && (_la === _lb || _la.slice(0, 80) === _lb.slice(0, 80)
              || _la.indexOf(_lb.slice(0, 60)) >= 0 || _lb.indexOf(_la.slice(0, 60)) >= 0));
            var _staleSteps = st.sending && /…/.test(String((document.querySelector(".turn-steps-sum") || {}).textContent || ""));
            var _stillStream = !!document.querySelector("#log .bubble.streaming");
            st.remoteActive = false;
            /* FINAL_DOM_AUTHORITATIVE_V1: if the locally rendered final turn matches server history,
               keep the richer live DOM (open work transcript, reasoning, steps) instead of re-rendering */
            if ((!_sameFinal || _staleSteps || _stillStream) && !(_finWrap && _sameFinal && !_stillStream)) {
              renderHistory(j2);
              renderSessionTabs(); renderRecentSessions();
              try { refreshResume(); } catch (eR) {}
            }
            _sessionPollStop(sid);
            try { syncComposerState(); } catch (eRA2) {}
            try { flushQueue(sid); } catch (eFQpoll) {}
            return;
          }
          if (j2 && j2.live) { try { _renderLiveSnapshot(j2.live, j2, sid); } catch (eLP) {} }
          tries++;
          if (tries < 3600) _sessPollTimers[sid] = setTimeout(tick, 900);
          return;
        }
        if (j2 && j2.live) { try { _renderLiveSnapshot(j2.live, j2, sid); } catch (eLP2) {} }
        tries++;
        if (tries < 3600) _sessPollTimers[sid] = setTimeout(tick, (active || st.sending) ? 900 : 1500);
      }).catch(function () {
        tries++;
        if (!_sessSeqCurrent(sid, _myReq)) return;
        if (tries < 3600) _sessPollTimers[sid] = setTimeout(tick, 1500);
      });
    }
    _sessPollTimers[sid] = setTimeout(tick, 600);
  }
  function openSession(sid) {
    if (!sid) return;
    var _oldSid = getSid();
    if (_oldSid !== sid) { try { saveInputDraft(_oldSid); } catch (eD0) {} }
    try { hideMenu(); } catch (eHM1) {}
    var _myOpen = ++_sessionOpenSeq;
    setSid(sid);
    try { if (devPanelOpen() && _devTab === "worktree") loadWorktreePanel(); } catch (eWT0) {}
    try { renderTodo(null); } catch (eRT0) {}  /* TODOS_CLEAR_ON_SWITCH_V1 */
    try { if (String(sid).startsWith("sub-")) { _subTabSet(sid, { sub: true, sub_sid: sid }); } _renderSubBanner(); } catch (eRSub0) {}
    try { renderAttachments(); } catch (eRAt) {}
    try { renderQueueChip(); } catch (eRQ0) {}
    ensureTab(sid);
    renderSessionList();
    syncSessionSelect();
    renderSessionTabs();
    closeSidebar();
    restoreLog();
    if (_oldSid !== sid) { try { loadInputDraft(sid); } catch (eD1) {} }
    var _stO = _sess(sid);
    var _myReq = _sessSeqNext(sid);
    fetchJSON("/session?sid=" + encodeURIComponent(sid), { timeout: 8000 }).then(function (j) {
      if (_myOpen !== _sessionOpenSeq || getSid() !== sid) return;  // SWITCH_RACE_GUARD_V1
      if (!_sessSeqCurrent(sid, _myReq)) return;  /* SESSION_REQ_RACE_V2 */
      if (!j || !Array.isArray(j.msgs)) return;
      if (j.name) {
        var found = false;
        _remoteSessions.forEach(function (x) { if (x.sid === sid) { x.name = j.name; found = true; } });
        if (!found) _remoteSessions.push({ sid: sid, name: j.name, ts: Date.now() });
        renderSessionTabs();
      }
      if (j && j.subagent && String(sid).startsWith("sub-")) {
        _subTabSet(sid, j.subagent);
        _renderSubBanner(j.subagent);
        renderSessionTabs();
      }
      var _msO = j.msgs || [];
      var _hasLocal = !!($("log") && $("log").children && $("log").children.length);
      if (_msO.length || !_hasLocal) renderHistory(j);
      try { restoreSessionUsage(j); } catch (eRSU0) {}
      if (j.live && (j.active || j.live.partial !== undefined)) { try { _renderLiveSnapshot(j.live, j, sid); } catch (eLP3) {} }
      else if (!j.active) { try { _clearLiveBubble(); } catch (eCLB) {} }
      renderRecentSessions();
      loadTodos();
      try { loadDelegations(sid); } catch (eDLO) {}
      try { if (typeof _queueSyncFromServer === "function") _queueSyncFromServer(sid); } catch (eQSO) {}
      try { loadPendingEdits(sid); } catch (ePDO) {}
      var _st1 = _sess(sid);
      if (j.active && !_st1.sending) { _st1.remoteActive = true; }
      else if (!j.active) { _st1.remoteActive = false; }
      try { syncComposerState(); } catch (eSC2) {}
      if (_st1.sending || j.active || (_msO.length && _msO[_msO.length - 1].role === "user")) _sessionPollStart(sid);
      if (!j.active && !_st1.sending && !_st1.remoteActive && !_st1.paused && _st1.queue && _st1.queue.length) { try { flushQueue(sid); } catch (eFQ0) {} }
    }).catch(function () {});
    try { syncComposerState(); stickForce(); } catch (eSC1) {}
    try { refreshResume(); } catch (e) {}
  }
  /* SESSION_RESUME_UI_V1 (22.12.2026): restore session from server when we return to the app
     (visibilitychange/pageshow/online/reload); if the last message is user without a reply,
     poll slowly until the server finishes the turn. */
  function refreshCurrentSession(forceHistory) {
    var sid = getSid();
    if (!sid || !token()) return;
    var st = _sess(sid);
    var _myReq = _sessSeqNext(sid);
    fetchJSON("/session?sid=" + encodeURIComponent(sid), { timeout: 8000 }).then(function (j) {
      if (getSid() !== sid || !_sessSeqCurrent(sid, _myReq) || !j || !Array.isArray(j.msgs)) return;  /* SESSION_REQ_RACE_V2 */
      var ms = j.msgs || [];
      var last = ms[ms.length - 1];
      var streamingNow = !!document.querySelector("#log .bubble.streaming");
      var _lwR = _liveTurnWrap(sid);
      var _hasLiveWrap = !!(_lwR && (!_lwR.dataset || _lwR.dataset.finalized !== "1"));
      var _midTurn = !!(st.sending || st.es || streamingNow || _hasLiveWrap);
      if (forceHistory && _midTurn) { try { st._pendingHistoryRefresh = true; } catch (ePHR) {} }
      if (j.subagent && String(sid).startsWith("sub-")) { _subTabSet(sid, j.subagent); _renderSubBanner(j.subagent); renderSessionTabs(); }
      if (j.active && !st.sending) { st.remoteActive = true; try { syncComposerState(); } catch (eRA3) {} }
      else if (!j.active && st.remoteActive) { st.remoteActive = false; try { syncComposerState(); } catch (eRA4) {} }
      if (ms.length && !_midTurn) {
        var _skipRH = false;
        try {  /* REFRESH_KEEP_FINAL_DOM_V1: don't rebuild/collapse live DOM or yank scroll on visibility refresh */
          if (!forceHistory && !streamingNow && last && last.role === "assistant") {
            var _nfR = function (x) { return String(x || "").replace(/[*_`#>]/g, "").replace(/\s+/g, " ").trim(); };
            var _fwR = document.querySelector("#log .msg.bot[data-finalized='1']");
            var _ltxt = (_fwR && _fwR.__finalText) ? String(_fwR.__finalText) : lastBotText();
            var _lr = _nfR(_ltxt), _sr = _nfR(last.content);
            if (_fwR && _lr && _sr && (_lr === _sr || _lr.slice(0, 80) === _sr.slice(0, 80) || _lr.indexOf(_sr.slice(0, 60)) >= 0 || _sr.indexOf(_lr.slice(0, 60)) >= 0)) {
              _skipRH = true;
            }
          }
        } catch (eSKR) {}
        if (!_skipRH) renderHistory(j);
      }
      if (!_midTurn && !j.active) { try { restoreSessionUsage(j); } catch (eRSU1) {} }
      if (j.live && (j.active || j.live.partial !== undefined)) {
        if (!_midTurn) { try { _renderLiveSnapshot(j.live, j, sid); } catch (eLP4) {} }
      } else if (!j.active && !_midTurn) { try { _clearLiveBubble(); } catch (eCLB2) {} }
      if (ms.length && !_midTurn) { renderSessionTabs(); renderRecentSessions(); }
      if (st.sending || j.active || (ms.length && last && last.role === "user")) _sessionPollStart(sid);
      else if (!st.sending && !st.remoteActive && st.queue && st.queue.length) { try { flushQueue(sid); } catch (eFQref) {} }
      try { loadDelegations(sid); } catch (eDLR) {}
      if (j.pending_edits > 0) _pendingSeen[sid] = true;
      try { _queueSyncFromServer(sid); } catch (eQSync) {}
      try { loadPendingEdits(sid); } catch (ePEnd) {}
    }).catch(function () {});
  }
  document.addEventListener("visibilitychange", function () {
    if (!document.hidden) {
      setTimeout(function () {
        try { refreshCurrentSession(); } catch (e) {}
        try { _resumeActiveStream(getSid()); } catch (eRSV) {}
        try { loadSessions(); } catch (e2) {}
        try { loadBgJobsResume(); } catch (e3) {}
      }, 350);
    }
  });
  window.addEventListener("pageshow", function () { setTimeout(function () { try { refreshCurrentSession(); } catch (e) {} try { _resumeActiveStream(getSid()); } catch (eRSV2) {} try { _consumeSharedTarget(); } catch (eSC2) {} }, 250); });
  window.addEventListener("online", function () { setTimeout(function () { try { refreshCurrentSession(); } catch (e) {} try { _resumeActiveStream(getSid()); } catch (eRSV3) {} }, 350); });

  var _ephemBySid = {};  /* BTW_TAB_PERSIST_V1: per-tab ephemeral cards survive tab switches (not reload) */
  function _stashEphemeral(box) {
    try {
      if (!box) return;
      var cur = String(getSid() || "");
      Array.prototype.forEach.call(box.querySelectorAll(".btw-card"), function (n) {
        var ns = (n.dataset && String(n.dataset.sid || "")) || cur;
        if (!ns) return;
        var arr = _ephemBySid[ns] || (_ephemBySid[ns] = []);
        if (n.dataset && !n.dataset.sid) n.dataset.sid = ns;
        if (arr.indexOf(n) < 0) arr.push(n);
      });
    } catch (eSEph) {}
  }
  function _restoreEphemeral(box, keep, sid) {
    try {
      var s = String(sid || "");
      var src = (keep || []).slice();
      var stored = s ? (_ephemBySid[s] || []) : [];
      stored.forEach(function (n) { if (src.indexOf(n) < 0) src.push(n); });
      src.forEach(function (n) {
        if (!n || !n.classList) return;
        var ns = n.dataset ? String(n.dataset.sid || "") : "";
        if (sid && ns && ns !== String(sid)) return;  /* BTW_TAB_SCOPE_V1 */
        box.appendChild(n);
      });
    } catch (eRE0) {}
  }
  /* TIMELINE_PRESET_V1: detailed | compact | quiet | text-only (OpenCode timeline presets) */
  var TL_PRESETS = ["detailed", "compact", "quiet", "text-only"];
  function timelinePreset() {
    var v = "detailed";
    try { v = String(localStorage.getItem("gama_timeline_preset") || "detailed"); } catch (e0) {}
    return TL_PRESETS.indexOf(v) >= 0 ? v : "detailed";
  }
  function _timelineWantsOpen() {  /* OPENCODE_STEPS_V2: closed by default, open if user explicitly chose detailed */
    try { return timelinePreset() === "detailed" && localStorage.getItem("gama_timeline_user_set") === "1"; } catch (e0) { return false; }
  }
  function applyTimelinePreset(p, noToast) {
    try {
      if (TL_PRESETS.indexOf(p) < 0) p = "detailed";
      TL_PRESETS.forEach(function (x) { document.body.classList.remove("tl-" + x); });
      document.body.classList.add("tl-" + p);
      try { localStorage.setItem("gama_timeline_preset", p); if (!noToast) localStorage.setItem("gama_timeline_user_set", "1"); } catch (e1) {}
      var bt = $("timelinePresetBtn");
      if (bt) bt.textContent = "◐ Timeline: " + p;
      document.querySelectorAll(".turn-steps").forEach(function (d) {
        if (d && "open" in d) d.open = (p === "detailed");
      });
      if (!noToast && typeof showToast === "function") showToast("Timeline: " + p);
    } catch (e2) {}
  }
  function cycleTimelinePreset() {
    var cur = timelinePreset();
    var nx = TL_PRESETS[(TL_PRESETS.indexOf(cur) + 1) % TL_PRESETS.length];
    applyTimelinePreset(nx, false);
  }
  function toolCategory(n) {
    var x = String(n || "").toLowerCase();
    if (/^(run|shell|bash|sh|exec|process|test_run|sandbox_shell|ssh)$/.test(x)) return "shell";
    if (/(edit|write|patch|apply|file_put|create|save|delete|move|copy)/.test(x)) return "edit";
    if (/(read|glob|grep|list|find|search|repomap|diagnos|lsp|index|inspect|open|view)/.test(x)) return "read";
    if (/(web|fetch|browser|http|download)/.test(x)) return "web";
    if (/(subagent|sister|task|agent|delegate|spawn)/.test(x)) return "agent";
    if (/(photo|image|video|audio|media|doc|pdf|sheet|chart|qr|tts)/.test(x)) return "media";
    return "other";
  }
  /* OPENCODE_STEPS_V2: one compact summary label for live, snapshot and history steps.
     Groups tool counts ("shell×2, fs_grep×1") and shows status only when relevant. */
  function _stepsSummary(items, opts) {
    opts = opts || {};
    var en = (_uiLang() === "en");
    var total = 0, ok = 0, err = 0, run = 0, shell = 0, groups = {};
    (items || []).forEach(function (it) {
      if (!it) return;
      var nm = String(it.name || it.tool || it.action || "tool");
      total++;
      var hasEnd = (it.running !== undefined) ? !it.running
        : (it.ok !== undefined || it.ms !== undefined || it.duration_ms !== undefined ||
           it.text !== undefined || it.result !== undefined || it.output !== undefined);
      if (it.running || !hasEnd) run++;
      else if (it.ok === false || it.error) err++;
      else ok++;
      if ((it.cat || toolCategory(nm)) === "shell") shell++;
      groups[nm] = (groups[nm] || 0) + 1;
    });
    var label;
    /* OPENCODE_STEP_LABEL_V4: one clean summary row like OpenCode ("Ran N commands" /
       "Pokrenuto N naredbi"), regardless of tool mix; tool breakdown stays in title. */
    if (total) {
      if (en) {
        label = "Ran " + total + (total === 1 ? " command" : " commands");
      } else if (total === 1) {
        label = "Pokrenuta 1 naredba";
      } else if (total >= 2 && total <= 4) {
        label = "Pokrenute " + total + " naredbe";
      } else {
        label = "Pokrenuto " + total + " naredbi";
      }
    } else {
      label = (en ? "Steps" : "Koraci");
    }
    if (run > 0) label += " · " + (ok + err) + "/" + total;
    else if (err > 0) label += " · " + ok + "✓ " + err + "✕";
    var gs = Object.keys(groups).map(function (k) { return k + "×" + groups[k]; }).join(", ");
    var title = "Timeline: " + (gs || "tools") + (opts.receipts ? " · steps: " + opts.receipts : "");
    return { label: label, title: title, total: total, ok: ok, err: err, run: run, shell: shell, groups: groups };
  }
  /* OPENCODE_STATUS_V2: human live status in bs/en while a tool runs ("Čitam fajl…"). */
  function toolStepStatus(name, args, ev) {
    var en = (_uiLang() === "en");
    var n = String(name || "tool").toLowerCase();
    var a = (args && typeof args === "object") ? args : {};
    function g(k) {
      var v = a[k];
      if (v === undefined || v === null) v = (ev && ev[k] !== undefined) ? ev[k] : "";
      return String(v === undefined || v === null ? "" : v).replace(/\s+/g, " ").trim();
    }
    function cut(x, m) { x = String(x || ""); m = m || 42; return x.length > m ? x.slice(0, m - 1) + "…" : x; }
    var path = g("path") || g("file") || g("filename") || g("target");
    var cmd = g("cmd") || g("command") || g("script");
    var q = g("query") || g("q") || g("pattern") || g("prompt") || g("url");
    if (/^(run|shell|bash|sh|exec|sandbox_shell|ssh|cmd)$/.test(n)) {
      if (ev && ev._out) return en ? ("Waiting for shell… " + cut(cmd, 30)) : ("Čeka se ljuska… " + cut(cmd, 30));
      return (en ? "Running: " : "Pokrećem: ") + cut(cmd || n);
    }
    if (/^(fs_grep|grep|search_files|web_search|web|web_fetch|fetch)$/.test(n)) return (en ? "Searching: " : "Pretražujem: ") + cut(q || path);
    if (/^(fs_glob|glob|list|ls|fs_list)$/.test(n)) return (en ? "Listing: " : "Pregledam: ") + cut(q || path);
    if (/^(fs_read|cat|read|read_file)$/.test(n)) return (en ? "Reading: " : "Čitam: ") + cut(path);
    if (/^(fs_write|write|write_file|fs_edit|edit|str_replace|apply_patch)$/.test(n)) return (en ? "Writing: " : "Pišem: ") + cut(path);
    if (/^(memory_search|brain_search|brain_recall|session_recall)$/.test(n)) return (en ? "Searching memory: " : "Pretražujem memoriju: ") + cut(q);
    if (/^brain_/.test(n)) return (en ? "Memory: " : "Memorija: ") + cut(q || g("topic") || path);
    if (/^sql/.test(n)) return (en ? "Querying database…" : "Upit u bazu…");
    if (/^(hc|fleet|fleet_status)$/.test(n)) return (en ? "Machine: " : "Mašina: ") + cut(g("host") || g("machine") || n);
    if (/^(vision|image_gen|media)$/.test(n)) return (en ? "Media…" : "Mediji…");
    if (/^(make_doc|make_pdf|doc|pdf)$/.test(n)) return (en ? "Document…" : "Dokument…");
    if (/^(browser|cdp)$/.test(n)) return (en ? "Browser: " : "Browser: ") + cut(g("url") || g("action"));
    return (en ? "Working: " : "Radim: ") + cut(n + (q ? " " + q : ""));
  }
  function _fmtTok(n) {
    n = Number(n || 0);
    if (n >= 1000000) return (n / 1000000).toFixed(1) + "M";
    if (n >= 1000) return (n / 1000).toFixed(1) + "k";
    return String(n);
  }
  function makeStepReceiptNode(r) {
    try {
      if (!r || typeof r !== "object") return null;
      var d = el("div", "step-receipt");
      var parts = [];
      parts.push((_uiLang() === "en" ? "Step " : "Korak ") + String(r.step || "?"));
      var ms = Number(r.ms || 0);
      if (ms > 0) parts.push(ms >= 1000 ? (ms / 1000).toFixed(2) + "s" : ms + "ms");
      if (r.ttft_ms !== undefined && r.ttft_ms !== null && !isNaN(Number(r.ttft_ms))) {
        var tt = Number(r.ttft_ms);
        parts.push("TTFT " + (tt >= 1000 ? (tt / 1000).toFixed(2) + "s" : tt + "ms"));
      }
      var pt = Number(r.prompt_tokens || 0), ct = Number(r.completion_tokens || 0), cc = Number(r.cached_tokens || 0);
      if (pt || ct) parts.push(_fmtTok(pt) + "→" + _fmtTok(ct) + " tok" + (cc ? " (" + _fmtTok(cc) + " cached)" : ""));
      if (r.cost_usd !== undefined && r.cost_usd !== null && !isNaN(Number(r.cost_usd))) parts.push("$" + Number(r.cost_usd).toFixed(6));
      if (r.model) parts.push(String(r.model).split("/").pop().slice(0, 28));
      if (r.tools && r.tools.length) parts.push("tools: " + r.tools.join(", "));
      if (r.files && r.files.length) parts.push("files: " + r.files.map(function (x) { return String(x).split("/").pop(); }).join(", "));
      d.textContent = parts.join(" · ");
      d.title = JSON.stringify(r);
      d.style.cssText = "font-size:10.5px;line-height:1.35;color:var(--c-muted,#8b949e);padding:2px 8px 2px 24px;border-left:2px solid var(--c-line,#2b3e56);margin:1px 0 3px 8px;white-space:normal;word-break:break-word;";
      return d;
    } catch (eR) { return null; }
  }
  function renderStepReceipt(r, parent) {
    try {
      var node = makeStepReceiptNode(r);
      if (!node) return null;
      if (parent && parent.appendChild) parent.appendChild(node);
      else {
        var box = $("log");
        if (box) { var last = box.lastChild; if (last) last.appendChild(node); else box.appendChild(node); }
      }
      return node;
    } catch (e0) { return null; }
  }
  function makeCompactionMarkerNode(info) {
    try {
      var d = info && typeof info === "object" ? info : {};
      var txt = (_uiLang() === "en" ? "Context compacted" : "Kontekst kompaktovan");
      if (d.before !== undefined && d.after !== undefined) txt += ": " + String(d.before) + " → " + String(d.after) + " msgs";
      if (d.removed !== undefined) txt += " (" + String(d.removed) + " removed)";
      if (d.pct !== undefined) txt += " · " + String(d.pct) + "% ctx";
      if (d.how) txt += " · " + String(d.how);
      var div = el("div", "compaction-divider", "▣ " + txt);
      div.style.cssText = "display:flex;align-items:center;gap:8px;font-size:11px;color:var(--c-muted,#8b949e);margin:6px 0;padding:3px 10px;border-top:1px solid var(--c-line,#2b3e56);border-bottom:1px solid var(--c-line,#2b3e56);background:color-mix(in srgb, var(--c-panel,#0e1621) 60%, transparent);";
      return div;
    } catch (e0) { return null; }
  }
  function renderCompactionMarker(info, wrapEl) {
    try {
      var node = makeCompactionMarkerNode(info);
      if (!node) return null;
      if (wrapEl && wrapEl.insertBefore) {
        try { wrapEl.insertBefore(node, wrapEl.firstChild); return node; } catch (e1) {}
      }
      appendMsg("bot", node);
      return node;
    } catch (e2) { return null; }
  }

  function _histSigOf(j, sid) {
    try {
      var msgs = Array.isArray(j && j.msgs) ? j.msgs : [];
      var h = 5381, n = msgs.length;
      function mix(s) {
        s = String(s === undefined || s === null ? "" : s);
        n += s.length;
        for (var i = 0; i < s.length; i++) h = ((h * 33) ^ s.charCodeAt(i)) >>> 0;
      }
      mix(sid);
      for (var k = 0; k < msgs.length; k++) {
        var m = msgs[k] || {};
        mix(m.role); mix(m.content); mix(m.ts); mix(m.reasoning); mix(m.model);
        try { mix(JSON.stringify(m.steps || null)); mix(JSON.stringify(m.notes || null)); mix(JSON.stringify(m.receipts || null)); } catch (eM) {}
        mix(m.compact ? "1" : "0");
      }
      return n + ":" + h;
    } catch (e) { return ""; }
  }
  function renderHistory(j, opts) {
    opts = opts || {};
    var box = $("log");
    if (!box) return;
    var msgs = Array.isArray(j && j.msgs) ? j.msgs : [];
    var _histSid = String((j && j.sid) || getSid() || "");
    var _hsig = _histSigOf(j, _histSid);
    /* HISTORY_SIG_SKIP_V1: identical /session snapshots must not wipe/rebuild the log
       (prevents flicker and preserves node identity + scroll on visibility refresh/polling). */
    if (!opts.force && !opts.forceBottom && _hsig && box._histSig === _hsig && box._histSid === _histSid && box.children && box.children.length) {
      return;
    }
    var _prevTop = box.scrollTop;
    var _btwKeep = Array.prototype.slice.call(box.querySelectorAll(".btw-card"));  /* BTW_SURVIVE_RENDER_V1 */
    _stashEphemeral(box);
    /* LIVE_TURN_KEEP_V1: never lose a live bubble when history is rebuilt in its session. */
    var _keepLive = null;
    try {
      var _lw = _liveTurnWrap(_histSid);
      if (_lw && _histSid === String(getSid() || "") && (!_lw.dataset || _lw.dataset.finalized !== "1")) _keepLive = _lw;
    } catch (eKL) {}
    box.textContent = "";
    if (!msgs.length) {
      if (_keepLive) { try { box.appendChild(_keepLive); } catch (eKL2) {} }
      box._histSig = _hsig; box._histSid = _histSid;
      updateEmpty(); _restoreEphemeral(box, _btwKeep, getSid()); _renderHistoryScroll(box, _prevTop, opts); return;
    }
    var _rwList = Array.isArray(j && j.rewind) ? j.rewind : [];
    var _lastHistBotWrap = null;
    msgs.forEach(function (m, _mi) {
      if (!m) return;
      if ((m.role === "system" || m.role === "bot") && m.compact) {
        try {
          var _cm = makeCompactionMarkerNode(m.compact_info || {});
          if (_cm) box.appendChild(_cm);
        } catch (eCMH) {}
        return;
      }
      var role = m.role === "user" ? "user" : "bot";
      var _rwTurn = null;
      if (role === "user") {
        for (var _ri = 0; _ri < _rwList.length; _ri++) {
          var _rr = _rwList[_ri];
          if (_rr && (Number(_rr.messages_len) === (Number(_mi) + 1) || Number(_rr.messages_len) === Number(_mi))) {
            _rwTurn = _rr.turn_index;
            break;
          }
        }
      }
      var sh = addMessage(role, m.content || "", { ts: m.ts, msgIndex: _mi, history: true, sid: _histSid, rewindTurn: _rwTurn });
      if (role === "bot" && sh && sh.wrap) _lastHistBotWrap = sh.wrap;
      if (role === "bot" && sh && sh.bubble) {  /* HISTORY_MEDIA_RENDER_V1 */
        try { renderBotImages(sh.bubble, m.content || ""); } catch (eImgH) {}
        try { renderBotAudio(sh.bubble, m.content || ""); } catch (eAudH) {}
      }
      if (role === "user" && Array.isArray(m.attachments) && m.attachments.length && sh && sh.bubble) {
        m.attachments.forEach(function (a) { try { renderAttachmentInto(sh.bubble, a); } catch (eAHR) {} });
      }
      if (role === "bot" && m.model) {
        try {
          var _mh2 = sh && sh.wrap && sh.wrap.querySelector ? sh.wrap.querySelector(".msg-head") : null;
          if (_mh2) { var _mb2 = _shortModelBuild(m.model); if (_mb2) _mh2.appendChild(el("span", "msg-badge model-build", _mb2)); }
        } catch (eMBH) {}
      }
      if (role === "bot" && m.reasoning) {
        try {
          var rdet = el("details", "reasoning-block saved");
          rdet.open = false;  /* OPENCODE_CLEAN_V2: history starts compact; reasoning expands on click */
          var rhead = el("summary", "reasoning-head saved-head");
          rhead.appendChild(el("span", "reasoning-toggle", "▸"));
          rhead.appendChild(el("span", "reasoning-label", reasoningLabel()));
          var rbody = el("div", "reasoning-body");
          var rstream = el("div", "reasoning-stream");
          rstream.style.whiteSpace = "pre-wrap";
          rstream.textContent = String(m.reasoning);
          rbody.appendChild(rstream);
          rdet.appendChild(rhead);
          rdet.appendChild(rbody);
          rdet.addEventListener("toggle", function () {
            var _tg = rdet.querySelector(".reasoning-toggle");
            if (_tg) _tg.textContent = rdet.open ? "▾" : "▸";
          });
          if (sh && sh.wrap && sh.bubble) sh.wrap.insertBefore(rdet, sh.bubble);
        } catch (eRHs) {}
      }
      var _msteps = Array.isArray(m.steps) ? m.steps : [];
      var _mnotes = Array.isArray(m.notes) ? m.notes.filter(function (x) { return x && String(x).trim(); }) : [];
      var _mrecs = Array.isArray(m.receipts) ? m.receipts : [];
      if (_msteps.length || _mnotes.length || _mrecs.length) {
        try {
          var det = el("details", "turn-steps");
          det.open = _timelineWantsOpen();  /* OPENCODE_STEPS_V2 */
          var _sminfo = _stepsSummary(_msteps, { receipts: _mrecs.length });
          var _slt = _sminfo.label;
          if (!_sminfo.total && (_mnotes.length || _mrecs.length)) {
            _slt = (_uiLang() === "en" ? "Steps (" : "Koraci (") + Math.max(_mnotes.length, _mrecs.length) + ")";
          }
          var summ = el("summary", "turn-steps-sum", _slt);
          summ.title = _sminfo.title;
          det.appendChild(summ);
          var holder = el("div", "tools");
          _mnotes.forEach(function (nt) {  /* WORK_NOTES_HISTORY_V1: assistant comments stay in conversation */
            var ns = el("div", "lp-say md");
            try { ns.appendChild(renderMarkdown(String(nt))); } catch (eWN0) { ns.textContent = String(nt); }
            holder.appendChild(ns);
          });
          _msteps.forEach(function (s) { holder.appendChild(renderToolCard(s)); });
          if (_mrecs.length) {
            var _rbox = el("div", "step-receipts");
            _mrecs.forEach(function (r) { var _rn = makeStepReceiptNode(r); if (_rn) _rbox.appendChild(_rn); });
            holder.appendChild(_rbox);
          }
          det.appendChild(holder);
          if (sh && sh.wrap && sh.bubble) sh.wrap.insertBefore(det, sh.bubble);
          else { var last = box.lastChild; if (last) last.appendChild(det); }
        } catch (eSHs) {}
      }
    });
    try {
      var _lastM = msgs[msgs.length - 1];
      if (_lastHistBotWrap && _lastM && _lastM.role !== "user" && _TURN_DIFFS_BY_SID[_histSid]) {
        _lastHistBotWrap.__diffs = _TURN_DIFFS_BY_SID[_histSid];
        renderTurnChanges(_lastHistBotWrap);
      }
    } catch (eHistDiff) {}
    if (_keepLive) { try { box.appendChild(_keepLive); } catch (eKL3) {} }
    box._histSig = _hsig; box._histSid = _histSid;
    updateEmpty();
    _restoreEphemeral(box, _btwKeep, getSid());
    try { _renderHistoryScroll(box, _prevTop, opts); } catch (eST1) {}
    try { loadDelegations(getSid()); } catch (eDLH) {}
    try { if (typeof _queueSyncFromServer === "function") _queueSyncFromServer(getSid()); } catch (eQH) {}
    try { loadPendingEdits(getSid()); } catch (ePDH) {}
  }
  function _renderHistoryScroll(box, prevTop, opts) {  /* HISTORY_SCROLL_KEEP_V1 */
    try {
      if (!box) return;
      if (opts && opts.forceBottom) { stickForce(); return; }
      if (_stick && !_userWant) { stickJump(box); return; }
      var maxTop = Math.max(0, box.scrollHeight - box.clientHeight);
      box.scrollTop = Math.min(Math.max(0, Number(prevTop) || 0), maxTop);
    } catch (eRHS) {}
  }
  function deletedKey(sid) { return "gama_deleted_" + String(sid || ""); }
  function restoreDeletedSession(sid) {
    var raw = null;
    try { raw = localStorage.getItem(deletedKey(sid)); } catch (e) {}
    var rec = null;
    try { rec = raw ? JSON.parse(raw) : null; } catch (e2) { rec = null; }
    if (!rec || !rec.sid) { showToast("No data to restore"); return; }
    var all = loadLog(), seen = {};
    all.forEach(function (m) { if (m) seen[String(m.ts) + "|" + String(m.role) + "|" + String(m.text)] = 1; });
    (Array.isArray(rec.log) ? rec.log : []).forEach(function (m) {
      if (!m) return;
      var k = String(m.ts) + "|" + String(m.role) + "|" + String(m.text);
      if (!seen[k]) { seen[k] = 1; all.push(m); }
    });
    if (all.length > LOG_MAX) all = all.slice(all.length - LOG_MAX);
    try { localStorage.setItem(LOG_KEY, JSON.stringify(all)); } catch (e3) {}
    var list = loadSids();
    if (!list.some(function (r) { return r && r.sid === rec.sid; })) {
      list.push({ sid: rec.sid, ts: rec.ts || Date.now(), preview: String(rec.name || "").slice(0, 90) });
      saveSids(list);
    }
    try { localStorage.removeItem(deletedKey(sid)); } catch (e4) {}
    setSid(rec.sid);
    ensureTab(rec.sid);
    openSession(rec.sid);
    renderSessionList();
    renderRecentSessions();
    showToast("Session restored");
  }
  function _applySessionDeleteLocal(sid) {
    try { localStorage.removeItem(deletedKey(sid)); } catch (eDL0) {}
    try { localStorage.removeItem(_draftKey(sid)); } catch (eDL1) {}
    try { localStorage.removeItem(_inputDraftKey(sid)); } catch (eDL2) {}
    try { localStorage.removeItem("gama_pin_" + String(sid)); } catch (eDL3) {}
    var list = loadSids().filter(function (r) { return r && r.sid !== sid; });
    saveSids(list);
    _remoteSessions = _remoteSessions.filter(function (r) { return r && r.sid !== sid; });
    var tabs = loadTabs().filter(function (s) { return s !== sid; });
    saveTabs(tabs);
    try {
      var lg = loadLog().filter(function (m) { return m && m.sid !== sid; });
      try { localStorage.setItem(LOG_KEY, JSON.stringify(lg)); } catch (eLG0) {}
    } catch (eLG1) {}
    try {  /* DELETE_BUSY_CLEAN_V1: no stale Stop/blocked composer after deleting running session */
      var _ds = _sess(sid);
      if (_ds.es) { try { _ds.es.close(); } catch (eDC) {} _ds.es = null; }
      _ds.sending = false; _ds.remoteActive = false; _ds.paused = false;
      try { stopRun(sid); } catch (eDS2) {}
    } catch (eDS0) {}
    if (sid === getSid()) {
      setSid(newSid());
      try { _renderSubBanner(); } catch (eDelSub) {}
      ensureTab(getSid());
      if ($("log")) { $("log").textContent = ""; try { $("log")._histSig = ""; $("log")._histSid = ""; } catch (eHSd) {} }
      if ($("input")) { $("input").value = ""; try { autoGrow(); } catch (eDG) {} }
      try { renderAttachments(); } catch (eDA) {}
      touchSid("");
      closeSidebar();
      updateEmpty();
    }
    renderSessionList();
    syncSessionSelect();
    renderSessionTabs();
    renderRecentSessions();
    try { loadSessions(); } catch (eLS0) {}
  }
  function removeSession(sid) {
    if (!sid) return;
    var msg = (_uiLang() === "en")
      ? "Delete this session permanently?\n\nMessages, archive memory, shared links and synced tabs for it will be removed."
      : "Trajno obrisati ovu sesiju?\n\nPoruke, memorija arhive, shared linkovi i sinhronizovani tabovi za nju se brišu.";
    try { if (!window.confirm(msg)) return; } catch (eDCf) { return; }
    fetchJSON("/session/delete", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ sid: sid }), timeout: 12000
    }).then(function (j) {
      if (!j || j.ok === false) throw new Error((j && j.err) || "delete failed");
      _applySessionDeleteLocal(sid);
      try { if (_sessionTreeOpen) loadSessionTree(); } catch (eSTD) {}
      try { showToast((_uiLang() === "en" ? "Session deleted" : "Sesija obrisana") + (j.deleted_msgs ? " · " + j.deleted_msgs + " msgs" : "")); } catch (eT0) {}
    }).catch(function (e) {
      try { showToast((_uiLang() === "en" ? "Delete failed: " : "Brisanje nije uspjelo: ") + ((e && e.message) || e)); } catch (eT1) {}
      try { loadSessions(); } catch (eLS1) {}
    });
  }
  function deleteSession() { removeSession(getSid()); }
  function renameSession(sid) {
    sid = sid || getSid();
    var cur = "";
    mergedSessions().forEach(function (r) { if (r.sid === sid) cur = r.name || r.title || ""; });
    var name = window.prompt("New session name:", cur);
    if (name === null) return;
    name = String(name).trim();
    if (!name) return;
    fetchJSON("/session/rename", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ sid: sid, name: name })
    }).then(function () {
      var hit = false;
      _remoteSessions.forEach(function (x) { if (x.sid === sid) { x.name = name; hit = true; } });
      if (!hit) _remoteSessions.push({ sid: sid, name: name, ts: Date.now() });
      renderSessionList(); syncSessionSelect();
      renderSessionTabs(); renderRecentSessions();
      try { if (_sessionTreeOpen) loadSessionTree(); } catch (eSTR) {}
      appendMsg("bot", el("div", "bubble muted", "Renamed: " + name));
    }).catch(function (e) {
      appendMsg("bot", el("div", "bubble err", "Rename error: " + e.message));
    });
  }
  function forkSession(sid, atIndex) {
    sid = sid || getSid();
    var _body = { sid: sid };
    if (atIndex !== undefined && atIndex !== null && !isNaN(Number(atIndex))) _body.at_index = Number(atIndex);
    fetchJSON("/session/fork", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify(_body)
    }).then(function (j) {
      var ns = j && (j.sid || j.new_sid || j.id);
      if (!ns) throw new Error("fork without sid");
      openSession(String(ns));
      try { if (_sessionTreeOpen) loadSessionTree(); } catch (eSTF) {}
      appendMsg("bot", el("div", "bubble muted", "Fork: " + ns));
    }).catch(function (e) {
      appendMsg("bot", el("div", "bubble err", "Fork error: " + e.message));
    });
  }
  /* SHARE_UI_V1: session share modal with active link management */
  var _shareFocus = null;
  var _shareSeq = 0;
  var _shareOpSeq = 0;
  var _shareSid = "";
  var _shareTimer = null;
  function _shareAbs(url) {
    var abs = String(url || "");
    try { if (abs.charAt(0) === "/") abs = window.location.origin + abs; } catch (eSH0) {}
    return abs;
  }
  function _shareSafeUrl(sh) {
    /* SHARE_SAFE_URL_V1: never trust arbitrary server/persisted URL — build from validated token */
    var tok = String((sh && sh.token) || "");
    if (!/^[A-Za-z0-9_-]{8,200}$/.test(tok)) return "";
    var rel = "/share/" + tok + "/view";
    try { return window.location.origin + rel; } catch (eSHU) { return rel; }
  }
  function _shareSetStatus(text, cls) {
    var st = $("shareStatus");
    if (!st) return;
    st.textContent = text || "";
    st.className = "share-status" + (cls ? " " + cls : "");
  }
  function _shareRemain(expires) {
    var exp = Number(expires || 0);
    if (!exp) return "";
    var left = Math.floor(exp - (Date.now() / 1000));
    if (left <= 0) return _uiT("expired", "istekao");
    var h = Math.floor(left / 3600);
    var m = Math.floor((left % 3600) / 60);
    return _uiT("expires in ", "ističe za ") + h + "h " + m + "m";
  }
  function closeShareModal() {
    _shareSeq++;
    _shareOpSeq++;
    if (_shareTimer) { try { clearInterval(_shareTimer); } catch (eSHT) {} _shareTimer = null; }
    var m = $("shareModal");
    if (m) m.hidden = true;
    _shareSid = "";
    var f = _shareFocus; _shareFocus = null;
    if (f && f.focus && document.documentElement.contains(f)) { try { f.focus(); } catch (eSH1) {} }
  }
  function _shareEnsureModal() {
    var m = $("shareModal");
    if (m) return m;
    m = el("div", "modal share-modal");
    m.id = "shareModal";
    m.hidden = true;
    m.setAttribute("role", "dialog");
    m.setAttribute("aria-modal", "true");
    m.setAttribute("aria-labelledby", "shareModalTitle");
    var box = el("div", "modal-box diff-modal-box share-box");
    box.tabIndex = -1;
    var head = el("div", "diff-modal-head");
    var h2 = el("h2", "", _uiT("Share session", "Podijeli sesiju"));
    h2.id = "shareModalTitle";
    var xb = el("button", "icon-btn", "×");
    xb.type = "button";
    xb.id = "shareClose";
    xb.title = "Close (Esc)";
    xb.setAttribute("aria-label", "Close share dialog");
    head.appendChild(h2);
    head.appendChild(xb);
    box.appendChild(head);

    var body = el("div", "diff-modal-body share-body");
    var status = el("span", "share-status", "");
    status.id = "shareStatus";
    status.setAttribute("role", "status");
    status.setAttribute("aria-live", "polite");
    body.appendChild(status);

    var list = el("div", "share-list");
    list.id = "shareList";
    body.appendChild(list);

    var create = el("div", "share-create");
    create.appendChild(el("div", "share-create-label", _uiT("Create new share link", "Kreiraj novi link za dijeljenje")));
    var row = el("div", "share-create-row");
    [["1 h", 3600], ["24 h", 86400], ["7 days", 604800]].forEach(function (o) {
      var b = el("button", "share-create-btn", o[0]);
      b.type = "button";
      b.setAttribute("data-ttl", String(o[1]));
      row.appendChild(b);
    });
    create.appendChild(row);
    body.appendChild(create);

    box.appendChild(body);
    m.appendChild(box);
    document.body.appendChild(m);

    xb.onclick = function () { closeShareModal(); };
    m.addEventListener("click", function (ev) { if (ev.target === m) closeShareModal(); });
    m.addEventListener("keydown", function (ev) {
      if (ev.key === "Escape" && m && !m.hidden) {
        ev.preventDefault();
        ev.stopPropagation();
        closeShareModal();
      }
    });
    try { trapTab(m); } catch (eSH2) {}
    return m;
  }
  function _shareModalActive(sid) {
    var m = $("shareModal");
    return !!(m && !m.hidden && _shareSid === sid);
  }
  function _shareCreate(sid, ttl) {
    var myOp = ++_shareOpSeq;
    _shareSetStatus(_uiT("Creating…", "Kreiram…"), "");
    fetchJSON("/session/share", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ sid: sid, ttl_s: ttl })
    }).then(function (j) {
      if (myOp !== _shareOpSeq || !_shareModalActive(sid)) return;
      if (!j || j.ok === false) throw new Error((j && j.err) || "share failed");
      _shareSetStatus(_uiT("Share link created", "Link je kreiran"), "ok");
      loadShares(sid);
    }).catch(function (e) {
      if (myOp !== _shareOpSeq || !_shareModalActive(sid)) return;
      _shareSetStatus(_uiT("Share error: ", "Greška dijeljenja: ") + ((e && e.message) || "failed"), "err");
    });
  }
  function _shareRevoke(sid, token) {
    var myOp = ++_shareOpSeq;
    fetchJSON("/session/share/revoke", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ sid: sid, token: token })
    }).then(function (j) {
      if (myOp !== _shareOpSeq || !_shareModalActive(sid)) return;
      if (!j || j.ok === false) throw new Error((j && j.err) || "revoke failed");
      _shareSetStatus(_uiT("Revoked", "Opozvano"), "ok");
      loadShares(sid);
    }).catch(function (e) {
      if (myOp !== _shareOpSeq || !_shareModalActive(sid)) return;
      if (e && e.status === 404) {
        _shareSetStatus(_uiT("Link expired or already revoked", "Link je istekao ili je već opozvan"), "");
        loadShares(sid);
        return;
      }
      _shareSetStatus(_uiT("Revoke error: ", "Greška opoziva: ") + ((e && e.message) || "failed"), "err");
    });
  }
  function loadShares(sid) {
    sid = sid || _shareSid || getSid();
    var m = $("shareModal");
    if (!m || m.hidden || !sid) return;
    if (sid !== _shareSid) _shareSid = sid;
    var seq = ++_shareSeq;
    var list = $("shareList");
    if (list) list.textContent = "";
    fetchJSON("/session/shares?sid=" + encodeURIComponent(sid), { timeout: 15000 }).then(function (j) {
      if (seq !== _shareSeq) return;
      if (!$("shareModal") || $("shareModal").hidden || _shareSid !== sid) return;
      if (!j || j.ok === false) throw new Error((j && j.err) || "share list failed");
      var listEl = $("shareList");
      if (!listEl) return;
      listEl.textContent = "";
      var shares = (j && Array.isArray(j.shares)) ? j.shares : [];
      if (!shares.length) {
        listEl.appendChild(el("div", "share-empty muted", _uiT("No active share links.", "Nema aktivnih linkova za dijeljenje.")));
        return;
      }
      shares.forEach(function (sh) {
        if (!sh) return;
        var abs = _shareSafeUrl(sh);
        if (!abs) return;
        var row = el("div", "share-row");
        var a = el("a", "share-url", abs);
        a.href = abs; a.target = "_blank"; a.rel = "noopener noreferrer";
        row.appendChild(a);
        var exp = el("div", "share-exp");
        var expTxt = "";
        try { if (sh.expires) expTxt = new Date(Number(sh.expires) * 1000).toLocaleString(); } catch (eSH3) {}
        var rel = _shareRemain(sh.expires);
        exp.textContent = expTxt + (rel ? " · " + rel : "");
        row.appendChild(exp);
        var actions = el("div", "share-actions");
        var bc = el("button", "share-btn", _uiT("Copy link", "Kopiraj link"));
        bc.type = "button";
        bc.onclick = function () {
          copyText(abs);
          bc.textContent = _uiT("Copied ✓", "Kopirano ✓");
          setTimeout(function () { bc.textContent = _uiT("Copy link", "Kopiraj link"); }, 1500);
        };
        actions.appendChild(bc);
        var bo = el("button", "share-btn", _uiT("Open", "Otvori"));
        bo.type = "button";
        bo.onclick = function () { window.open(abs, "_blank", "noopener"); };
        actions.appendChild(bo);
        var br = el("button", "share-btn share-danger", _uiT("Revoke", "Opozovi"));
        br.type = "button";
        br.onclick = function () {
          if (!window.confirm("Revoke this share link?")) return;
          _shareRevoke(sid, sh.token);
        };
        actions.appendChild(br);
        row.appendChild(actions);
        listEl.appendChild(row);
      });
    }).catch(function (e) {
      if (seq !== _shareSeq) return;
      if (!$("shareModal") || $("shareModal").hidden || _shareSid !== sid) return;
      var listEl = $("shareList");
      if (listEl) {
        listEl.textContent = "";
        listEl.appendChild(el("div", "share-empty err", _uiT("Share error: ", "Greška dijeljenja: ") + ((e && e.message) || "failed")));
      }
      _shareSetStatus(_uiT("Share error: ", "Greška dijeljenja: ") + ((e && e.message) || "failed"), "err");
    });
  }
  function shareSession(sid) {
    sid = sid || getSid();
    if (!sid) { try { showToast(_uiT("No active session", "Nema aktivne sesije")); } catch (eSH4) {} return; }
    var m = _shareEnsureModal();
    if (m.hidden) {
      try { _shareFocus = document.activeElement || null; } catch (eSH5) { _shareFocus = null; }
    }
    _shareSid = String(sid);
    _shareSeq++;
    _shareOpSeq++;
    if (_shareTimer) { try { clearInterval(_shareTimer); } catch (eSHT0) {} _shareTimer = null; }
    m.hidden = false;
    _shareSetStatus("", "");
    var list = $("shareList");
    if (list) list.textContent = "";
    var cb = $("shareClose");
    if (cb && cb.focus) { try { cb.focus(); } catch (eSH6) {} }
    var btns = m.querySelectorAll(".share-create-btn");
    Array.prototype.forEach.call(btns, function (b) {
      b.onclick = function () {
        var ttl = parseInt(b.getAttribute("data-ttl"), 10) || 3600;
        _shareCreate(String(sid), ttl);
      };
    });
    loadShares(String(sid));
    try {
      _shareTimer = setInterval(function () {
        var mm = $("shareModal");
        if (mm && !mm.hidden && _shareSid) loadShares(_shareSid);
      }, 30000);
    } catch (eSHT1) { _shareTimer = null; }
  }
  function exportSession(sid, fmt) {
    sid = sid || getSid();
    var _fmt = String(fmt || "").toLowerCase();
    var _md = _fmt === "md" || _fmt === "markdown";
    var _html = _fmt === "html" || _fmt === "htm";
    var _url = "/session/export?sid=" + encodeURIComponent(sid) + (_md ? "&format=md" : (_html ? "&format=html" : ""));
    fetchJSON(_url, { timeout: 8000 }).then(function (j) {
      var _body, _mime, _ext, _msg;
      if (_html) {
        if (!j || j.ok === false || typeof j.html !== "string") throw new Error((j && j.err) || "html export failed");
        _body = j.html; _mime = "text/html"; _ext = ".html"; _msg = "HTML export downloaded.";
      } else if (_md) {
        if (!j || j.ok === false || typeof j.markdown !== "string") throw new Error((j && j.err) || "markdown export failed");
        _body = j.markdown; _mime = "text/markdown"; _ext = ".md"; _msg = "Markdown export downloaded.";
      } else {
        _body = JSON.stringify(j, null, 2); _mime = "application/json"; _ext = ".json"; _msg = "Export downloaded.";
      }
      var blob = new Blob([_body], { type: _mime });
      var a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = "gama-" + sid.slice(0, 24) + _ext;
      document.body.appendChild(a); a.click();
      setTimeout(function () { try { URL.revokeObjectURL(a.href); a.remove(); } catch (e) {} }, 1500);
      appendMsg("bot", el("div", "bubble muted", _msg));
    }).catch(function (e) {
      appendMsg("bot", el("div", "bubble err", "Export error: " + e.message));
    });
  }
  function rewindTo(sid, turnIndex, mode) {
    sid = sid || getSid();
    var _body = { sid: sid, turn_index: Number(turnIndex) };
    if (mode) _body.mode = mode;
    return fetchJSON("/rewind", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify(_body)
    }).then(function (j) {
      if (!j || j.ok === false) throw new Error((j && j.err) || "rewind failed");
      var _msg = (_uiLang() === "en" ? "Rewound to turn " : "Vraćeno na turn ") + String(turnIndex) +
        ((j.files_restored !== undefined) ? (" · files: " + j.files_restored) : "") +
        ((j.warning) ? (" · " + j.warning) : "");
      try { if (typeof showToast === "function") showToast(_msg); } catch (eT0) {}
      try { appendMsg("bot", el("div", "bubble muted", _msg)); } catch (eT1) {}
      try { openSession(sid); } catch (eT2) {}
    }).catch(function (e) {
      try { appendMsg("bot", el("div", "bubble err", "Rewind error: " + ((e && e.message) || e))); } catch (eT3) {}
      try { if (typeof showToast === "function") showToast("Rewind failed: " + ((e && e.message) || e)); } catch (eT4) {}
    });
  }
  function rewindSession() {
    var sid = getSid();
    fetchJSON("/session?sid=" + encodeURIComponent(sid), { timeout: 8000 }).then(function (j) {
      var _snaps = (j && Array.isArray(j.rewind)) ? j.rewind : [];
      if (_snaps.length) {
        var _opts = _snaps.map(function (r) { return String(r.turn_index) + " (msgs " + r.messages_len + ")"; }).join(", ");
        var raw = window.prompt("Rewind to turn (0 = before first turn). Available: " + _opts, String(_snaps[_snaps.length - 1].turn_index));
        if (raw === null) return;
        var n = parseInt(raw, 10);
        if (isNaN(n) || n < 0) return;
        rewindTo(sid, n);
        return;
      }
      var raw2 = window.prompt("Rewind to turn (index, 0 = latest?):", "0");
      if (raw2 === null) return;
      var n2 = parseInt(raw2, 10);
      if (isNaN(n2) || n2 < 0) return;
      rewindTo(sid, n2);
    }).catch(function () {
      var raw3 = window.prompt("Rewind to turn (index, 0 = latest?):", "0");
      if (raw3 === null) return;
      var n3 = parseInt(raw3, 10);
      if (isNaN(n3) || n3 < 0) return;
      rewindTo(sid, n3);
    });
  }

  /* ---- answer / usage ---- */
  function answerText(j) {
    if (!j) return "(empty answer)";
    var keys = ["say", "answer", "text", "reply", "message", "output"];
    for (var i = 0; i < keys.length; i++) {
      if (typeof j[keys[i]] === "string" && j[keys[i]]) return j[keys[i]];
      if (keys[i] === "message" && j.message && typeof j.message === "object" && typeof j.message.content === "string" && j.message.content) return j.message.content;
    }
    try {
      var _ch = j.choices && j.choices[0] && j.choices[0].message && j.choices[0].message.content;
      if (typeof _ch === "string" && _ch) return _ch;
    } catch (eAT0) {}
    return "";
  }
  function slSet(id, text) {
    try { var n = $(id); if (n) n.textContent = text; } catch (e) {}
  }
  function usageTokens(j) {
    if (!j) return null;
    var u = j.usage || j.token_usage || null;
    if (u && typeof u === "object") {
      if (u.total_tokens !== undefined) return u.total_tokens;
      if (u.input_tokens !== undefined || u.output_tokens !== undefined) {
        return (Number(u.input_tokens) || 0) + (Number(u.output_tokens) || 0);
      }
      if (u.prompt_tokens !== undefined || u.completion_tokens !== undefined) {
        return (Number(u.prompt_tokens) || 0) + (Number(u.completion_tokens) || 0);
      }
    }
    if (j.tokens !== undefined && j.tokens !== null) {
      if (typeof j.tokens === "object") {
        if (j.tokens.total !== undefined) return j.tokens.total;
        return (Number(j.tokens.input) || 0) + (Number(j.tokens.output) || 0);
      }
      return j.tokens;
    }
    return null;
  }
  function usagePromptTokens(j) {
    if (!j) return null;
    var u = j.usage || j.token_usage || null;
    if (u && typeof u === "object") {
      if (u.prompt_tokens !== undefined) return Number(u.prompt_tokens);
      if (u.input_tokens !== undefined) return Number(u.input_tokens);
      if (u.total_tokens !== undefined) return Number(u.total_tokens);
    }
    if (j.prompt_tokens !== undefined) return Number(j.prompt_tokens);
    return usageTokens(j);
  }
  function usageCost(j) {
    if (!j) return null;
    if (j.cost_usd !== undefined && j.cost_usd !== null) return Number(j.cost_usd);
    if (j.cost !== undefined && j.cost !== null) return Number(j.cost);
    if (j.usage && j.usage.cost_usd !== undefined && j.usage.cost_usd !== null) return Number(j.usage.cost_usd);
    if (j.usage && j.usage.cost !== undefined && j.usage.cost !== null) return Number(j.usage.cost);
    return null;
  }
  function usageElapsed(j, wall) {
    if (!j) return wall;
    if (j.duration_ms !== undefined) return Number(j.duration_ms) / 1000;
    if (j.duration_s !== undefined) return Number(j.duration_s);
    if (j.elapsed_s !== undefined) return Number(j.elapsed_s);
    if (j.elapsed !== undefined) return Number(j.elapsed);
    if (j.ms !== undefined) return Number(j.ms) / 1000;
    return wall;
  }
  function showFallbackBanner(wrap, j) {
    if (!wrap || !j || !j.fallback_from) return;
    var who = String(j.fallback_from);
    var used = j.model || j.model_served || "default";
    var txt = "Model " + who + " unavailable — using default";
    if (used && used !== who) txt += " (" + used + ")";
    var b = el("div", "banner warn fallback-banner", txt);
    b.setAttribute("role", "status");
    b.setAttribute("data-fallback-from", who);
    wrap.appendChild(b);
  }
  function renderBonChip(bon) {
    if (!bon || typeof bon !== "object") return null;
    var n = Number(bon.n);
    var chosen = bon.chosen;
    if (!n || chosen === undefined || chosen === null) return null;
    var chip = el("span", "chip bon-chip", "BON " + n + " → #" + chosen);
    chip.setAttribute("data-bon", String(n));
    chip.setAttribute("data-chosen", String(chosen));
    var scores = bon.scores;
    if (scores !== undefined && scores !== null) {
      try { chip.title = "scores: " + JSON.stringify(scores); } catch (e) {}
    }
    return chip;
  }
  function modelContext(id) {
    var want = String(id || "").toLowerCase();
    for (var i = 0; i < _models.length; i++) {
      if (_models[i].id === id) {
        var n = Number(_models[i].context);
        if (!isNaN(n) && n > 0) return n;
      }
    }
    /* CONTEXT_WINDOWS_V1: same thresholds as server (gama_harness CONTEXT_LIMITS) when
       /models doesn't return context for the given id (e.g. deepseek-chat -> 64000). */
    var best = 0;
    Object.keys(CONTEXT_WINDOWS).forEach(function (k) {
      if (want.indexOf(k) >= 0 && CONTEXT_WINDOWS[k] > best) best = CONTEXT_WINDOWS[k];
    });
    return best;
  }
  function ctxClass(pct) {
    if (pct === null || pct === undefined) return "ctx-none";
    if (pct > 85) return "ctx-high";
    if (pct >= 60) return "ctx-mid";
    return "ctx-low";
  }
  function setMeter(pct) {
    var has = pct !== null && pct !== undefined && !isNaN(Number(pct));
    var n = has ? Math.max(0, Math.min(100, Number(pct))) : 0;
    var cls = ctxClass(has ? n : null);
    try { $("meterBar").style.width = (has ? n.toFixed(1) : "0") + "%"; } catch (e) {}
    try { $("meterText").textContent = has ? "ctx " + Math.round(n) + "%" : "ctx —"; } catch (e2) {}
    slSet("slCtx", has ? "ctx: " + Math.round(n) + "%" : "ctx —");
    try { var s = $("slCtx"); if (s) { s.classList.remove("ctx-low", "ctx-mid", "ctx-high", "ctx-none"); s.classList.add(cls); } } catch (e3) {}
    try { var mt = $("meterText"); if (mt) { mt.classList.remove("ctx-low", "ctx-mid", "ctx-high", "ctx-none"); mt.classList.add(cls); } } catch (e4) {}
    var u = $("usageCtx"); if (u) { u.textContent = has ? Math.round(n) + "%" : "—"; u.classList.remove("ctx-low", "ctx-mid", "ctx-high", "ctx-none"); u.classList.add(cls); }
  }
  function updateStatusline(j, wall, fallbackModel) {
    j = j || {};
    var model = j.model || fallbackModel || modelValue() || "auto";
    var toks = usageTokens(j), promptToks = usagePromptTokens(j), cost = usageCost(j), dur = usageElapsed(j, wall);
    var _mshort = String(model || "auto"); if (_mshort.indexOf("/") >= 0) _mshort = _mshort.split("/").pop();
    var _b8 = String(_healthInfo.build || "").slice(0, 8);
    slSet("slModel", "model: " + _mshort.slice(0, 26) + (_b8 ? " · build: " + _b8 : ""));
    var _sidNow = getSid();
    slSet("slSid", "sid: " + _sidNow.slice(0, 8));
    var _sn = $("slSid"); if (_sn) _sn.title = _sidNow;
    slSet("slTokens", "tokens: " + (toks === null || toks === undefined ? "—" : toks));
    slSet("slCost", "cost: " + (cost === null || cost === undefined || isNaN(cost) ? "—" : "$" + Number(cost).toFixed(6)));
    slSet("slElapsed", "time: " + (dur === null || dur === undefined || isNaN(dur) ? "—" : Number(dur).toFixed(2) + "s"));
    var ctx = Number(j.context_window || j.ctx_window || (j.usage && j.usage.context_window) || 0) || modelContext(model);
    var pct = (ctx && promptToks !== null && promptToks !== undefined) ? (Number(promptToks) / ctx) * 100 : null;
    setMeter(pct);
    var um = $("usageModel"); if (um) um.textContent = model;
    var ut = $("usageTokens"); if (ut) ut.textContent = toks === null || toks === undefined ? "—" : String(toks);
    var uc = $("usageCost"); if (uc) uc.textContent = cost === null || cost === undefined || isNaN(cost) ? "—" : "$" + Number(cost).toFixed(6);
    _lastUsage = { model: model, tokens: toks, cost: cost, ctx: ctx, pct: pct };
  }
  function restoreSessionUsage(j) {
    /* SESSION_USAGE_RESTORE_V1: restore model/tokens/cost/ctx from persisted receipts on load */
    try {
      if (!j || !Array.isArray(j.msgs)) return false;
      var lastModel = String(j.model_override || "");
      var sumP = 0, sumC = 0, sumCost = 0, ms = 0, anyTok = false, anyCost = false, lastPrompt = 0;
      (j.msgs || []).forEach(function (m) {
        if (!m) return;
        if (m.role === "assistant" && m.model) lastModel = String(m.model);
        var rs = Array.isArray(m.receipts) ? m.receipts : [];
        rs.forEach(function (r) {
          if (!r || typeof r !== "object") return;
          if (r.model) lastModel = String(r.model);
          if (r.prompt_tokens !== undefined || r.completion_tokens !== undefined) {
            var pt = Number(r.prompt_tokens || 0) || 0, ct = Number(r.completion_tokens || 0) || 0;
            anyTok = true; sumP += pt; sumC += ct;
            if (r.prompt_tokens !== undefined) lastPrompt = pt;
          }
          if (r.cost_usd !== undefined && r.cost_usd !== null && !isNaN(Number(r.cost_usd))) {
            anyCost = true; sumCost += Number(r.cost_usd) || 0;
          }
          if (r.ms) ms += Number(r.ms) || 0;
        });
      });
      if (!anyTok && !anyCost && !lastModel) return false;
      var mdl = lastModel || String(j.model_override || "") || "auto";
      var syn = { model: mdl, duration_ms: ms };
      if (anyTok) {
        syn.usage = { total_tokens: sumP + sumC, prompt_tokens: lastPrompt, completion_tokens: sumC };
      }
      if (anyCost) syn.cost_usd = sumCost;
      updateStatusline(syn, ms / 1000, mdl);
      return true;
    } catch (eRSU) { return false; }
  }

  /* ---- todo / plan / files ---- */
  function todoFrom(j) {
    if (!j) return null;
    var cand = [j.todo, j.todos, j.items, j.plan, j.steps_plan];
    if (j.result && typeof j.result === "object") cand.push(j.result.todo, j.result.plan);
    for (var i = 0; i < cand.length; i++) if (cand[i]) return cand[i];
    return null;
  }
  /* TODO_CONFIDENCE_UI_V1 (jcode-style): speculative|plausible|validated|verified. */
  var TODO_CONF_LEVELS = { speculative: 1, plausible: 1, validated: 1, verified: 1 };
  function todoConfNorm(v) {
    var c = String(v || "").trim().toLowerCase();
    return TODO_CONF_LEVELS[c] ? c : "";
  }
  function todoConfLabel(level) {
    var keys = { speculative: "confSpeculative", plausible: "confPlausible",
                 validated: "confValidated", verified: "confVerified" };
    var k = keys[level] || "";
    var v = "";
    try { v = (_mt && k) ? _mt(k) : ""; } catch (e) { v = ""; }
    if (!v || v === k) {
      var fb = { speculative: "Speculative", plausible: "Plausible",
                 validated: "Validated", verified: "Verified" };
      v = fb[level] || String(level || "");
    }
    return v;
  }
  /* TODO_EDIT_UI_V1: interactive Plan/Todo editor via TODO_API_V1 (GET/POST /todos). */
  var _todoItems = [];
  var _todoSaving = false;
  var _todoSeq = 0;
  var _todoEpoch = 0;
  function _todoSetStatus(msg, isErr) {
    var st = $("todoStatus");
    if (!st) return;
    st.textContent = String(msg || "");
    st.classList.toggle("err", !!isErr);
    st.classList.toggle("ok", !isErr && !!msg);
  }
  function _todoDisableAll(dis) {
    var box = $("todoList");
    if (!box) return;
    var els = box.querySelectorAll("input, button");
    for (var i = 0; i < els.length; i++) {
      try { els[i].disabled = !!dis; } catch (eD) {}
    }
  }
  function _todoMergeConfidence(oldItems, newItems) {
    var prev = Array.isArray(oldItems) ? oldItems : [];
    return (Array.isArray(newItems) ? newItems : []).map(function (x, i) {
      var out = { text: String((x && x.text) || ""), done: !!(x && x.done) };
      var conf = (x && x.confidence) ? todoConfNorm(x.confidence) : "";
      if (!conf && prev[i] && String(prev[i].text || "") === out.text) conf = todoConfNorm(prev[i].confidence);
      if (!conf) {
        for (var q = 0; q < prev.length; q++) {
          if (String(prev[q].text || "") === out.text) { conf = todoConfNorm(prev[q].confidence); break; }
        }
      }
      if (conf) out.confidence = conf;
      return out;
    });
  }
  function _todoPost(items) {
    var sid = getSid();
    if (!sid || _todoSaving) return;
    _todoEpoch++;
    _todoSaving = true;
    var mySeq = ++_todoSeq;
    var prev = Array.isArray(_todoItems) ? _todoItems.slice() : [];
    var raw = (Array.isArray(items) ? items : []).slice(0, 200);
    var payload = raw.map(function (x) {
      return { text: String((x && x.text) || ""), done: !!(x && x.done) };
    });
    _todoSetStatus(_uiT("Saving…", "Čuvam…"), false);
    _todoDisableAll(true);
    fetchJSON("/todos", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ sid: sid, items: payload }), timeout: 10000
    }).then(function (j) {
      if (!j || j.ok === false) {
        var er = new Error((j && j.err) || "failed");
        er.body = j || null;
        throw er;
      }
      if (mySeq !== _todoSeq || getSid() !== sid) {
        if (mySeq === _todoSeq) _todoSaving = false;
        return;
      }
      _todoSaving = false;
      var got = Array.isArray(j.items) ? j.items : payload;
      var merged = _todoMergeConfidence(prev, got);
      _todoItems = merged.map(function (x) {
        return { text: x.text, done: !!x.done, confidence: x.confidence || "" };
      });
      if (!merged.length) renderTodo(null);
      else renderTodo({ items: merged });
    }).catch(function (e) {
      if (mySeq !== _todoSeq || getSid() !== sid) {
        if (mySeq === _todoSeq) _todoSaving = false;
        return;
      }
      _todoSaving = false;
      _todoDisableAll(false);
      var msg = (e && e.body && e.body.err) ? String(e.body.err)
        : ((e && e.message) ? String(e.message) : String(e || "error"));
      _todoSetStatus(msg, true);
    });
  }
  function _todoAppendStatus(box) {
    var st = el("div", "todo-status", "");
    st.id = "todoStatus";
    st.setAttribute("role", "status");
    st.setAttribute("aria-live", "polite");
    box.appendChild(st);
  }
  function _todoAddRow(box, hasItems) {
    var row = el("div", "todo-add-row");
    var inp = el("input", "todo-add-input");
    inp.id = "todoNewInput";
    inp.type = "text";
    inp.autocomplete = "off";
    inp.placeholder = "Add todo…";
    inp.setAttribute("aria-label", "New todo");
    var addBtn = el("button", "todo-add-btn", "Add");
    addBtn.type = "button";
    addBtn.id = "todoAddBtn";
    function doAdd() {
      var txt = String(inp.value || "").trim();
      if (!txt) { try { inp.focus(); } catch (eF) {} return; }
      if (_todoItems.length >= 200) {
        _todoSetStatus(_uiT("Todo limit reached (200)", "Dostignut limit (200)"), true);
        return;
      }
      var next = _todoItems.map(function (x) {
        return { text: x.text, done: !!x.done, confidence: x.confidence || "" };
      });
      next.push({ text: txt, done: false, confidence: "" });
      _todoPost(next);
    }
    addBtn.addEventListener("click", doAdd);
    inp.addEventListener("keydown", function (ev) {
      if (ev.key === "Enter") { ev.preventDefault(); doAdd(); }
    });
    row.appendChild(inp);
    row.appendChild(addBtn);
    if (hasItems) {
      var clr = el("button", "todo-clear-btn", "Clear");
      clr.type = "button";
      clr.id = "todoClearBtn";
      clr.addEventListener("click", function () { _todoPost([]); });
      row.appendChild(clr);
    }
    box.appendChild(row);
  }
  function renderTodo(j) {
    var box = $("todoList");
    if (!box) return;
    _todoEpoch++;
    box.textContent = "";
    var sid = getSid();
    var t = todoFrom(j);
    var _sec = $("ctxTodoSection");
    if (!t) {
      _todoItems = [];
      if (_sec) _sec.hidden = !sid;  /* CTX_HIDE_EMPTY_TODO_V1 + TODO_EDIT_UI_V1 */
      box.appendChild(el("p", "muted", "No plan yet."));
      if (sid) _todoAddRow(box, false);
      _todoAppendStatus(box);
      if (_todoSaving) _todoDisableAll(true);
      return;
    }
    if (_sec) _sec.hidden = false;
    var items = [];
    if (Array.isArray(t)) {
      t.forEach(function (x) {
        if (x === null || x === undefined) return;
        if (typeof x === "string") items.push({ text: x, done: /^\s*\[x\]/i.test(x), confidence: "" });
        else items.push({ text: String(x.text || x.title || x.step || x.task || x), done: !!(x.done || x.completed || x.status === "done"), confidence: todoConfNorm(x.confidence) });
      });
    } else if (typeof t === "string") {
      t.split(/\n/).forEach(function (line) {
        var m = /^\s*(?:[-*+]|\d+[.)])\s*(?:\[( |x|X)\])?\s*(.+)$/.exec(line);
        if (m) items.push({ text: m[2], done: (m[1] || "").toLowerCase() === "x", confidence: "" });
        else if (line.trim()) items.push({ text: line.trim(), done: false, confidence: "" });
      });
    } else if (typeof t === "object") {
      Object.keys(t).forEach(function (k) { items.push({ text: k + ": " + String(t[k]), done: false, confidence: "" }); });
    }
    if (!items.length) {
      _todoItems = [];
      box.appendChild(el("p", "muted", "No plan in the last answer."));
      if (sid) _todoAddRow(box, false);
      _todoAppendStatus(box);
      if (_todoSaving) _todoDisableAll(true);
      return;
    }
    _todoItems = items.map(function (x) {
      return { text: x.text, done: !!x.done, confidence: x.confidence || "" };
    });
    _todoItems.forEach(function (it, idx) {
      var row = el("div", "todo-item" + (it.done ? " done" : ""));
      var cb = el("input", "todo-check");
      cb.type = "checkbox";
      cb.checked = !!it.done;
      cb.setAttribute("aria-label", "Toggle todo: " + it.text);
      cb.addEventListener("change", function () {
        var next = _todoItems.map(function (x, i) {
          return { text: x.text, done: (i === idx) ? !!cb.checked : !!x.done, confidence: x.confidence || "" };
        });
        _todoPost(next);
      });
      row.appendChild(cb);
      row.appendChild(el("span", "todo-mark", it.done ? "[x]" : "[ ]"));
      row.appendChild(el("span", "todo-text", it.text.replace(/^\s*\[[ xX]\]\s*/, "")));
      if (it.confidence) {
        var cl = todoConfLabel(it.confidence);
        var badge = el("span", "todo-conf todo-conf-" + it.confidence + " conf-" + it.confidence);
        badge.setAttribute("data-confidence", it.confidence);
        var ctitle = "";
        try { ctitle = _mt("confidenceLabel"); } catch (eC) { ctitle = ""; }
        if (!ctitle || ctitle === "confidenceLabel") ctitle = "Confidence";
        badge.setAttribute("title", ctitle + ": " + cl);
        badge.setAttribute("aria-label", ctitle + ": " + cl);
        badge.appendChild(el("span", "todo-conf-dot"));
        badge.appendChild(el("span", "todo-conf-label", cl));
        row.appendChild(badge);
      }
      var del = el("button", "todo-del", "×");
      del.type = "button";
      del.setAttribute("aria-label", "Remove todo: " + it.text);
      del.addEventListener("click", function () {
        var next = _todoItems.filter(function (x, i) { return i !== idx; }).map(function (x) {
          return { text: x.text, done: !!x.done, confidence: x.confidence || "" };
        });
        _todoPost(next);
      });
      row.appendChild(del);
      box.appendChild(row);
    });
    if (sid) _todoAddRow(box, true);
    _todoAppendStatus(box);
    if (_todoSaving) _todoDisableAll(true);
  }
  function addFilesToContext(paths) {
    var box = $("fileList");
    if (!box || !paths || !paths.length) return;
    box.textContent = "";
    paths.forEach(function (p) {
      box.appendChild(el("div", "file-item", String(p)));
    });
  }

  /* ---- tool cards / diff / approvals ---- */
  var _toolSeq = 0;

/* TOOL_INTENT_V1: human-readable description ABOVE the tool card — what the agent is doing right now */
function toolIntentText(name, args, ev) {
  var n = String(name || (ev && (ev.name || ev.tool)) || "tool").toLowerCase().trim();
  var a = (args && typeof args === "object") ? args
        : ((ev && ev.args && typeof ev.args === "object") ? ev.args : {});
  function s(k) { var v = a ? a[k] : ""; return (v === undefined || v === null) ? "" : (typeof v === "string" ? v : String(v)); }
  function cut(x, m) {
    x = String(x === undefined || x === null ? "" : x).replace(/\s+/g, " ").trim();
    m = m || 100;
    return x.length > m ? x.slice(0, m - 1) + "\u2026" : x;
  }
  var p = s("path") || s("file") || s("target") || s("repo") || s("docx");
  var q = s("query") || s("q") || s("pattern") || s("prompt") || s("task") || s("expr");
  var cmd = s("cmd") || s("command") || s("code");
  var host = s("host") || s("machine") || s("node");
  var out = "";
  if (/^(shell|run|bash|cmd|execute|terminal)$/.test(n)) out = "Running command" + (host ? " on " + cut(host, 24) : "") + ": " + cut(cmd);
  else if (/^(fs_read|cat|read|read_file)$/.test(n)) out = "Reading file: " + cut(p);
  else if (/^(fs_write|write|write_file)$/.test(n)) out = "Writing file: " + cut(p);
  else if (/^(fs_edit|edit|str_replace)$/.test(n)) out = "Editing file: " + cut(p);
  else if (/^(fs_grep|grep|search_files)$/.test(n)) out = "Searching files: " + cut(q) + (p ? " (" + cut(p, 40) + ")" : "");
  else if (/^(fs_glob|glob|list|ls|fs_list)$/.test(n)) out = "Listing files: " + cut(q || p);
  else if (n === "memory_search") out = "Searching memory: " + cut(q);
  else if (/^brain_/.test(n)) out = "Memory (" + n + "): " + cut(q || s("topic") || p);
  else if (n === "sql") out = "Querying database: " + cut(s("query"), 110);
  else if (/^(hc|fleet|fleet_status)$/.test(n)) out = "Machine " + cut(host || "machine", 22) + ": " + cut(cmd || s("action"));
  else if (/^(make_doc|make_pdf|doc|pdf)$/.test(n)) out = "Creating document: " + cut(s("title") || p);
  else if (n === "media") out = "Media (" + cut(s("action"), 14) + "): " + cut(s("text") || s("url") || p);
  else if (n === "image_gen") out = "Generating image: " + cut(s("prompt"));
  else if (n === "vision") out = "Viewing image: " + cut(p);
  else if (/^(browser|cdp)$/.test(n)) out = "Browser " + cut(s("action"), 12) + ": " + cut(s("url") || s("selector") || s("text"));
  else if (/^(web_search|web|fetch)$/.test(n)) out = "Searching the web: " + cut(q || s("url"));
  else if (/^mail$/.test(n)) out = "Mail: " + cut(s("subject") || s("to"));
  else if (/^todo_write$/.test(n)) out = "Updating task list";
  else if (/^session_recall$/.test(n)) out = "Searching session history: " + cut(q);
  else if (/^skill_load$/.test(n)) out = "Loading skill: " + cut(s("name") || q);
  else if (/^calc$/.test(n)) out = "Calculating: " + cut(s("expr"));
  else if (/^(checkpoint|rollback|changes)$/.test(n)) out = "Checkpoint / restore state";
  else if (q) out = "Tool " + n + ": " + cut(q);
  else if (cmd) out = "Tool " + n + ": " + cut(cmd);
  return out;
}

  var _toolSeq = (typeof _toolSeq === "number") ? _toolSeq : 0;
  try { if (!Array.isArray(window.__pendingToolCards)) window.__pendingToolCards = []; } catch (ePC) {}
  window.__livePanelOwn = false;  /* LIVE_PANELS_V1: set to true when panels actually render cards */
  /* TOOLCARD_CLEAN_V1 (2026-12-20): clean .tool-card cards (ok/err/run), no raw JSON dump. */
  function toolDeniedText() {
    try {
      if (window.GamaI18n && typeof window.GamaI18n.t === "function") {
        var v = window.GamaI18n.t("toolDenied");
        if (v && v !== "toolDenied") return String(v);
      }
    } catch (eTD) {}
    return "Tool is not allowed in this session";
  }
  function isScopeDenyText(txt) {
    var s = String(txt === undefined || txt === null ? "" : txt);
    return /TOOL_SCOPE_DENY|TOOLSET_V1[^\n]*(?:nije dozvoljen|not allowed)|nije dozvoljen za ovaj zahtjev|not allowed in this session/i.test(s);
  }
  function toolDeniedFlag(t) {
    if (!t || typeof t !== "object") return false;
    try {
      if (t.code === "TOOL_SCOPE_DENY" || t.denied === "toolset" ||
          t.blocked === "scope" || t.blocked === "toolset") return true;
      var probe = [t.err, t.error, t.text, t.note, t.reason, t.message, t.result];
      for (var i = 0; i < probe.length; i++) {
        if (probe[i] !== undefined && probe[i] !== null && isScopeDenyText(typeof probe[i] === "string" ? probe[i] : JSON.stringify(probe[i]))) return true;
      }
    } catch (eDF) {}
    return false;
  }
  function truncToolText(v, max) {
    var s = (v === undefined || v === null) ? "" : String(v);
    max = max || 4000;
    if (s.length > max) {
      /* TOOL_HEADTAIL_V1: errors/results often end with the real cause; keep head + tail */
      var _head = Math.max(400, Math.floor(max * 0.72));
      var _tail = Math.max(200, max - _head);
      return s.slice(0, _head) + "\n… (truncated " + (s.length - max) + " chars) …\n" + s.slice(s.length - _tail);
    }
    return s;
  }
  function humanizeToolResult(v) {
    if (v === undefined || v === null) return "";
    if (typeof v === "string") {
      var raw = v;
      if (isScopeDenyText(raw)) return toolDeniedText();
      var t = raw.trim();
      if (t.charAt(0) === "{" && t.charAt(t.length - 1) === "}") {
        try {
          var parsed = JSON.parse(t);
          if (parsed && typeof parsed === "object" && !Array.isArray(parsed)) return humanizeToolResult(parsed);
        } catch (ePJ) {}
      }
      return raw;
    }
    if (typeof v === "object") {
      var blob = "";
      try { blob = JSON.stringify(v); } catch (eJB) { blob = String(v); }
      if (isScopeDenyText(blob)) return toolDeniedText();
      if (v.ok === false) {
        var ee = v.err || v.error || v.note || v.reason || v.message || "";
        if (ee) return "Error: " + String(ee).slice(0, 600);
        return blob.slice(0, 2000);
      }
      var keys = ["text", "out", "output", "stdout", "content", "say", "message", "result",
                  "out_tail_n", "out_tail", "path", "file", "rows", "matches", "count", "found"];
      for (var i = 0; i < keys.length; i++) {
        if (v[keys[i]] === undefined || v[keys[i]] === null) continue;
        var vv = v[keys[i]];
        if (typeof vv === "string" && vv.trim()) return vv;
        if (typeof vv === "number" || typeof vv === "boolean") return keys[i] + "=" + String(vv);
        if (typeof vv === "object") { try { return JSON.stringify(vv, null, 2); } catch (eJV) { return String(vv); } }
      }
      try { return JSON.stringify(v, null, 2); } catch (eJS) { return String(v); }
    }
    return String(v);
  }
  function toolResultText(t) {
    if (!t || typeof t !== "object") return "";
    if (toolDeniedFlag(t)) return toolDeniedText();
    var keys = ["result", "output", "response", "text", "out_tail_n", "out_tail", "err", "error", "note", "message"];
    for (var i = 0; i < keys.length; i++) {
      var v = t[keys[i]];
      if (v !== undefined && v !== null && v !== "") return humanizeToolResult(v);
    }
    return "";
  }
  function toolDurationText(t) {
    if (!t || typeof t !== "object") return "";
    var ms = null;
    if (t.ms !== undefined && t.ms !== null) ms = Number(t.ms);
    else if (t.duration_ms !== undefined && t.duration_ms !== null) ms = Number(t.duration_ms);
    else if (t.duration_s !== undefined && t.duration_s !== null) ms = Number(t.duration_s) * 1000;
    if (ms === null || !isFinite(ms) || ms < 0) return "";
    if (ms < 1000) return Math.round(ms) + " ms";
    return (ms / 1000).toFixed(2) + " s";
  }
  function toolArgsText(args) {
    if (args === undefined || args === null) return "";
    if (typeof args === "string") return truncToolText(args, 3000);
    try { return truncToolText(JSON.stringify(args, null, 2), 3000); }
    catch (eAT) { return truncToolText(String(args), 3000); }
  }
  function toolArgsOneLiner(name, args, ev) {
    var n = String(name || "").toLowerCase().trim();
    function cut(x, m) {
      x = String(x === undefined || x === null ? "" : x).replace(/\s+/g, " ").trim();
      m = m || 90;
      return x.length > m ? x.slice(0, m - 1) + "…" : x;
    }
    var pv = (ev && typeof ev.preview === "string") ? ev.preview : "";
    var a = args;
    if (typeof a === "string") {
      var tt = a.trim();
      if (tt.charAt(0) === "{") { try { var pa = JSON.parse(tt); if (pa && typeof pa === "object") a = pa; } catch (ePA) {} }
    }
    if (!a || typeof a !== "object") return cut(a || pv, 96);
    function first(keys) {
      for (var i = 0; i < keys.length; i++) {
        if (a[keys[i]] !== undefined && a[keys[i]] !== null && a[keys[i]] !== "") return { k: keys[i], v: a[keys[i]] };
      }
      return null;
    }
    function normKey(k) {
      var m = { file: "path", filename: "path", filepath: "path", file_path: "path",
                command: "cmd", script: "cmd", machine: "host", node: "host",
                q: "query", task: "prompt", action: "action" };
      return m[k] || k;
    }
    function valStr(v) {
      if (typeof v === "string") return v;
      if (typeof v === "object") { try { return JSON.stringify(v); } catch (eVS) { return String(v); } }
      return String(v);
    }
    function pair(hit, label) {
      if (!hit) return "";
      return (label || normKey(hit.k)) + "=" + cut(valStr(hit.v), 56);
    }
    var parts = [];
    var h1 = null, h2 = null;
    if (/^(hc|fleet|fleet_status|gama_hc|hc_run)$/.test(n)) {
      h1 = first(["host", "machine", "node"]);
      h2 = first(["cmd", "command", "action"]);
      if (h1) parts.push(pair(h1, "host"));
      if (h2) parts.push(pair(h2, "cmd"));
    } else if (/^(shell|run|bash|sh|exec|cmd|terminal|sandbox_shell|gamashell)$/.test(n)) {
      h1 = first(["cmd", "command", "script", "code"]);
      if (h1) parts.push(pair(h1, "cmd"));
    } else if (/^(fs_read|fs_write|fs_edit|fs_delete|read|write|edit|approve|patch|apply_patch|file_put|file_copy)$/.test(n)) {
      h1 = first(["path", "file", "filename", "filepath"]);
      if (h1) parts.push(pair(h1, "path"));
    } else if (/^(fs_grep|grep|search_files)$/.test(n)) {
      h1 = first(["pattern", "query", "q"]);
      h2 = first(["path", "file", "filename"]);
      if (h1) parts.push(pair(h1, "pattern"));
      if (h2) parts.push(pair(h2, "path"));
    } else if (/^(fs_glob|glob|list|ls|fs_list)$/.test(n)) {
      h1 = first(["pattern", "query", "q", "path"]);
      if (h1) parts.push(pair(h1, normKey(h1.k) === "path" ? "path" : "pattern"));
    } else if (/^sql/.test(n)) {
      h1 = first(["query", "sql", "q"]);
      if (h1) parts.push(pair(h1, "query"));
    } else if (/^brain_|^session_recall$/.test(n)) {
      h1 = first(["query", "q", "topic", "text", "name"]);
      if (h1) parts.push(pair(h1, normKey(h1.k)));
    } else if (/^(web_search|web_fetch|web|fetch)$/.test(n)) {
      h1 = first(["query", "q", "url"]);
      if (h1) parts.push(pair(h1, normKey(h1.k)));
    } else {
      var pref = ["host", "machine", "node", "cmd", "command", "action", "path", "file", "filename",
                  "pattern", "query", "q", "url", "prompt", "task", "text", "expr", "name", "topic"];
      var used = {};
      for (var pi = 0; pi < pref.length && parts.length < 3; pi++) {
        var pk = pref[pi];
        if (used[normKey(pk)]) continue;
        if (a[pk] !== undefined && a[pk] !== null && a[pk] !== "") {
          parts.push(normKey(pk) + "=" + cut(valStr(a[pk]), 44));
          used[normKey(pk)] = 1;
        }
      }
      if (!parts.length) {
        var ks = Object.keys(a);
        for (var ki = 0; ki < ks.length && parts.length < 3; ki++) {
          var kv = a[ks[ki]];
          if (kv === undefined || kv === null || kv === "") continue;
          parts.push(normKey(ks[ki]) + "=" + cut(valStr(kv), 44));
        }
      }
    }
    var out = parts.join(" ");
    if (!out) out = pv;
    return cut(out, 96);
  }
  /* SEARCH_CARD_V2: search/glob tools get a compact result list + hit counter. */
  function isSearchTool(name) {
    return /^(fs_grep|grep|search_files|memory_search|brain_search|brain_recall|session_recall|rag|fs_glob|glob|list|ls|fs_list|web_search|web|web_fetch|fetch)$/.test(String(name || "").toLowerCase());
  }
  function parseToolSearchRows(name, text) {
    var raw = String(text === undefined || text === null ? "" : text);
    if (!raw.trim()) return null;
    var n = String(name || "").toLowerCase();
    var lines = raw.split(/\r?\n/).map(function (l) { return l.replace(/\s+$/, ""); }).filter(function (l) {
      var t = l.trim();
      return t && !/^…|^\.\.\.|truncated\s+\d+\s+chars/i.test(t);
    });
    if (!lines.length) return null;
    if (/^(fs_grep|grep|search_files|memory_search|brain_search|brain_recall|session_recall|rag)$/.test(n) ||
        /grep|search/.test(n)) {
      var rows = [];
      lines.forEach(function (l) {
        var m = /^([^\s:][^:]*?):(\d+):\s?(.*)$/.exec(l) || /^([^\s:][^:]*?):(\d+)$/.exec(l);
        if (m) rows.push({ path: m[1], line: m[2], text: m[3] || "" });
      });
      if (rows.length) return { kind: "matches", rows: rows };
      if (/^(brain_search|memory_search|brain_recall|session_recall|rag)$/.test(n)) {
        return { kind: "lines", rows: lines.slice(0, 30).map(function (l) { return { text: l }; }) };
      }
      return null;
    }
    if (/^(fs_glob|glob|list|ls|fs_list)$/.test(n)) {
      return { kind: "files", rows: lines.slice(0, 50).map(function (l) { return { path: l.replace(/^[\s•*\-]+/, "") }; }) };
    }
    if (/^(web_search|web|web_fetch|fetch)$/.test(n)) {
      var wrows = lines.filter(function (l) { return /https?:\/\//.test(l); }).map(function (l) { return { path: l.trim() }; });
      if (wrows.length) return { kind: "links", rows: wrows.slice(0, 12) };
    }
    return null;
  }
  function toolResultBadgeText(parsed) {
    if (!parsed || !parsed.rows || !parsed.rows.length) return "";
    var n = parsed.rows.length, en = (_uiLang() === "en");
    if (parsed.kind === "files") return en ? (n + (n === 1 ? " file" : " files")) : (n + (n === 1 ? " fajl" : " fajlova"));
    if (parsed.kind === "links") return en ? (n + (n === 1 ? " link" : " links")) : (n + " linkova");
    return en ? (n + (n === 1 ? " hit" : " hits")) : (n + " rez.");
  }
  function renderToolCard(t) {
    try { window.__renderToolCard = renderToolCard; } catch (eT0) {}  // TEST_HOOK_TOOLCARD_V1
    var name = (t && (t.tool || t.name || t.action)) || "tool";
    var _tcat = toolCategory(String(name));
    var args0 = t && (t.args !== undefined ? t.args : (t.input !== undefined ? t.input : t.arguments));
    var denied0 = toolDeniedFlag(t);
    var ok = !(t && (t.ok === false || denied0));
    var dur = toolDurationText(t);
    /* TOOLCARD_FINAL_V1 (2026-12-04): kartica nikad ne smije ostati u "run" stanju. */
    var _hasEnd = !!(t && typeof t === "object" &&
      (t.ok !== undefined || t.duration_ms !== undefined || t.ms !== undefined ||
       t.duration_s !== undefined || t.text !== undefined || denied0));
    var _cardSid = String((t && t.sid) || (typeof getSid === "function" ? getSid() : "") || "");
    var card = el("div", "tool-card cat-" + _tcat + (_hasEnd ? (ok ? " ok" : " err") : " run"));
    try { card.setAttribute("data-cat", _tcat); card.setAttribute("data-tool", String(name)); } catch (eDCat) {}
    var head = el("button", "tool-head");
    head.type = "button";
    head.setAttribute("aria-expanded", "false");
    var arrow = el("span", "tw", "▸");
    head.appendChild(arrow);
    var dot = el("span", "tool-dot " + (_hasEnd ? (ok ? "ok" : "err") : "run"), "");
    dot.setAttribute("aria-hidden", "true");
    dot.style.display = "inline-block";
    dot.style.width = "6px";
    dot.style.height = "6px";
    dot.style.borderRadius = "50%";
    dot.style.flex = "0 0 auto";
    dot.style.background = _hasEnd ? (ok ? "var(--ok, var(--acc, #2ea043))" : "var(--err, #e5484d)") : "var(--muted, #8b949e)";
    head.appendChild(dot);
    head.appendChild(el("span", "tool-name", String(name)));
    var pvEl = el("span", "tool-preview", toolArgsOneLiner(name, args0, t));
    pvEl.style.flex = "1 1 auto";
    pvEl.style.minWidth = "0";
    pvEl.style.overflow = "hidden";
    pvEl.style.textOverflow = "ellipsis";
    pvEl.style.whiteSpace = "nowrap";
    pvEl.style.color = "var(--muted, #8b949e)";
    pvEl.style.fontSize = "11px";
    head.appendChild(pvEl);
    var resBadge = el("span", "tool-badge", "");
    resBadge.hidden = true;
    head.appendChild(resBadge);
    var durEl = el("span", "tool-dur", dur);
    head.appendChild(durEl);
    var st = el("span", "tool-status " + (_hasEnd ? (ok ? "ok" : "err") : "run"), _hasEnd ? (ok ? "✓" : "✕") : "…");
    st.setAttribute("title", _hasEnd ? (ok ? "ok" : "err") : "in progress");
    head.appendChild(st);
    card.appendChild(head);
    card.__done = function (okNow, info) {
      var fok = okNow !== false;
      var _catKeep = card.getAttribute("data-cat") || _tcat || "other";
      card.className = "tool-card cat-" + _catKeep + " " + (fok ? "ok" : "err");
      st.className = "tool-status " + (fok ? "ok" : "err");
      st.textContent = fok ? "✓" : "✕";
      st.setAttribute("title", fok ? "ok" : "err");
      dot.className = "tool-dot " + (fok ? "ok" : "err");
      try { dot.style.background = fok ? "var(--ok, var(--acc, #2ea043))" : "var(--err, #e5484d)"; } catch (eDOT) {}
      if (info && info.interrupted) card.setAttribute("title", "stopped before result");
      return card;
    };
    if (!_hasEnd) {
      card.className = "tool-card run";           /* u toku: spinner do zavrsetka turna */
      st.textContent = "…";
      try { window.__pendingToolCards.push(card); } catch (eTP) { window.__pendingToolCards = [card]; }
    }
    var body = el("div", "tool-body");
    body.hidden = true;
    body.id = "toolbody-" + (++_toolSeq);
    head.setAttribute("aria-controls", body.id);
    head.onclick = function () {
      body.hidden = !body.hidden;
      head.setAttribute("aria-expanded", body.hidden ? "false" : "true");
      arrow.textContent = body.hidden ? "▸" : "▾";
    };
    function fillBody(tNow) {
      body.textContent = "";
      var args = args0;
      var res = toolResultText(tNow);
      if (args !== undefined && args !== null) {
        body.appendChild(el("div", "tool-label", "args"));
        var pre = el("pre");
        pre.appendChild(el("code", null, toolArgsText(args)));
        body.appendChild(pre);
      }
      var diff = tNow && (tNow.diff || tNow.patch);
      var diffText = "";
      if (diff) diffText = diffTextOf(diff);
      else if (args && typeof args === "object" && (args.old_string !== undefined || args.new_string !== undefined)) {
        diffText = diffTextOf({ before: args.old_string || "", after: args.new_string || "" });
      }
      if (diffText) {
        body.appendChild(el("div", "tool-label", "diff"));
        body.appendChild(renderUnifiedDiff(diffText, 200));
        var dpath = "";
        if (args && typeof args === "object") dpath = args.path || args.file || args.filepath || "";
        if (!dpath && tNow) dpath = tNow.path || tNow.file || "";
        var dbtn = el("button", "tool-diffbtn", "Show change");  /* IDE_DIFF_BTN_V1 */
        dbtn.type = "button";
        dbtn.setAttribute("aria-label", "Show change in browser");
        dbtn.onclick = function () {
          openDiffModal({ title: String(name) + " · change", files: splitUnifiedDiff(diffText), path: dpath, opener: dbtn });
        };
        body.appendChild(dbtn);
      }
      if (res !== undefined && res !== null && res !== "") {
        var _parsed = isSearchTool(name) ? parseToolSearchRows(name, res) : null;
        var _btext = toolResultBadgeText(_parsed);
        if (resBadge) { resBadge.textContent = _btext; resBadge.hidden = !_btext; }
        body.appendChild(el("div", "tool-label", _uiLang() === "en" ? "results" : "rezultati"));
        if (_parsed && _parsed.rows && _parsed.rows.length) {
          var _slist = el("div", "tool-search-list");
          _parsed.rows.slice(0, 16).forEach(function (row) {
            var rEl = el("div", "tool-search-row");
            if (row.path) rEl.appendChild(el("span", "ts-path", row.path));
            if (row.line) rEl.appendChild(el("span", "ts-line", ":" + row.line));
            if (row.text) rEl.appendChild(el("span", "ts-text", row.text));
            rEl.title = (row.path || "") + (row.line ? ":" + row.line : "") + (row.text ? "  " + row.text : "");
            _slist.appendChild(rEl);
          });
          if (_parsed.rows.length > 16) {
            _slist.appendChild(el("div", "tool-search-more", "+" + (_parsed.rows.length - 16) + " …"));
          }
          body.appendChild(_slist);
        } else {
          if (resBadge && !resBadge.hidden) resBadge.hidden = true;
          var pre2 = el("pre");
          pre2.appendChild(el("code", null, truncToolText(res, 4000)));
          body.appendChild(pre2);
        }
      }
      var aid = tNow && (tNow.approval_id || (tNow.approval && tNow.approval.id));
      if (aid) {
        var acts = el("div", "tool-actions");
        var fbPath = null;
        if (args && typeof args === "object") fbPath = args.path || args.file || args.filepath || null;
        if (!fbPath && tNow) fbPath = tNow.path || tNow.file || null;
        var fbMeta = { tool: String(name), path: fbPath, sid: _cardSid };
        var okb = el("button", null, "Approve");
        okb.type = "button";
        okb.onclick = function () { decide(aid, "approve", acts, fbMeta); };
        var nob = el("button", null, "Reject");
        nob.type = "button";
        nob.onclick = function () { decide(aid, "deny", acts, fbMeta); };
        acts.appendChild(okb); acts.appendChild(nob);
        body.appendChild(acts);
      }
    }
    fillBody(t);
    card.__result = function (d) {
      if (!d) return card;
      var ok2 = !(d.ok === false || toolDeniedFlag(d));
      card.__done(ok2);
      var dur2 = toolDurationText(d);
      if (dur2) durEl.textContent = dur2;
      if (typeof d.preview === "string" && d.preview && !pvEl.textContent) pvEl.textContent = d.preview;
      try { var _lvOld = card.querySelector(".tool-live"); if (_lvOld && _lvOld.parentNode) _lvOld.parentNode.removeChild(_lvOld); } catch (eLV0) {}
      fillBody(d);
      return card;
    };
    card.appendChild(body);
    return card;
  }
  /* TOOLCARD_FINAL_V1: at end of turn all remaining cards -> ok/err (never spinner). */
  function finalizeToolCards(ok) {
    var list = [];
    try { list = window.__pendingToolCards || []; } catch (e) { list = []; }
    var keep = [];
    list.forEach(function (c) {
      try {
        if (!c || !c.isConnected) return;
        if (!/\btool-card run\b/.test(String(c.className || ""))) return;
        if (typeof c.__done === "function") c.__done(ok !== false, { interrupted: ok === false });
      } catch (e2) {
        try { keep.push(c); } catch (e3) {}
      }
    });
    try { window.__pendingToolCards = keep; } catch (e4) {}
  }
  /* PLAN_CARD_V2: polished approval card (ExitPlanMode parity) with lazy markdown preview, execute/reject actions. */
  function renderPlanCard(wrap, planId, planPath) {
    try {
      var box = el("div", "plan-card");
      box.setAttribute("data-plan-id", String(planId || ""));

      var head = el("div", "plan-head");
      var icon = el("span", "plan-icon", "◈");
      icon.setAttribute("aria-hidden", "true");
      head.appendChild(icon);
      var title = el("span", "plan-title", _uiT("Plan ready", "Plan spreman"));
      head.appendChild(title);
      var status = el("span", "plan-status", _uiT("Awaiting approval", "Čeka odobrenje"));
      status.setAttribute("role", "status");
      status.setAttribute("aria-live", "polite");
      head.appendChild(status);
      box.appendChild(head);

      function setStatus(msg, kind) {
        status.textContent = String(msg || "");
        status.className = "plan-status" + (kind ? " " + kind : "");
      }

      if (planPath) {
        var pathEl = el("div", "plan-path", String(planPath));
        pathEl.title = String(planPath);
        box.appendChild(pathEl);
      }

      var det = el("details", "plan-details");
      var sum = el("summary", null, _uiT("View plan", "Prikaži plan"));
      det.appendChild(sum);
      var pre = el("pre", "plan-body");
      pre.textContent = "";
      det.appendChild(pre);
      var planLoaded = false, planLoading = false;
      function loadPlan() {
        if (planLoaded || planLoading) return;
        planLoading = true;
        pre.textContent = _uiT("Loading plan…", "Učitavam plan…");
        fetchJSON("/plan/" + encodeURIComponent(planId), { timeout: 6000 }).then(function (j) {
          planLoading = false;
          if (!j || j.ok === false) throw new Error((j && j.err) || "plan unavailable");
          var raw = String(j.plan || "");
          var txt = raw.length > 16000 ? raw.slice(0, 15999) + "…" : raw;
          planLoaded = true;
          pre.className = "plan-body";
          pre.textContent = txt || _uiT("(empty plan)", "(prazan plan)");
        }).catch(function () {
          planLoading = false;
          pre.className = "plan-body err";
          pre.textContent = _uiT("Plan preview unavailable", "Prikaz plana nije dostupan");
        });
      }
      det.addEventListener("toggle", function () { if (det.open) loadPlan(); });
      box.appendChild(det);

      var row = el("div", "plan-actions");
      var ok = el("button", "btn primary plan-btn plan-btn-primary", _uiT("Execute plan", "Izvrši plan"));
      ok.type = "button";
      var keep = el("button", "btn secondary plan-btn plan-btn-secondary", _uiT("Keep planning", "Nastavi planiranje"));
      keep.type = "button";
      row.appendChild(ok);
      row.appendChild(keep);
      box.appendChild(row);

      var busy = false, noteShown = false;
      function setBusy(on) {
        busy = !!on;
        ok.disabled = !!on;
        keep.disabled = !!on;
      }
      function fallbackNote() {
        if (noteShown) return;
        noteShown = true;
        try {
          row.style.display = "none";
          var n = el("div", "plan-note muted", _uiT("Plan approved — send a message to execute it.", "Plan odobren — pošalji poruku da se izvrši."));
          box.appendChild(n);
        } catch (eFN) {}
      }

      ok.onclick = function () {
        if (busy) return;
        setBusy(true);
        setStatus(_uiT("Approving…", "Odobravam…"), "busy");
        fetchJSON("/plan/" + encodeURIComponent(planId) + "/build", {
          method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ sid: getSid() }), timeout: 15000
        }).then(function (j) {
          if (!j || j.ok === false) throw new Error((j && j.err) || "approve failed");
          box.classList.add("approved");
          setStatus(_uiT("Plan approved ✓ — executing…", "Plan odobren ✓ — izvršavam…"), "ok");
          ok.disabled = true; keep.disabled = true;
          try { row.style.display = "none"; } catch (eH) {}
          setTimeout(function () {
            try {
              if (typeof send === "function") {
                var r = send(_uiT("Execute the approved plan now.", "Izvrši odobreni plan sada."), getSid(), [], {});
                if (r && typeof r.catch === "function") r.catch(function () { fallbackNote(); });
              } else {
                fallbackNote();
              }
            } catch (eS) { fallbackNote(); }
          }, 40);
        }).catch(function (e) {
          setBusy(false);
          setStatus(_uiT("Error: ", "Greška: ") + (((e && e.message) || "failed")), "err");
        });
      };

      keep.onclick = function () {
        if (busy) return;
        setBusy(true);
        setStatus(_uiT("Keeping plan mode…", "Zadržavam plan režim…"), "busy");
        fetchJSON("/plan/" + encodeURIComponent(planId) + "/reject", {
          method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ sid: getSid() }), timeout: 15000
        }).then(function (j) {
          if (!j || j.ok === false) throw new Error((j && j.err) || "reject failed");
          box.classList.add("rejected");
          setStatus(_uiT("Stayed in plan mode — refine the request.", "Ostajem u plan režimu — preciziraj zahtjev."), "muted");
          ok.disabled = true; keep.disabled = true;
          try {
            while (row.firstChild) row.removeChild(row.firstChild);
            row.appendChild(el("span", "plan-note muted", _uiT("Plan not executed — keep refining in plan mode.", "Plan nije izvršen — nastavi precizirati u plan režimu.")));
          } catch (eR) { try { row.style.display = "none"; } catch (eR2) {} }
        }).catch(function (e) {
          setBusy(false);
          setStatus(_uiT("Error: ", "Greška: ") + (((e && e.message) || "failed")), "err");
        });
      };

      wrap.appendChild(box);
    } catch (e) {}
  }

  function renderDiffCard(d) {
    try { window.__renderDiffCard = renderDiffCard; } catch (e0) {}  // TEST_HOOK_DIFF_V1
    /* DIFF_CARD_V1: card like in Cursor/opencode — +N/-M per file, short diff, actions. */
    var _dok = !(d && (d.ok === false || toolDeniedFlag(d)));
    var card = el("div", "diff-card" + (_dok ? "" : " err"));
    var head = el("div", "diff-h");
    var tname = String((d && (d.name || d.tool || d.action)) || "tool");
    head.appendChild(el("span", "diff-tool", tname));
    var _dstat = el("span", "tool-status " + (_dok ? "ok" : "err"), _dok ? "✓" : "✕");
    head.appendChild(_dstat);
    var _ddur = toolDurationText(d);
    if (_ddur) head.appendChild(el("span", "tool-dur", _ddur));
    var files = (d && Array.isArray(d.diff_files)) ? d.diff_files : [];
    var fl = el("span", "diff-files");
    if (files.length) {
      files.forEach(function (f) {
        var item = el("button", "diff-file");
        item.type = "button";
        item.setAttribute("aria-label", "Show file change " + String(f.path || "?"));
        item.onclick = function () {
          openDiffModal({ title: tname + " · change", files: splitUnifiedDiff(String(d && d.diff || "")), path: String(f.path || ""), opener: item });
        };
        item.appendChild(el("span", "diff-path", String(f.path || "?")));
        var st = el("span", "diff-stat");
        st.appendChild(el("span", "add", "+" + Number(f.add || 0)));
        st.appendChild(el("span", "del", "−" + Number(f.del || 0)));
        item.appendChild(st);
        item.title = String(f.path || "");
        fl.appendChild(item);
      });
    } else {
      fl.appendChild(el("span", "diff-path", "diff"));
    }
    head.appendChild(fl);
    card.appendChild(head);
    var _dmsg = toolResultText(d);
    if (_dmsg) {
      var _dmb = el("div", "diff-msg" + (_dok ? "" : " err"), truncToolText(_dmsg, 600));
      _dmb.style.cssText = "font-size:11px;color:var(--muted,#8b949e);padding:2px 10px 4px;white-space:pre-wrap;" + (_dok ? "" : "color:var(--err,#e5484d);");
      card.appendChild(_dmb);
    }

    var pre = renderUnifiedDiff(String(d && d.diff || ""), 280);  /* IDE_DIFF_NUMS_V1 */
    card.appendChild(pre);

    var foot = el("div", "diff-f");
    var openb = el("button", "diff-open", "Show change");
    openb.type = "button";
    openb.setAttribute("aria-label", "Open diff in browser");
    openb.onclick = function () {
      openDiffModal({ title: tname + " · change", files: splitUnifiedDiff(String(d && d.diff || "")), opener: openb });
    };
    foot.appendChild(openb);
    var ok = el("button", "diff-accept", "Accept all");
    ok.type = "button";
    var _pending = !!(d && (d.pending === true || d.dry_run === true || d.applied === false));
    ok.title = _pending ? "Apply diff to disk (POST /change/apply)" : "Change already applied by tool";
    if (!_pending) {
      ok.textContent = "Already applied";
      ok.disabled = true;
    }
    ok.onclick = function () {
      ok.disabled = true;
      ok.textContent = "Applying…";
      fetchJSON("/change/apply", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ patch: String(d && d.diff || "") })
      }).then(function (r) {
        card.classList.add("accepted");
        ok.textContent = "Applied ✓";
        ok.title = (r && r.backup) ? ("backup: " + r.backup) : "primijenjeno";
      }).catch(function (e) {
        ok.disabled = false;
        ok.textContent = "Not applied";
        ok.title = e && e.message ? e.message : "error";
      });
    };
    var cp = el("button", "diff-copy", "Copy diff");
    cp.type = "button";
    cp.onclick = function () {
      var done = copyText(String(d && d.diff || ""));
      cp.textContent = done ? "Copied ✓" : "Copy failed";
      setTimeout(function () { cp.textContent = "Copy diff"; }, 1400);
    };
    foot.appendChild(ok);
    foot.appendChild(cp);
    card.appendChild(foot);
    return card;
  }
  function renderDiffText(text) {
    return renderUnifiedDiff(text, 0);
  }
  function renderDiffLines(oldStr, newStr) {
    var box = el("div", "diff");
    var a = String(oldStr || "").split("\n");
    var b = String(newStr || "").split("\n");
    var ops;
    if (a.length * b.length > 160000) {
      ops = a.map(function (l) { return "-" + l; }).concat(b.map(function (l) { return "+" + l; }));
    } else {
      ops = diffLines(a, b);
    }
    ops.forEach(function (line) {
      var cls = "diff-ctx";
      if (line.charAt(0) === "+") cls = "diff-add";
      else if (line.charAt(0) === "-") cls = "diff-del";
      box.appendChild(el("div", "diff-line " + cls, line));
    });
    return box;
  }
  function diffLines(a, b) {
    var n = a.length, m = b.length, dp = [], i, j;
    for (i = 0; i <= n; i++) { dp[i] = []; for (j = 0; j <= m; j++) dp[i][j] = 0; }
    for (i = n - 1; i >= 0; i--) {
      for (j = m - 1; j >= 0; j--) {
        dp[i][j] = a[i] === b[j] ? dp[i + 1][j + 1] + 1 : Math.max(dp[i + 1][j], dp[i][j + 1]);
      }
    }
    var out = [];
    i = 0; j = 0;
    while (i < n && j < m) {
      if (a[i] === b[j]) { out.push(" " + a[i]); i++; j++; }
      else if (dp[i + 1][j] >= dp[i][j + 1]) { out.push("-" + a[i]); i++; }
      else { out.push("+" + b[j]); j++; }
    }
    while (i < n) { out.push("-" + a[i]); i++; }
    while (j < m) { out.push("+" + b[j]); j++; }
    return out;
  }
  function findApproval(j) {
    if (!j) return null;
    var hits = [];
    if (j.approval_id) hits.push({ id: j.approval_id, label: "approval" });
    if (j.approval && j.approval.id) hits.push({ id: j.approval.id, label: "approval" });
    if (j.pending && j.pending.id) hits.push({ id: j.pending.id, label: "pending" });
    if (j.pending === true || j.approval_required || j.needs_approval) {
      hits.push({ id: j.id || j.request_id || null, label: "pending" });
    }
    (Array.isArray(j.trajectory) ? j.trajectory : []).forEach(function (t) {
      if (t && (t.approval_id || (t.approval && t.approval.id))) {
        hits.push({ id: t.approval_id || (t.approval && t.approval.id), label: "tool" });
      }
    });
    return hits.length ? hits[0] : null;
  }
  function renderApproval(j, parent) {
    var a = findApproval(j);
    if (!a) return;
    var box = el("div", "approval");
    var mainBtns = [];
    if (a.id) {
      box.appendChild(el("span", null, "Waiting for approval (" + a.label + " " + String(a.id).slice(0, 12) + ")"));
      var ok = el("button", null, "Approve"), no = el("button", null, "Deny");
      ok.type = "button"; no.type = "button";
      ok.onclick = function () { decide(a.id, "approve", box); };
      no.onclick = function () { decide(a.id, "deny", box); };
      box.appendChild(ok); box.appendChild(no);
      mainBtns.push(ok, no);
    } else {
      box.appendChild(el("span", null, "Waiting for approval (no id — use POST /approve with id+sid)"));
    }
    if (j && j.permission_pattern) {  /* PERMISSIONS_UI_V2: quick allow-list buttons */
      var pat = String(j.permission_pattern);
      var stEl = box.querySelector ? box.querySelector(".approval-status") : null;
      if (!stEl) { stEl = el("span", "approval-status"); box.appendChild(stEl); }
      var allowFlow = function (scope) {
        var allBtns = box.querySelectorAll ? Array.prototype.slice.call(box.querySelectorAll("button")) : [];
        allBtns.forEach(function (b) { b.disabled = true; });
        stEl.classList.remove("err", "ok");
        stEl.textContent = _uiT("Saving allow rule…", "Čuvam pravilo…");
        _permPost("/permissions/add", { sid: getSid(), pattern: pat, scope: scope }).then(function (r) {
          if (!r || r.ok === false) {
            var er = new Error((r && r.err) || "failed");
            er.body = r || null;
            throw er;
          }
          var saved = scope === "project"
            ? _uiT("Always allowed", "Uvijek dozvoljeno")
            : _uiT("Allowed for session", "Dozvoljeno za sesiju");
          if (!a.id) { stEl.textContent = saved + " ✓"; stEl.classList.add("ok"); return null; }
          stEl.textContent = saved + " — " + _uiT("approving…", "odobravam…");
          var approveFail = function (e2) {
            mainBtns.forEach(function (b) { b.disabled = false; });
            stEl.classList.add("err");
            stEl.textContent = saved + " — " + _uiT("approval error: ", "greška odobrenja: ") + _permErrText(e2);
          };
          return fetchJSON("/approve", {
            method: "POST", headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ id: a.id, sid: getSid(), action: "approve", decision: "approve" })
          }).then(function (r2) {
            if (!r2 || r2.ok === false) { approveFail(new Error((r2 && r2.err) || "rejected")); return; }
            stEl.classList.add("ok");
            stEl.textContent = saved + " + " + _uiT("approved", "odobreno") + " ✓";
          }, function (e2) { approveFail(e2); });
        }).catch(function (e) {
          allBtns.forEach(function (b) { b.disabled = false; });
          stEl.classList.add("err");
          stEl.textContent = _uiT("Allow error: ", "Greška dozvole: ") + _permErrText(e);
        });
      };
      var bs = el("button", "btn-allow", _uiT("Allow for session", "Dozvoli za sesiju"));
      bs.type = "button";
      bs.title = pat;
      bs.onclick = function () { allowFlow("session"); };
      var ba = el("button", "btn-allow btn-allow-always", _uiT("Always allow", "Uvijek dozvoli"));
      ba.type = "button";
      ba.title = pat + " (" + _uiT("project", "projekat") + ")";
      ba.onclick = function () { allowFlow("project"); };
      box.appendChild(bs); box.appendChild(ba);
    }
    if (parent) parent.appendChild(box); else appendMsg("bot", box);
  }
  function recordFeedback(action, meta) {
    try {
      var F = window.GamaFeedback;
      if (!F || typeof F.record !== "function") return;
      var kind = action === "approve" ? "code_accept" : (action === "deny" ? "code_reject" : "edit");
      F.record(kind, {
        sid: getSid(),
        tool: (meta && meta.tool) || "apply_patch",
        path: (meta && meta.path) || null
      });
    } catch (e) {}
  }
  function decide(id, action, box, meta) {
    if (meta) recordFeedback(action, meta);
    var _decideSid = String((meta && meta.sid) || getSid() || "");
    var _st = box.querySelector ? box.querySelector(".approval-status") : null;
    if (!_st && box.appendChild) { _st = el("span", "approval-status"); box.appendChild(_st); }
    var _btns = box.querySelectorAll ? Array.prototype.slice.call(box.querySelectorAll("button")) : [];
    _btns.forEach(function (b) { b.disabled = true; });
    if (_st) _st.textContent = action + ": sending…";
    fetchJSON("/approve", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ id: id, sid: _decideSid, action: action, decision: action })
    }).then(function (r) {
      if (r && r.ok === false) throw new Error((r && r.err) || "rejected");
      if (_st) _st.textContent = action + ": " + (r && r.ok ? "ok" : "done");  /* APPROVAL_NO_RAW_JSON_V1 */
    }).catch(function (e) {
      _btns.forEach(function (b) { b.disabled = false; });
      if (_st) _st.textContent = action + ", error — " + ((e && e.message) || "failed") + " (retry)";
    });
  }

  /* ---- LIVE_PANELS_V1: bridge between /stream events and live panels ----
     Panels are optional (ui/live-panels.js); everything is guarded so the app works without them. */
  var _live = { timer: null, startedAt: 0, lastStatus: null, ids: {}, starts: {}, seq: 0 };
  function liveHas() {
    try {
      return !!(window.LivePanels && typeof window.LivePanels.isMounted === "function" && window.LivePanels.isMounted());
    } catch (e) { return false; }
  }
  function liveReset() {
    liveStop();
    _live.startedAt = Date.now(); _live.lastStatus = null; _live.ids = {}; _live.starts = {}; _live.seq = 0; _live.lastPhase = "";
    try { if (liveHas() && typeof window.LivePanels.reset === "function") window.LivePanels.reset(); } catch (e) {}
  }
  function liveMount(rootEl) {
    try {
      if (rootEl && window.LivePanels && typeof window.LivePanels.mount === "function") window.LivePanels.mount(rootEl);
    } catch (e) {}
  }
  function liveStop() {
    if (_live.timer) { try { clearInterval(_live.timer); } catch (e) {} _live.timer = null; }
  }
  function livePhase(phase, label) {
    // PHASE_DEDUP_V1 (2026-11-14): /stream moze poslati 'done' i iz finala i iz streama.
    try {
      var ph = String(phase || "");
      if (ph && ph === _live.lastPhase) return;
      _live.lastPhase = ph;
      if (liveHas() && typeof window.LivePanels.setPhase === "function") window.LivePanels.setPhase(ph, label);
    } catch (e) {}
  }
  function liveReason(text) {
    try { if (liveHas() && typeof window.LivePanels.reason === "function") window.LivePanels.reason(String(text || "")); } catch (e) {}
  }
  function liveStatus(text, meta) {
    var _txt = text;
    try {
      if (_uiLang() === "en" && typeof _txt === "string") {  /* LIVE_STATUS_EN_V1 */
        _txt = _txt.replace(/^alat:\s*/i, "tool: ")
          .replace(/\bradi…/g, "working…")
          .replace(/^razmisljam\b/i, "thinking")
          .replace(/^razmišljam\b/i, "thinking");
      }
    } catch (eLSE) {}
    _live.lastStatus = { text: (_txt === "" ? "" : (_txt || "working…")), meta: meta || {} };
    try { if (liveHas() && typeof window.LivePanels.status === "function") window.LivePanels.status(_live.lastStatus.text, _live.lastStatus.meta); } catch (e) {}
    if (!_live.timer) {
      _live.timer = setInterval(function () {
        if (!_live.lastStatus) return;
        var src = _live.lastStatus.meta || {}, mm = {};
        for (var k in src) if (Object.prototype.hasOwnProperty.call(src, k)) mm[k] = src[k];
        mm.elapsed_s = (mm.elapsed_s === undefined || mm.elapsed_s === null)
          ? Math.round((Date.now() - _live.startedAt) / 1000)
          : Number(mm.elapsed_s) + 1;
        _live.lastStatus.meta = mm;
        try { if (liveHas() && typeof window.LivePanels.status === "function") window.LivePanels.status(_live.lastStatus.text, mm); } catch (e) {}
      }, 1000);
    }
  }
  /* THINK_GUARD_V1 + TOOLCARD_FINAL_V1 (2026-12-04): "Razmišljam…" and tool card spinner
     must not remain when the turn is done. One place to close the turn:
     livePhase(done/error) + empty status + stop timer + all "run" cards -> ok/err. */
  function finishTurn(ok, note) {
    var _isStopped = (note === "stopped");
    try { if (typeof updateBgActivity === "function") updateBgActivity(); } catch (eBGA0) {}
    try { setTimeout(function () { if (typeof _uiRevApply === "function") _uiRevApply(); }, 1200); } catch (eUR) {}
    try { setTimeout(function () { try { renderSessionTabs(); } catch (eT0) {} }, 400); } catch (eT1) {}
    try { livePhase((ok === false && !_isStopped) ? "error" : "done"); } catch (e) {}
    try { liveStatus((ok === false && !_isStopped) ? "error" : "", {}); } catch (e) {}
    try { liveStop(); } catch (e) {}
    try {
      if (liveHas() && typeof window.LivePanels.endStatus === "function") {
        window.LivePanels.endStatus(ok !== false || _isStopped);     /* THINK_GUARD_V1: red se sklanja */
      }
    } catch (e0) {}
    try { finalizeToolCards(ok); } catch (e2) {}
    try {
      if (liveHas() && typeof window.LivePanels.finishRunning === "function") {
        window.LivePanels.finishRunning(ok !== false || _isStopped, note);
      }
    } catch (e3) {}
  }
  function liveToolStart(d) {
    var name = String((d && (d.name || d.tool || d.action)) || "tool");
    var args = d ? (d.args !== undefined && d.args !== null ? d.args : (d.input !== undefined ? d.input : d.arguments)) : undefined;
    if (d && d.ts !== undefined) _live.starts[name] = Number(d.ts);
    var newId = null;
    try { if (liveHas() && typeof window.LivePanels.toolStart === "function") newId = window.LivePanels.toolStart(name, args, d); } catch (e) {}
    if (newId === undefined || newId === null) newId = "live-" + (++_live.seq);
    _live.ids[name] = newId;
    if (d && d.id !== undefined && d.id !== null) _live.ids["id:" + d.id] = newId;
    return newId;
  }
  function liveToolEnd(d) {
    var name = String((d && (d.name || d.tool || d.action)) || "tool");
    var id = (d && d.id !== undefined && d.id !== null) ? _live.ids["id:" + d.id] : null;
    if (id === undefined || id === null) id = _live.ids[name];
    if (id === undefined || id === null) { id = "live-" + (++_live.seq); _live.ids[name] = id; }
    var ms = d ? d.ms : undefined;
    if (ms === undefined && d && d.duration_ms !== undefined) ms = d.duration_ms;
    if (ms === undefined && d && d.ts !== undefined && _live.starts[name] !== undefined) {
      ms = Math.max(0, (Number(d.ts) - Number(_live.starts[name])) * 1000);
    }
    try { if (liveHas() && typeof window.LivePanels.toolEnd === "function") window.LivePanels.toolEnd(id, !(d && d.ok === false), d ? d.text : "", ms); } catch (e) {}
    delete _live.ids[name];
    delete _live.starts[name];
  }

  /* PLAN_PANEL_V1 + DIFF_VIEW_V1 + UNDO_V1 (2026-11-24) */
  var _plan = { n: 0, running: {}, done: 0, box: null, list: null };
  function planEnsure() {
    if (_plan.box && document.body.contains(_plan.box)) return _plan.box;
    var box = el("div", "plan-panel"); box.id = "planPanel"; box.hidden = true;
    var head = el("div", "pp-head", "Steps");
    _plan.list = el("div", "pp-list");
    box.appendChild(head); box.appendChild(_plan.list);
    var host = $("log") || document.body;
    host.appendChild(box);  /* PLAN_PANEL_INFLOW_V1: on mobile it's in flow (doesn't overlap messages) */
    _plan.box = box;
    return box;
  }
  function planReset() {
    _plan.n = 0; _plan.running = {}; _plan.done = 0;
    if (_plan.list) _plan.list.textContent = "";   /* NO_INNERHTML_V1: test_no_innerhtml */
    if (_plan.box) _plan.box.hidden = true;
  }
  function planStart(d) {
    var name = String((d && (d.name || d.tool)) || "tool");
    var key = String((d && d.id !== undefined && d.id !== null) ? ("id:" + d.id) : name);
    var id = "pp-" + (++_plan.n);
    var row = el("div", "pp-row run"); row.id = id;
    row.appendChild(el("span", "pp-ic", "•"));
    row.appendChild(el("span", "pp-name", name));
    var pv = String((d && d.preview) || "");
    if (pv) row.appendChild(el("span", "pp-pv", pv.slice(0, 90)));
    planEnsure();
    _plan.list.appendChild(row);
    _plan.box.hidden = false;
    _plan.running[key] = id;
    return id;
  }
  function planEnd(d) {
    var name = String((d && (d.name || d.tool)) || "tool");
    var key = (d && d.id !== undefined && d.id !== null) ? ("id:" + d.id) : name;
    var id = _plan.running[key];
    if (!id) { var ks = Object.keys(_plan.running); if (ks.length) { id = _plan.running[ks[ks.length - 1]]; delete _plan.running[ks[ks.length - 1]]; } }
    else delete _plan.running[key];
    if (!id) return;
    var row = document.getElementById(id); if (!row) return;
    row.classList.remove("run");
    var good = !(d && d.ok === false);
    row.classList.add(good ? "ok" : "bad");
    row.querySelector(".pp-ic").textContent = good ? "✓" : "✗";
    if (d && d.ms !== undefined) row.appendChild(el("span", "pp-ms", Math.round(Number(d.ms)) + " ms"));
    if (good) _plan.done++;
  }
  var _pendingSeen = {};
  function loadPendingEdits(sid, force) {
    sid = String(sid || getSid() || "");
    if (!sid || !token()) return;
    if (!force && !_pendingSeen[sid]) return;  /* PENDING_EDITS_ON_DEMAND_V1 */
    fetchJSON("/pending_edits?sid=" + encodeURIComponent(sid), { timeout: 5000 }).then(function (j) {
      if (getSid() !== sid || !j || !j.ok || !Array.isArray(j.items)) return;
      j.items.forEach(function (d) { try { renderPending(d); } catch (ePE) {} });
    }).catch(function () {});
  }
  function notifyNeedsInput(path) {
    try {
      if (document.hidden && typeof Notification !== "undefined" && Notification.permission === "granted") {
        var _o = { body: "Approval needed: " + String(path || "edit"), tag: "gamacode-input-" + String(path || "") };
        if (navigator.serviceWorker && navigator.serviceWorker.ready) {
          navigator.serviceWorker.ready.then(function (reg) { try { reg.showNotification("GAMACODE needs your input", _o); } catch (e1) {} }).catch(function () {});
        } else new Notification("GAMACODE needs your input", _o);
      }
    } catch (eNI) {}
  }
  function renderPending(d) {
    if (!d || !d.id) return;
    try { if (!document.getElementById("pend-" + String(d.id))) notifyNeedsInput(d.path || d.cmd || "edit"); } catch (eNI0) {}
    var _pendingSid = String(getSid() || "");
    var _pid = "pend-" + String(d.id);
    var _ex = document.getElementById(_pid);
    if (_ex) {  // PENDING_DEDUPE_V1: isti id -> update kartice, ne dupliraj
      try {
        var _t = _ex.querySelector(".pending-title");
        if (_t) _t.textContent = "Waiting for approval: " + String(d.path || "");
        var _p = _ex.querySelector(".diff-pre");
        if (_p && d.diff) {
          _p.textContent = "";
          String(d.diff).split("\n").forEach(function (ln) {
            var sp = el("span", ln.charAt(0) === "+" ? "dl add" : (ln.charAt(0) === "-" ? "dl del" : "dl ctx"));
            sp.textContent = ln + "\n"; _p.appendChild(sp);
          });
        }
      } catch (eU) {}
      return;
    }
    var wrap = el("div", "bubble pending-wrap"); wrap.id = _pid;
    wrap.appendChild(el("div", "pending-title", "Waiting for approval: " + String(d.path || "")));
    if (d.cmd) wrap.appendChild(el("div", "pending-cmd", "$ " + String(d.cmd)));
    try { var _pp = $("planPanel"); if (_pp) _pp.hidden = true; } catch (eP) {}
    if (d.diff) {
      var det = el("details", "diff-card"); det.open = false;  /* OPENCODE_CHANGES_COLLAPSED_V1 */
      var sum = el("summary", "diff-sum", "diff");
      var pre = el("pre", "diff-pre");
      String(d.diff).split("\n").forEach(function (ln) {
        var sp = el("span", ln.charAt(0) === "+" ? "dl add" : (ln.charAt(0) === "-" ? "dl del" : "dl ctx"));
        sp.textContent = ln + "\n"; pre.appendChild(sp);
      });
      det.appendChild(sum); det.appendChild(pre); wrap.appendChild(det);
    }
    var bar = el("div", "pending-bar");
    var ok = el("button", "pending-ok", "Allow once");
    var sess = el("button", "pending-ok", "Allow for session");       // PERMISSIONS_ALLOW_V1
    var always = el("button", "pending-ok", "Always for this pattern"); // PERMISSIONS_ALLOW_V1
    var no = el("button", "pending-no", "Deny");
    var pfx = ""; try { pfx = String(location.pathname || "").replace(/\/ui.*$/, ""); } catch (e0) {}
    function send(allow, scope) {
      var body = { id: d.id, allow: allow };
      if (scope) body.scope = scope;  // session|project (approve_edit -> /permissions/add)
      body.sid = _pendingSid;  // APPROVAL_SID_V1: sid from card creation, not click time
      ok.disabled = true; sess.disabled = true; always.disabled = true; no.disabled = true;
      fetchJSON(pfx + "/approve_edit", { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body), timeout: 20000 })
        .then(function (r) {
          if (!r || !r.ok) throw new Error((r && r.err) || "approval rejected");
          var tag = scope === "session" ? " (allowed for session)" :
                    (scope === "project" ? " (always for pattern)" : "");
          appendMsg("bot", el("div", "bubble muted", (allow ? "Approved: " : "Denied: ") + String(d.path || "") + tag));
          bar.remove();
        }).catch(function (e) {
          ok.disabled = false; sess.disabled = false; always.disabled = false; no.disabled = false;
          if (typeof showToast === "function") showToast("Approval failed (retry): " + e.message);
        });
    }
    ok.addEventListener("click", function () { send(true); });
    sess.addEventListener("click", function () { send(true, "session"); });
    always.addEventListener("click", function () { send(true, "project"); });
    no.addEventListener("click", function () { send(false); });
    bar.appendChild(ok);
    if (d.cmd || d.kind === "cmd" || d.path) { bar.appendChild(sess); bar.appendChild(always); }
    bar.appendChild(no); wrap.appendChild(bar);
    appendMsg("bot", wrap);
  }

  /* OPENCODE_CHANGES_V1: gama_diff events are collected per turn by file path (deduped,
     latest diff wins) and shown ONCE as a compact "N changed files +A −R ▸" collapsible
     after the turn finishes — never as a stream of big duplicate cards in the log. */
  function collectTurnDiff(d, sid) {
    try {
      if (!d || !d.diff) return;
      var _sid = String(sid || d.sid || getSid() || "");
      var w = _liveTurnWrap(_sid);
      if (!w || (w.dataset && w.dataset.finalized === "1")) {
        var box = $("log"); if (!box) return;
        w = box.querySelector(".msg.bot:last-of-type");
      }
      if (!w) return;
      w.__diffs = w.__diffs || {};
      var path = String(d.path || d.file || "change");
      var diffStr = String(d.diff || "");
      var prev = w.__diffs[path];
      if (prev && prev.diff === diffStr) return;  /* duplicate/replayed gama_diff */
      var added = Number(d.added), removed = Number(d.removed);
      if (d.added === undefined || d.added === null || !isFinite(added)) {
        added = diffStr.split("\n").filter(function (l) { return l.charAt(0) === "+" && !/^\+\+\+/.test(l); }).length;
      }
      if (d.removed === undefined || d.removed === null || !isFinite(removed)) {
        removed = diffStr.split("\n").filter(function (l) { return l.charAt(0) === "-" && !/^---/.test(l); }).length;
      }
      w.__diffs[path] = { path: path, diff: diffStr, added: added || 0, removed: removed || 0, ts: Date.now() };
      if (w.dataset && w.dataset.finalized === "1") renderTurnChanges(w);
    } catch (eCTD) {}
  }
  function renderTurnChanges(wrap) {
    try {
      if (!wrap || !wrap.__diffs) return;
      var keys = Object.keys(wrap.__diffs).filter(function (k) {
        var r = wrap.__diffs[k];
        return r && r.diff && String(r.diff).trim();
      });
      if (!keys.length) return;
      var old = wrap.querySelector ? wrap.querySelector(".turn-changes") : null;
      if (old && old.parentNode) old.parentNode.removeChild(old);
      var totalAdd = 0, totalRem = 0;
      keys.forEach(function (k) { totalAdd += Number(wrap.__diffs[k].added) || 0; totalRem += Number(wrap.__diffs[k].removed) || 0; });
      var en = (_uiLang() === "en");
      var n = keys.length;
      var det = el("details", "turn-changes");
      det.open = false;
      var sum = el("summary", "turn-changes-sum");
      sum.appendChild(el("span", "tc-label", en
        ? (n + (n === 1 ? " changed file" : " changed files"))
        : (n + (n === 1 ? " izmijenjen fajl" : " izmijenjena fajla"))));
      sum.appendChild(el("span", "tc-add", "+" + totalAdd));
      sum.appendChild(el("span", "tc-del", "−" + totalRem));
      det.appendChild(sum);
      var list = el("div", "turn-changes-list");
      keys.slice(0, 12).forEach(function (k) {
        var r = wrap.__diffs[k];
        var row = el("button", "turn-change-row");
        row.type = "button";
        row.appendChild(el("span", "tc-path", r.path));
        row.appendChild(el("span", "tc-add", "+" + (r.added || 0)));
        row.appendChild(el("span", "tc-del", "−" + (r.removed || 0)));
        row.onclick = function (ev) {
          if (ev && ev.preventDefault) ev.preventDefault();
          try { openDiffModal({ title: r.path, files: splitUnifiedDiff(r.diff), path: r.path, opener: row }); } catch (eODM) {}
        };
        list.appendChild(row);
      });
      if (keys.length > 12) list.appendChild(el("div", "turn-changes-more", "+" + (keys.length - 12) + " …"));
      det.appendChild(list);
      try {
        var meta = wrap.querySelector ? wrap.querySelector(".meta") : null;
        if (meta && meta.parentNode === wrap) wrap.insertBefore(det, meta);
        else wrap.appendChild(det);
      } catch (eInsTC) { wrap.appendChild(det); }
    } catch (eRTC) {}
  }
  function initUndoEdit() {
    var b = $("undoEditBtn");
    if (!b) return;
    b.addEventListener("click", function (ev) {
      var payload = { n: 1 };
      try { payload.sid = getSid(); } catch (eS) {}
      if (!payload.sid) { if (typeof showToast === "function") showToast("No session to undo"); return; }
      if (ev && ev.shiftKey) payload.all = true;
      var _upfx = "";
      try { _upfx = String(location.pathname || "").replace(/\/ui.*$/, ""); } catch (eU) { _upfx = ""; }
      fetchJSON(_upfx + "/undo_edit", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload), timeout: 20000
      }).then(function (r) {
        if (r && r.ok) {
          appendMsg("bot", el("div", "bubble muted", "Undo: reverted " + (r.count || 0) + " file(s): " + (r.restored || []).join(", ")));
          if (typeof showToast === "function") showToast("Undo ok — " + (r.count || 0) + " file(s)");
        } else {
          if (typeof showToast === "function") showToast("Undo: " + ((r && r.err) || "no changes"));
        }
      }).catch(function (e) { if (typeof showToast === "function") showToast("Undo error: " + e.message); });
    });
  }

  /* ---- streaming ---- */
  /* SESSION_STATE_V1: each session owns its turn/stream/queue state, so two sessions
     can run at the same time and switching tabs never kills the other turn. */
  var _SESS = {};
  var _LIVE_TURN_WRAPS = {};
  var _TURN_DIFFS_BY_SID = {};  /* OPENCODE_CHANGES_V1: keep per-turn changed-file summary across history refresh */
  function _liveTurnWrap(sid) {
    try { return _LIVE_TURN_WRAPS[String(sid || "")] || null; } catch (e) { return null; }
  }
  function _sess(sid) {
    sid = String(sid || (typeof getSid === "function" ? getSid() : "") || "default");
    var o = _SESS[sid];
    if (!o) { o = { sending: false, remoteActive: false, seq: 0, abort: null, es: null, queue: _queueLoad(sid), paused: false, dirty: false }; _SESS[sid] = o; }
    else if (!Array.isArray(o.queue)) { o.queue = _queueLoad(sid); }
    return o;
  }
  function _curSess() { return _sess(getSid()); }
  function closeStream(sid) {
    try {
      var st = _sess(sid || getSid());
      try { if (st._sseTimer) { clearTimeout(st._sseTimer); st._sseTimer = null; } } catch (eT0) {}
      if (st.es) { st.es.close(); st.es = null; } st._streamResume = null;
    } catch (e) {}
  }
  function _resumeActiveStream(sid) {
    try {
      var st = _sess(sid || getSid());
      if (!st || st.es || st.streamDone || !(st.sending || st.remoteActive)) return false;
      try { if (st._sseTimer) { clearTimeout(st._sseTimer); st._sseTimer = null; } } catch (eT1) {}
      if (typeof st._streamResume === "function") {
        st._sseRetries = 0;
        st._streamResume();
        return true;
      }
    } catch (eRAS) {}
    return false;
  }
  function syncComposerState() {
    var st = _curSess();
    var busy = !!(st.sending || st.es || st.remoteActive);
    try { showStop(busy); } catch (eS0) {}
    try { setSendBusy(busy); } catch (eS1) {}
    try { renderQueueChip(); } catch (eS2) {}
  }
  function clearStreamingCursors() {
    try {
      var cs = document.querySelectorAll("#log .streaming-cursor");
      for (var i = 0; i < cs.length; i++) { try { if (cs[i].parentNode) cs[i].parentNode.removeChild(cs[i]); } catch (eC1) {} }
      var bs = document.querySelectorAll("#log .bubble.streaming");
      for (var j = 0; j < bs.length; j++) { try { bs[j].classList.remove("streaming"); } catch (eC2) {} }
      var rs = document.querySelectorAll("#log .reasoning-block.streaming");
      for (var k = 0; k < rs.length; k++) {
        try {
          rs[k].classList.remove("streaming");
          var _rd = rs[k].querySelector(".thinking-dots"); if (_rd) _rd.hidden = true;
          var _rw = rs[k].querySelector(".reasoning-wait"); if (_rw) _rw.hidden = true;
        } catch (eC3) {}
      }
    } catch (eC0) {}
  }
  function showStop(on) {
    var b = $("stop");
    if (b) b.hidden = !on;   // STOP_SEPARATE_V1: real Stop is visible only while the turn is running
    try { srAnnounce(on ? "Agent radi" : "Agent završio"); } catch (eSRA) {}
  }
  function sendIsStop() {
    var st = _curSess();
    return !!(st.sending || st.es || st.remoteActive);
  }
  /* MID_RUN_MSG_V1: new message mid-run -> immediately appends to the stream (steer)
     or interrupts and sends a new command (if user says prekini/stani/stop),
     and Queue is only when the user explicitly presses the U red button. */
  function midRunAction(raw) {
    var t = String(raw || "").trim();
    if (!t) return "noop";
    var low = t.toLowerCase();
    /* STEER_ONLY_V1: only exact stop commands cancel a running turn. Longer instructions
       containing "prekini/stani" are steering (normal chat message), not accidental stops. */
    if (/^(?:\/stop|stop|stani|prekini|zaustavi|prekini rad|stani skroz|dosta|prekini sve)[\s.!?]*$/.test(low)) return "stop";
    return "steer";
  }
  /* STEER_CHAT_V1: Enter/Send while the model writes adds a NORMAL user chat message
     immediately and injects it into the running turn (/steer); the agent interrupts/adapts
     and continues per the instruction. The Queue panel is only used when user explicitly
     presses the Queue button. */
  function steerRun(text, sidTarget, filesArg) {
    text = String(text || "").trim();
    if (!text) return false;
    var sid = sidTarget || getSid();
    var files = filesArg ? _attSnapshot(filesArg) : [];
    if (!files.length && !filesArg) files = _attSnapshot(_attFiles(sid));
    var inp = $("input");
    if (inp && inp.value) {
      _undoStack.push(inp.value);
      if (_undoStack.length > 200) _undoStack.shift();
      _redoStack = [];
    }
    if (inp) inp.value = "";
    _lastInput = "";
    try { updateUndoBtns(); autoGrow(); } catch (eUR) {}
    try { saveInputDraft(sid); } catch (eDI) {}
    try { saveDraft(sid, ""); } catch (eD0) {}
    try { if (!filesArg) { _attFiles(sid).length = 0; renderAttachments(); } } catch (eSA0) {}
    // Normal user bubble in chat (like any other message) with its attachments.
    try { sayUser(text, sid, files); } catch (eSA1) {}
    liveStatus(_uiLang() === "en" ? "new instruction added — agent adapting…" : "nova uputa dodana — agent prilagođava…", {});
    var pfx = ""; try { pfx = String(location.pathname || "").replace(/\/ui.*$/, ""); } catch (e0) { pfx = ""; }
    var payload = { sid: sid, text: text };
    if (files.length) payload.files = files.map(function (f) { return f.filename; });
    fetchJSON(pfx + "/steer", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload), timeout: 45000
    }).then(function (r) {
      if (r && r.ok) {
        try { if (typeof showToast === "function") showToast(_uiLang() === "en" ? "Message added — agent follows the new instruction" : "Poruka dodana — agent prati novu uputu"); } catch (eT) {}
        liveStatus(_uiLang() === "en" ? "message added — adapting…" : "uputa primljena — prilagođavam…", {});
        /* STEER_ORDER_V1 + STEER_LIVE_DOM_V1: never renderHistory while the turn is still running */
        _steerRefreshWhenDone(sid);
        return;
      }
      if (r && r.not_running) {
        // Turn finished just before /steer arrived: send as a normal new turn (bubble already shown)
        var _stNR = _sess(sid);
        _stNR.remoteActive = false; _stNR.sending = false; _stNR.es = null;
        setTimeout(function () { try { send(text, sid, files, { skipUser: true, preserveInput: true, forceNew: true }); } catch (eNR) {} }, 40);
        return;
      }
      try { stopRun(sid); } catch (eS1) {}
      setTimeout(function () { try { send(text, sid, files, { skipUser: true, preserveInput: true, forceNew: true }); } catch (eS1b) {} }, 160);
    }).catch(function () {
      try { stopRun(sid); } catch (eS2) {}
      setTimeout(function () { try { send(text, sid, files, { skipUser: true, preserveInput: true, forceNew: true }); } catch (eS2b) {} }, 160);
    });
    return true;
  }
  var _steerRefreshT = {};
  function _steerRefreshWhenDone(sid) {
    try {
      if (_steerRefreshT[sid]) return;
      _steerRefreshT[sid] = setInterval(function () {
        var st = _sess(sid);
        if (st.sending || st.remoteActive || st.es) return;  /* wait for active turn to finish */
        try { clearInterval(_steerRefreshT[sid]); } catch (eC) {}
        delete _steerRefreshT[sid];
        try { if (getSid() === sid) refreshCurrentSession(true); } catch (eR) {}
      }, 700);
      setTimeout(function () {
        if (_steerRefreshT[sid]) { try { clearInterval(_steerRefreshT[sid]); } catch (eC2) {} delete _steerRefreshT[sid]; }
      }, 180000);
    } catch (e0) {}
  }
  function setSendBusy(on, sidArg) {
    if (sidArg && sidArg !== getSid()) return;
    var btn = $("send");
    if (btn) {
      btn.classList.remove("is-stop");
      if (on) btn.setAttribute("aria-busy", "true");
      else btn.removeAttribute("aria-busy");
    }
    var frm = $("sendForm");
    if (frm) frm.classList.toggle("busy", !!on);
    var qb = $("queueBtn");
    if (qb) qb.hidden = !on;   /* QUEUE_BTN_V1: queue only while a turn is running */
  }
  function _uiLang() {
    try { return (window.GamaI18n && window.GamaI18n.lang) || (document.documentElement.lang || "en"); } catch (e) { return "en"; }
  }
  function _uiT(en, bs) {
    return _uiLang() === "bs" ? bs : en;
  }
  var QUEUE_LS_PREFIX = "gama_queue_v1_";
  function _queueKey(sid) { return QUEUE_LS_PREFIX + String(sid || ""); }
  function _queueNormItem(it) {
    if (typeof it === "string") return { id: "q" + Date.now() + Math.random().toString(36).slice(2, 6), text: it, files: [] };
    if (!it || typeof it !== "object") return null;
    var files = [];
    (Array.isArray(it.files) ? it.files : []).forEach(function (f) {
      if (f && f.filename) files.push({ filename: f.filename, path: f.path || "", is_image: !!f.is_image, is_audio: !!f.is_audio, mime: f.mime || "" });
    });
    return { id: it.id || ("q" + Date.now() + Math.random().toString(36).slice(2, 6)), text: String(it.text || ""), files: files };
  }
  function _queueLoad(sid) {
    try {
      var raw = localStorage.getItem(_queueKey(sid));
      if (!raw) return [];
      var arr = JSON.parse(raw);
      if (!Array.isArray(arr)) return [];
      return arr.map(_queueNormItem).filter(function (x) { return x && (x.text || (x.files && x.files.length)); });
    } catch (eQL) { return []; }
  }
  function _queueSave(sid) {
    var _qsid = sid || getSid();
    try { _queueGen[_qsid] = (_queueGen[_qsid] || 0) + 1; } catch (eQG0) {}
    try {
      var st = _sess(_qsid);
      var out = [];
      (st.queue || []).forEach(function (it) {
        var n = _queueNormItem(it);
        if (n && (n.text || (n.files && n.files.length))) out.push(n);
      });
      if (out.length) localStorage.setItem(_queueKey(_qsid), JSON.stringify(out));
      else localStorage.removeItem(_queueKey(_qsid));
      /* SERVER_QUEUE_SYNC_V1: persist queue per session on server for cross-device/tab sync */
      if (_qsid && token()) {
        var _outIds = out.map(function (x) { return x.id; }).filter(Boolean);
        fetchJSON("/session/queue", { method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ sid: _qsid, items: out }), timeout: 5000 }).then(function (r) {
          if (r && r.ok) {
            if (!_queueKnown[_qsid]) _queueKnown[_qsid] = {};
            _outIds.forEach(function (id) { _queueKnown[_qsid][id] = 1; });
          }
        }).catch(function () {});
      }
    } catch (eQS) {}
  }
  var _queueConsumed = {}, _queueKnown = {}, _queueGen = {};
  function _queueMarkConsumed(sid, id) {
    try {
      var _s = String(sid || getSid() || "");
      if (!id) return;
      if (!_queueConsumed[_s]) _queueConsumed[_s] = {};
      _queueConsumed[_s][String(id)] = 1;
    } catch (eQC0) {}
  }
  function _queueSyncFromServer(sid) {
    sid = String(sid || getSid() || "");
    if (!sid || !token()) return;
    var _qgen0 = _queueGen[sid] || 0;
    fetchJSON("/session/queue?sid=" + encodeURIComponent(sid), { timeout: 5000 }).then(function (j) {
      if (getSid() !== sid || !j || !j.ok || !Array.isArray(j.items)) return;
      if ((_queueGen[sid] || 0) !== _qgen0) return;  /* QUEUE_STALE_GET_V1: local change happened after this GET started */
      var st = _sess(sid);
      var _done = _queueConsumed[sid] || {};
      var _known = _queueKnown[sid] || {};
      var _srv = {};
      j.items.forEach(function (it) {
        var n = _queueNormItem(it);
        if (n && n.id) _srv[n.id] = n;
      });
      /* QUEUE_SYNC_AUTHORITATIVE_V1: server-consumed known items are removed locally;
         never-yet-synced pending items are kept until their POST succeeds */
      var changed = false;
      var _next = [];
      (st.queue || []).forEach(function (x) {
        var n = _queueNormItem(x);
        if (!n) return;
        if (n.id && _done[n.id]) return;
        if (n.id && _known[n.id] && !_srv[n.id]) { changed = true; return; }
        _next.push(n);
      });
      var _have = {};
      _next.forEach(function (n) { if (n.id) _have[n.id] = true; });
      var added = false;
      Object.keys(_srv).forEach(function (id) {
        if (_have[id] || _done[id]) return;
        _next.push(_srv[id]); _have[id] = true; added = true;
      });
      st.queue = _next;
      if (!_queueKnown[sid]) _queueKnown[sid] = {};
      Object.keys(_srv).forEach(function (id) { _queueKnown[sid][id] = 1; });
      if (added) st.paused = true;  /* QUEUE_HYDRATE_PAUSE_V1 */
      if (added || changed) { _queueSave(sid); renderQueueChip(); }
    }).catch(function () {});
  }
  function _attSnapshot(files) {
    var out = [];
    (files || []).forEach(function (f) {
      if (f && !f.loading && f.filename && !f._removed) out.push({ filename: f.filename, path: f.path || "", is_image: !!f.is_image, is_audio: !!f.is_audio, mime: f.mime || "" });
    });
    return out;
  }
  function editQueuedItem(idx) {
    var sid = getSid(), st = _sess(sid);
    var item = _queueNormItem(st.queue[idx]);
    if (!item) return;
    var inp = $("input");
    if (inp) {
      var _cur = String(inp.value || "").trim();
      inp.value = _cur ? (_cur + "\n" + String(item.text || "")) : String(item.text || "");
      try { inp.focus(); autoGrow(); saveInputDraft(sid); } catch (eEQ0) {}
    }
    if (item.files && item.files.length) {
      var arr = _attFiles(sid);
      item.files.forEach(function (f) {
        var f2 = { filename: f.filename, path: f.path || "", is_image: !!f.is_image, is_audio: !!f.is_audio, mime: f.mime || "", loading: false };
        arr.push(f2);
      });
      renderAttachments();
    }
    if (item && item.id) _queueMarkConsumed(sid, item.id);
    st.queue.splice(idx, 1);
    _queueSave(sid);
    renderQueueChip();
    try { if (typeof showToast === "function") showToast(_uiLang() === "en" ? "Moved to input for editing" : "Prebačeno u input za izmjenu"); } catch (eEQ1) {}
  }
  function renderQueueChip() {
    var chip = $("queueChip");
    if (!chip) return;
    var st = _curSess();
    var q = st.queue || [];
    if (!q.length) {
      chip.hidden = true; chip.textContent = "";
      chip.style.cssText = "";
      return;
    }
    chip.hidden = false;
    chip.textContent = "";
    var _bs = _uiLang() !== "en";
    chip.style.cssText = "display:flex !important;flex-direction:column;align-items:stretch;gap:4px;width:100%;max-width:100%;padding:6px 8px;margin:0 0 6px;border-radius:10px;background:var(--c-panel2,#f3f4f6);border:1px solid var(--c-line,#d0d7e2);color:var(--c-fg,#111);font-size:12px;line-height:1.35;";
    var head = document.createElement("div");
    head.style.cssText = "display:flex;align-items:center;justify-content:space-between;gap:6px;font-weight:600;";
    var title = document.createElement("span");
    title.textContent = (_bs ? "U redu (" : "Queued (") + q.length + (_bs ? " poruka) · klikni tekst da izmijeniš" : " messages) · click text to edit");
    title.style.cssText = "flex:1 1 auto;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;";
    head.appendChild(title);
    var acts = document.createElement("div");
    acts.style.cssText = "display:flex;gap:4px;flex-shrink:0;";
    var run = document.createElement("button");
    run.type = "button"; run.className = "linkbtn"; run.textContent = "▶ " + (_bs ? "Pokreni red" : "Resume");
    run.title = _bs ? "Pošalji prvu poruku iz reda odmah" : "Send the next queued message now";
    run.onclick = function (ev) { ev.preventDefault(); st.paused = false; flushQueue(getSid()); };
    acts.appendChild(run);
    var x = document.createElement("button");
    x.type = "button"; x.className = "linkbtn"; x.textContent = "✕ " + (_bs ? "sve" : "all");
    x.title = _bs ? "Obriši cijeli red" : "Clear whole queue";
    x.onclick = function (ev) {
      ev.preventDefault();
      (st.queue || []).forEach(function (it) { var n = _queueNormItem(it); if (n && n.id) _queueMarkConsumed(getSid(), n.id); });
      st.queue = []; st.paused = false; _queueSave(getSid()); renderQueueChip();
    };
    acts.appendChild(x);
    head.appendChild(acts);
    chip.appendChild(head);
    var list = document.createElement("div");
    list.style.cssText = "display:flex;flex-direction:column;gap:3px;max-height:130px;overflow-y:auto;";
    q.forEach(function (it, idx) {
      var item = _queueNormItem(it) || { id: "q" + idx, text: String(it || ""), files: [] };
      st.queue[idx] = item;
      var row = document.createElement("div");
      row.className = "queue-item";
      row.style.cssText = "display:flex;align-items:center;gap:6px;padding:3px 6px;border-radius:7px;background:var(--c-panel,#fff);border:1px solid var(--c-line,#d0d7e2);";
      var num = document.createElement("span");
      num.textContent = "(" + (idx + 1) + ")"; num.style.cssText = "opacity:.6;flex:0 0 auto;";
      var label = String(item.text || "").replace(/\s+/g, " ").trim();
      if (item.files && item.files.length) label += (label ? "  " : "") + "📎 " + item.files.map(function (f) { return f.filename; }).join(", ");
      if (!label) label = "(empty)";
      var txt = document.createElement("span");
      txt.className = "queue-item-text"; txt.textContent = label;
      txt.title = _bs ? "Klikni da vratiš u input za izmjenu" : "Click to edit in input";
      txt.style.cssText = "flex:1 1 auto;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;cursor:pointer;";
      txt.onclick = function (ev) { ev.preventDefault(); editQueuedItem(idx); };
      var rm = document.createElement("button");
      rm.type = "button"; rm.className = "linkbtn queue-item-remove"; rm.textContent = "×";
      rm.title = _bs ? "Ukloni ovu poruku iz reda" : "Remove this queued message";
      rm.style.cssText = "flex:0 0 auto;padding:0 7px;";
      rm.onclick = function (ev) {
        ev.preventDefault(); ev.stopPropagation();
        var _rmItem = _queueNormItem(st.queue[idx]);
        if (_rmItem && _rmItem.id) _queueMarkConsumed(getSid(), _rmItem.id);
        st.queue.splice(idx, 1); _queueSave(getSid()); renderQueueChip();
      };
      row.appendChild(num); row.appendChild(txt); row.appendChild(rm);
      list.appendChild(row);
    });
    chip.appendChild(list);
  }
  function enqueueSend(text, sidArg, filesArg) {
    text = String(text || "").trim();
    var sid = sidArg || getSid();
    var st = _sess(sid);
    var files = filesArg ? _attSnapshot(filesArg) : _attSnapshot(_attFiles(sid));
    if (!text && !files.length) return false;
    if (!text) {
      var hasImg = files.some(function (f) { return f.is_image; });
      text = (_uiLang() === "en") ? (hasImg ? "Describe the attached image." : "Read and analyze the attached file.") : (hasImg ? "Opiši priloženu sliku." : "Pročitaj i analiziraj priloženi fajl.");
    }
    st.queue.push({ id: "q" + Date.now() + Math.random().toString(36).slice(2, 6), text: text, files: files });
    st.paused = false;
    try {  /* QUEUE_UPLOAD_KEEP_V1: don't drop files still being uploaded */
      var _ar0 = _attFiles(sid);
      for (var _ai = _ar0.length - 1; _ai >= 0; _ai--) {
        if (!_ar0[_ai].loading) _ar0.splice(_ai, 1);
      }
    } catch (eEQS) {}
    var inp = $("input");
    if (inp && (!sidArg || sidArg === getSid())) { inp.value = ""; try { autoGrow(); } catch (e) {} try { saveInputDraft(sid); } catch (eQDraft) {} }
    _queueSave(sid);
    if (sid === getSid()) { renderAttachments(); }
    renderQueueChip();
    try { if (typeof showToast === "function") showToast((_uiLang() === "en" ? "Queued" : "Dodano u red") + " (" + st.queue.length + ")"); } catch (e) {}
    return true;
  }
  function flushQueue(sidArg) {
    if (_pageUnloading) return;
    var sid = sidArg || getSid();
    if (sid !== getSid()) return;
    var st = _sess(sid);
    if (!st.queue || !st.queue.length) { renderQueueChip(); return; }
    if (st.sending || st.es || st.remoteActive || st.paused) { renderQueueChip(); return; }
    if (!token()) { renderQueueChip(); return; }
    var item = _queueNormItem(st.queue[0]);
    if (item && item.id) _queueMarkConsumed(sid, item.id);
    if (!item) { st.queue.shift(); _queueSave(sid); renderQueueChip(); return; }
    st.queue.shift();
    _queueSave(sid);
    renderQueueChip();
    var started = send(item.text, sid, item.files || [], { preserveInput: true });
    if (started === false) {
      try { if (_queueConsumed[sid] && item.id) delete _queueConsumed[sid][item.id]; } catch (eQRC) {}  /* QUEUE_ROLLBACK_CONSUMED_V1 */
      st.queue.unshift(item);
      _queueSave(sid);
      renderQueueChip();
    }
  }
  function stopRun(sidArg) {
    if (sidArg && typeof sidArg === "object") sidArg = null;  /* UI_EVENT_ARG_FIX_V1: click handler passes Event, not sid */
    var sid0 = sidArg || getSid();
    try { _subWatchStop(sid0); } catch (eSW1) {}
    stopVoiceAudio();
    var st = _sess(sid0);
    try { saveDraft(sid0, ""); } catch (eD3) {}
    /* STOP_ABORT_V1: stop only THIS session; other tabs keep running. */
    st.seq++;
    st.sending = false;
    st.remoteActive = false;
    st.paused = false;  /* QUEUE_RESUME_V2: queued messages stay and auto-run after Stop */
    try { if (st.abort) st.abort.abort(); } catch (eAb) {}
    st.abort = null;
    closeStream(sid0);
    if (sid0 === getSid()) {
      try { clearStreamingCursors(); } catch (eCS0) {}
      try {
        Array.prototype.forEach.call(document.querySelectorAll("#log .reasoning-block.streaming, #log .live-state-panel .streaming"), function (n) { n.classList.remove("streaming"); });
      } catch (eRD0) {}
      try { _activeReason = null; } catch (eRD1) {}  /* STOP_REASON_DOTS_V1 */
      try {
        var _aw = _activeTurnWrap;
        if (_aw) {
          var _bb = _aw.querySelector ? _aw.querySelector(".bubble") : null;
          if (_bb) {
            _bb.classList.remove("streaming");
            if (!String(_bb.textContent || "").trim()) {
              _bb.textContent = "Zaustavljeno.";
              _bb.classList.add("md");
            } else if (String(_bb.textContent || "").indexOf("ZAUSTAVLJENO") < 0 && String(_bb.textContent || "").indexOf("Zaustavljeno.") < 0) {
              _bb.classList.add("md");
              try { _bb.appendChild(el("div", "stopped-note muted", "— " + (_uiLang() === "en" ? "Stopped" : "Zaustavljeno"))); } catch (eSN0) {}
            }
            try { _aw.dataset.finalized = "1"; } catch (eSN1) {}  /* STOP_KEEP_PARTIAL_DOM_V1 */
            try { var _curS2 = _bb.querySelector(".streaming-cursor"); if (_curS2 && _curS2.parentNode) _curS2.parentNode.removeChild(_curS2); } catch (eSN2) {}
          }
        }
      } catch (eST2) {}
      try { renderSessionTabs(); } catch (eSTT) {}
      try { finishTurn(false, "stopped"); } catch (eTR) {}
      try { showTakeover(false); } catch (eTO0) {}
      showStop(false);
      setSendBusy(false);
      renderQueueChip();
    }
    fetchJSON("/stop", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ sid: sid0 }), timeout: 5000
    }).then(function (r) {
      var stopped = !!(r && (r.stopped || r.ok));
      if (!stopped && sid0 === getSid()) appendMsg("bot", el("div", "bubble muted", "Stop: " + JSON.stringify(r || {})));
      try { setTimeout(function () { try { if (sid0 === getSid()) refreshResume(); } catch (eRR) {} try { if (sid0 === getSid()) flushQueue(sid0); } catch (eFQstop) {} }, 550); } catch (eRR0) {}
    }).catch(function (e) {
      if (sid0 === getSid()) appendMsg("bot", el("div", "bubble err", "Stop error: " + e.message));
      try { setTimeout(function () { try { if (sid0 === getSid()) flushQueue(sid0); } catch (eFQstop2) {} }, 550); } catch (eRRc) {}
    });
  }
  /* TAKEOVER_V1 + LIVE_PREVIEW_V1 (2026-11-24) */
  function showTakeover(on) {
    var b = $("takeoverBtn"); if (!b) return;
    if (on) b.removeAttribute("hidden"); else b.setAttribute("hidden", "hidden");
  }
  var _previewES = null;
  function stopPreview() {
    try { if (_previewES) { _previewES.close(); _previewES = null; } } catch (e) {}
    try { var im = $("livePreviewImg"); if (im) im.src = ""; } catch (e) {}
    var box = $("livePreview"); if (box) box.hidden = true;
    var b = $("previewBtn"); if (b) { b.setAttribute("aria-pressed", "false"); b.classList.remove("on"); }
    try { _syncComposerMenuState(); } catch (eSPM) {}
  }
  function startPreview(node) {
    stopPreview();
    var box = $("livePreview");
    if (!box) {
      box = el("div", "live-preview"); box.id = "livePreview";
      var im = el("img"); im.id = "livePreviewImg"; im.alt = "live"; box.appendChild(im);
      var lb = el("span", "lp-meta", node || "local"); box.appendChild(lb);
      var wrap = $("log") && $("log").parentNode ? $("log").parentNode : document.body;
      wrap.appendChild(box);
    }
    box.hidden = false;
    var _pfx = "";
    try { _pfx = String(location.pathname || "").replace(/\/ui.*$/, ""); } catch (e) { _pfx = ""; }
    fetchJSON(_pfx + "/eyes/status", { timeout: 6000 }).then(function (st) {
      if (!st || !(Number(st.count) > 0)) throw new Error(_uiLang() === "en" ? "no active screen source" : "nema aktivnog ekrana");
      return fetchJSON(_pfx + "/eyes/ticket?node=" + encodeURIComponent(node || "local"), { timeout: 8000 });
    })
      .then(function (t) {
        if (!t || !t.ticket) throw new Error((t && t.err) || "ticket failed");
        var im = $("livePreviewImg");
        if (im) {
          im.onerror = function () {
            try { stopPreview(); } catch (ePVE0) {}
            try { if (typeof showToast === "function") showToast(_uiLang() === "en" ? "Live preview unavailable (no screen source)" : "Live preview nije dostupan (nema izvora ekrana)"); } catch (ePVE1) {}
          };
          im.src = _pfx + "/eyes.mjpg?node=" + encodeURIComponent(node || "local") + "&fps=4&w=640&q=55&t=" + encodeURIComponent(t.ticket);
        }
        var b = $("previewBtn"); if (b) { b.setAttribute("aria-pressed", "true"); b.classList.add("on"); }
        try { _syncComposerMenuState(); } catch (ePS1) {}
      }).catch(function (ePV) {
        try { stopPreview(); } catch (ePV0) {}
        try { if (typeof showToast === "function") showToast((_uiLang() === "en" ? "Live preview unavailable: " : "Live preview nije dostupan: ") + ((ePV && ePV.message) || "error")); } catch (ePV1) {}
      });
  }
  function initTakeoverPreview() {
    var tb = $("takeoverBtn");
    if (tb) tb.addEventListener("click", function () {
      try { stopRun(); } catch (e) {}
      showTakeover(false);
      if (typeof showToast === "function") showToast("You took over control — agent stopped");
      var ta = $("input") || document.querySelector("textarea"); if (ta) ta.focus();
    });
    var pb = $("previewBtn");
    if (pb) pb.addEventListener("click", function () {
      if (_previewES || ($("livePreview") && !$("livePreview").hidden)) { stopPreview(); return; }
      startPreview("local");
    });
    try { _syncComposerMenuState(); } catch (eIPV) {}
  }

  /* REASONING_BLOCK_V1 (2026-12-20): reasoning odvojen od odgovora (open-code stil). */
  var _activeReason = null;
  function reasoningLabel() {
    try {
      if (window.GamaI18n && typeof window.GamaI18n.t === "function") {
        var v = window.GamaI18n.t("reasoning");
        if (v && v !== "reasoning") return String(v);
      }
    } catch (eRL0) {}
    return (typeof _uiLang === "function" && _uiLang() === "en") ? "Thinking" : "Razmišljanje";
  }
  function reasoningChunkOf(d) {
    if (!d || typeof d !== "object") return "";
    var t = String(d.type || "").toLowerCase();
    function pick(o) {
      if (!o || typeof o !== "object") return "";
      var keys = ["reasoning_content", "reasoning", "thinking", "reason_text", "reason"];
      for (var i = 0; i < keys.length; i++) {
        var v = o[keys[i]];
        if (typeof v === "string" && v) return v;
      }
      return "";
    }
    if (t === "gama_reason" || t === "reason" || t === "reasoning" || t === "thinking" || t === "reason_delta") {
      if (typeof d.text === "string" && d.text) return d.text;
      if (typeof d.content === "string" && d.content) return d.content;
      if (typeof d.delta === "string" && d.delta) return d.delta;
      var rr0 = pick(d);
      if (rr0) return rr0;
      var rr1 = pick(d.delta);
      if (rr1) return rr1;
      return "";
    }
    if (t === "done" || t === "error" || t === "status" || t === "phase" || t === "gama_text" || t === "gama_reset" ||
        t === "gama_text_reset" || t.indexOf("tool") === 0 || t.indexOf("subagent") === 0) return "";  /* REASON_NO_DUP_EVENTS_V1 */
    if (d.delta && typeof d.delta === "object") {
      var r1 = pick(d.delta);
      if (r1) return r1;
    }
    var r2 = pick(d);
    if (r2) return r2;
    if (d.message && typeof d.message === "object") {
      var r3 = pick(d.message);
      if (r3) return r3;
    }
    return "";
  }
  function makeReasoningBlock(wrap, bubble) {
    var block = el("div", "reasoning-block collapsed");
    block.setAttribute("data-open", "false");
    var head = el("div", "reasoning-head");
    head.setAttribute("role", "button");
    head.setAttribute("tabindex", "0");
    head.setAttribute("aria-expanded", "false");
    var toggle = el("span", "reasoning-toggle", "▸");
    var label = el("span", "reasoning-label", reasoningLabel());
    function makeDots() {
      var d = el("span", "thinking-dots");
      d.setAttribute("aria-hidden", "true");
      d.appendChild(el("i")); d.appendChild(el("i")); d.appendChild(el("i"));
      return d;
    }
    var dots = makeDots();
    head.appendChild(toggle);
    head.appendChild(label);
    head.appendChild(dots);
    var body = el("div", "reasoning-body");
    body.hidden = true;
    var wait = el("div", "reasoning-wait");
    wait.appendChild(el("span", "reasoning-wait-text", (_uiLang() === "en" ? "Thinking" : "Razmišljam")));
    wait.appendChild(makeDots());
    var stream = el("div", "reasoning-stream");
    stream.style.whiteSpace = "pre-wrap";   /* safe even before clean.css */
    stream.setAttribute("aria-label", reasoningLabel());
    body.appendChild(wait);
    body.appendChild(stream);
    block.appendChild(head);
    block.appendChild(body);
    try {
      if (bubble && bubble.parentNode === wrap) {
        var anchor = null;
        try { anchor = wrap.querySelector(".turn-steps"); } catch (eAN) {}
        if (!anchor) { try { anchor = wrap.querySelector(".tools"); } catch (eAN2) {} }
        if (anchor && anchor.parentNode === wrap) wrap.insertBefore(block, anchor);
        else wrap.insertBefore(block, bubble);
      } else wrap.appendChild(block);
    } catch (eRB) {}
    var st = { text: "", open: false, userToggled: false, answerStarted: false, live: true, t0: Date.now() };
    var _baseLabel = String(label.textContent || reasoningLabel());
    function applyOpen(open) {
      st.open = !!open;
      block.classList.toggle("open", st.open);
      block.classList.toggle("collapsed", !st.open);
      block.setAttribute("data-open", st.open ? "true" : "false");
      head.setAttribute("aria-expanded", st.open ? "true" : "false");
      body.hidden = !st.open;
      toggle.textContent = st.open ? "▾" : "▸";
      block.setAttribute("aria-label", reasoningLabel());
    }
    function setLive(on) {
      st.live = !!on;
      block.classList.toggle("streaming", st.live);
      try { dots.hidden = !st.live; if (wait) wait.hidden = !st.live || !!st.text; } catch (eSD) {}
      /* REASON_KEEP_VISIBLE_V1: do not auto-collapse/hide reasoning text when the answer starts/finishes */
    }
    /* OPENCODE_THINK_COLLAPSED_V1: reasoning is a quiet one-line indicator while working
       (animated dots), body hidden until the user clicks; no auto-open wall of text. */
    block.classList.add("streaming");
    applyOpen(false);
    function toggleOpen() {
      st.userToggled = true;
      applyOpen(!st.open);
    }
    try {  /* REASON_WHEEL_RESUME_V1: wheel-down past reasoning bottom returns to chat follow */
      stream.addEventListener("wheel", function (ev) {
        try {
          if (ev && Number(ev.deltaY) > 0 && (stream.scrollTop + stream.clientHeight) >= (stream.scrollHeight - 2)) {
            var _lbw2 = $("log");
            if (_lbw2) { _userWant = false; _stick = true; stickJump(_lbw2); }
          }
        } catch (eRW0) {}
      }, { passive: true });
    } catch (eRW1) {}
    head.onclick = function (ev) {
      if (ev && ev.preventDefault) ev.preventDefault();
      toggleOpen();
    };
    head.onkeydown = function (ev) {
      if (ev && (ev.key === "Enter" || ev.key === " ")) {
        if (ev.preventDefault) ev.preventDefault();
        toggleOpen();
      }
    };
    function renderText() {
      if (stream.textContent !== st.text) stream.textContent = st.text;
      try { if (wait) wait.hidden = !st.live || !!st.text; } catch (eRW) {}
    }
    function scrollStream() {
      try {
        if (!st.open || !stream) return;
        var _near = (stream.scrollHeight - stream.scrollTop - stream.clientHeight) < 48;
        if (_near) stream.scrollTop = stream.scrollHeight;
      } catch (eSS) {}
    }
    var _rRaf = null, _rRafScroll = false;
    function flushReason(force) {
      if (_rRaf !== null && _rRaf !== undefined) {
        try { (window.cancelAnimationFrame || clearTimeout)(_rRaf); } catch (eFR0) {}
        _rRaf = null;
      }
      renderText();
      if (force || _rRafScroll) { scrollStream(); _rRafScroll = false; }
      if (force) {
        try { var lb = $("log"); if (lb && _stick) stickJump(lb); } catch (eRS) {}
      }
    }
    function scheduleReason(scrollLog) {
      if (scrollLog) _rRafScroll = true;
      if (_rRaf !== null && _rRaf !== undefined) return;
      var _rafFn = (typeof requestAnimationFrame === "function") ? requestAnimationFrame : function (fn) { return setTimeout(fn, 16); };
      _rRaf = _rafFn(function () {
        _rRaf = null;
        renderText();
        if (_rRafScroll) { scrollStream(); _rRafScroll = false; }
        try { var lb = $("log"); if (lb && _stick) stickJump(lb); } catch (eRS) {}
      });
    }
    return {
      el: block, head: head, body: body, stream: stream,
      append: function (txt) {
        if (txt === undefined || txt === null) return;
        var s = String(txt);
        if (!s) return;
        st.text += s;
        scheduleReason(true);
      },
      setFinal: function (txt) {
        if (txt === undefined || txt === null) return;
        var f = String(txt);
        if (!f) return;
        var cur = st.text;
        if (!cur) st.text = f;
        else {
          var a = cur.trim(), b = f.trim();
          if (a !== b) st.text = f;  /* REASON_FINAL_REPLACE_V2: final reasoning is authoritative, never keep duplicated draft */
        }
        flushReason(false);
      },
      markAnswerStart: function () {
        if (st.answerStarted) return;
        st.answerStarted = true;
        setLive(false);  /* REASON_KEEP_VISIBLE_V1: stay open so the work text is not erased */
      },
      reset: function () {
        st.text = ""; st.answerStarted = false; st.t0 = Date.now();
        try { label.textContent = _baseLabel; } catch (eR0) {}
        try { if (_rRaf !== null && _rRaf !== undefined) { (window.cancelAnimationFrame || clearTimeout)(_rRaf); _rRaf = null; } } catch (eR0b) {}
        renderText(); setLive(true); applyOpen(false);
      },
      finish: function () {
        setLive(false);
        try { if (_rRaf !== null && _rRaf !== undefined) { (window.cancelAnimationFrame || clearTimeout)(_rRaf); _rRaf = null; } } catch (eRF0b) {}
        renderText();
        try {
          var _s = Math.max(1, Math.round((Date.now() - Number(st.t0 || Date.now())) / 1000));
          label.textContent = (_uiLang() === "en" ? ("Thought for " + _s + "s") : ("Razmišljao " + _s + "s"));
          if (!st.userToggled) applyOpen(false);  /* REASON_AUTOCOLLAPSE_V1: like OpenCode/Claude */
        } catch (eRF0) {}
      },
      collapse: function () { applyOpen(false); },
      open: function () { applyOpen(true); },
      hasText: function () { return !!st.text; },
      text: function () { return st.text; }
    };
  }

  function openStream(sid, onText, onTool, mySeq, stArg, onReset, onReason, onEvent) {
    var _stO = stArg || _sess(sid);
    function _isCurSid() { try { return getSid() === sid; } catch (e0) { return true; } }
    return fetchJSON("/stream/ticket", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ sid: sid })
    }).catch(function (e) {
      /* TOKEN_PRECHECK_V1: 401 on ticket is the same cause as 401 on /chat — say it clearly. */
      if (e && (e.status === 401 || e.status === 403)) {
        try { showAuthBanner("Token missing or invalid — enter token (X-Token) in the top-right field."); } catch (eB) {}
        try { focusToken(); } catch (eB2) {}
        try { if (typeof showToast === "function") showToast("Enter token to enable responses"); } catch (eB3) {}
      }
      throw e;
    }).then(function (r) {
      if (mySeq !== undefined && (mySeq !== _stO.seq || !_stO.sending)) return false;
      if (!r || !r.ticket) throw new Error("no ticket");
      if (typeof EventSource === "undefined") throw new Error("EventSource is not supported");
      var _lid = String(_stO._lastId || "");
      var url = "/stream?ticket=" + encodeURIComponent(r.ticket) + "&sid=" + encodeURIComponent(sid)
              + (_lid ? "&last_event_id=" + encodeURIComponent(_lid) : "");
      /* SSE_OPEN_RACE_V2: after the ticket await, re-check state right before creating the EventSource
         so parallel visibility/pageshow/online resumes never leave an orphan stream behind. */
      if (_stO.es) return false;
      if (mySeq !== undefined && (mySeq !== _stO.seq || !_stO.sending)) return false;
      if (!_stO.sending && !_stO.remoteActive) return false;
      var _es = new EventSource(url);
      _stO.es = _es;
      _stO._streamResume = function () {
        try {
          if (_stO.streamDone) return;
          if (!(_stO.sending || _stO.remoteActive)) return;
          if (_stO.es) return;  /* SSE_RESUME_DEDUP_V1: never open two EventSources */
          return openStream(sid, onText, onTool, mySeq, stArg, onReset, onReason, onEvent)
            .catch(function () { _sseFallbackReplay(); });
        } catch (eSR2) { _sseFallbackReplay(); }
      };
      var _lastReasonTxt = "", _lastReasonAt = 0;
      function handleReasonText(txt) {
        if (txt === undefined || txt === null) return;
        var s = String(txt);
        if (!s) return;
        /* REASON_DEDUPE_V3: named "reason" + data-only gama_reason can carry the same chunk;
           drop an identical chunk arriving within the same tick (dual-channel servers). */
        var _nowR = Date.now();
        if (s === _lastReasonTxt && (_nowR - _lastReasonAt) < 80) return;
        _lastReasonTxt = s; _lastReasonAt = _nowR;
        /* REASON_STREAM_ISOLATION_V1: reasoning goes to THIS stream's own bubble/block,
           never to the globally active block of another open tab. */
        if (typeof onReason === "function") {
          try { onReason(s); return; } catch (eOR) {}
        }
        if (_isCurSid()) liveReason(s);
      }
      _es.onmessage = function (ev) {
        try { if (Number(_stO._sseRetries || 0)) _stO._sseRetries = 0; } catch (eRT0) {}
        try {
          if (ev && ev.lastEventId) {
            var _eid = String(ev.lastEventId);
            if (_stO._seenSeq && _stO._seenSeq[_eid]) return;
            try { _stO._seenSeq = _stO._seenSeq || {}; _stO._seenSeq[_eid] = 1; var _sk = Object.keys(_stO._seenSeq); if (_sk.length > 2500) { for (var _si2 = 0; _si2 < 1000; _si2++) delete _stO._seenSeq[_sk[_si2]]; } } catch (eSQ0) {}
            _stO._lastId = _eid;
          }
        } catch (eLID) {}
        if (mySeq !== undefined && mySeq !== _stO.seq) {
          try { _es.close(); } catch (eOld) {}
          if (_stO.es === _es) _stO.es = null;
          return;
        }
        var d = null;
        try { d = JSON.parse(ev.data); } catch (e) { return; }
        if (!d) return;
        if (!(ev && ev.lastEventId) && d && d._sse_seq !== undefined) {
          /* SSE_DEDUPE_SEQ_V2: dedupe by server sequence field when the SSE id line is absent */
          var _eidF = String(d._sse_seq);
          if (_stO._seenSeq && _stO._seenSeq[_eidF]) return;
          try {
            _stO._seenSeq = _stO._seenSeq || {}; _stO._seenSeq[_eidF] = 1; _stO._lastId = _eidF;
            var _skF = Object.keys(_stO._seenSeq);
            if (_skF.length > 2500) { for (var _siF = 0; _siF < 1000; _siF++) delete _stO._seenSeq[_skF[_siF]]; }
          } catch (eSQF) {}
        }
        var _curNow = _isCurSid();
        if (d.type === "subagent_start" || d.type === "subagent_done") {
          try { registerSubagentTab(d); } catch (eSubEv) {}
          var _dpsid = String(d.parent_sid || (d.sub_sid ? _subTabGet(d.sub_sid).parent_sid : "") || sid || "");
          if (_curNow && _dpsid === getSid()) {
            try { _renderDelegationCard(d, _dpsid); } catch (eSubCard) {}
          }
        }
        var _rChunk = reasoningChunkOf(d);
        if (_rChunk) handleReasonText(_rChunk);
        if (!_curNow && (d.type === "gama_stop" || d.type === "done" || d.type === "error" || d.type === "reconnect")) {
          /* STREAM_BG_CONTROL_V1: control events apply even for a background tab (state only, no DOM). */
          if (typeof onEvent === "function") { try { onEvent(d); } catch (eBCE) {} }
          if (d.type === "reconnect") {
            if (_stO.es && _stO.es !== _es) return;
            try { if (_stO._sseTimer) { clearTimeout(_stO._sseTimer); _stO._sseTimer = null; } } catch (eBRC0) {}
            try { _es.close(); } catch (eBRC1) {}
            if (_stO.es === _es) _stO.es = null;
            var _brt0 = Number(_stO._sseRetries || 0);
            if ((_stO.sending || _stO.remoteActive) && _brt0 < 6) {
              _stO._sseRetries = _brt0 + 1;
              var _bdly0 = [400, 800, 1600, 3000, 5000, 8000][Math.min(_brt0, 5)];
              try { _stO._sseTimer = setTimeout(function () {
                _stO._sseTimer = null;
                if (_stO.es) return;
                if (mySeq !== undefined && mySeq !== _stO.seq) return;
                if (!_stO.sending && !_stO.remoteActive) return;
                try {
                  if (typeof _stO._streamResume === "function") _stO._streamResume();
                  else openStream(sid, onText, onTool, mySeq, stArg, onReset, onReason, onEvent).catch(function () { _sseFallbackReplay(); });
                } catch (eBRC3) { _sseFallbackReplay(); }
              }, _bdly0); } catch (eBRC4) {}
            } else if (_stO.sending || _stO.remoteActive) {
              _sseFallbackReplay();
            }
            return;
          }
          try { if (_stO._sseTimer) { clearTimeout(_stO._sseTimer); _stO._sseTimer = null; } } catch (eBC0) {}
          try { if (_stO._doneGuard) { clearTimeout(_stO._doneGuard); _stO._doneGuard = null; } } catch (eBC1) {}
          try { if (_stO.es === _es) _stO.es = null; _es.close(); } catch (eBC2) {}
          try { _stO._streamResume = null; _stO.streamDone = true; _stO._fallbackReplay = false; } catch (eBC3) {}
          try {
            if (d.type === "gama_stop" || mySeq === undefined) {
              _stO.sending = false;
              _stO.remoteActive = false;
            }
          } catch (eBC4) {}
          return;
        }
        if (!_curNow) {
          /* TAB_STREAM_ISOLATION_V2: a background stream updates only its own closure state;
             it must never touch the visible tab's plan/live/status/diff/answer DOM. */
          if (typeof onEvent === "function") { try { onEvent(d); } catch (eBE) {} }
          if (d.type === "diff" || d.type === "gama_diff") { try { collectTurnDiff(d, sid); } catch (eBD) {} }
          if (d.type === "toolevent" || d.type === "tool_call" || d.type === "tool_result" ||
              d.type === "tool_progress" || d.type === "tool_output" ||
              d.type === "step_receipt" || d.type === "compaction") {
            if (typeof onTool === "function") { try { onTool(d); } catch (eBTO) {} }  /* BG_TOOL_CALLBACK_V1 */
          }
          if (d.type === "gama_text" && d.text) { try { onText(String(d.text)); } catch (eBT) {} }
          else if (d.type === "gama_reset" || d.type === "gama_text_reset") { try { if (typeof onReset === "function") onReset(); } catch (eBR) {} }
          return;
        }
        if (typeof onEvent === "function") { try { onEvent(d); } catch (eCE) {} }
        if (d.type === "gama_text" && d.text) onText(String(d.text));
        else if (d.type === "gama_reset" || d.type === "gama_text_reset") { if (typeof onReset === "function") { try { onReset(); } catch (eGR) {} } }
        else if (d.type === "toolevent" || d.type === "tool_call") { onTool(d); }
        else if (d.type === "tool_result") { onTool(d); }
        else if (d.type === "tool_progress" || d.type === "tool_output" || d.type === "step_receipt" || d.type === "compaction") {
          try { onTool(d); } catch (eTPO) {}  /* status text is set inside onTool (OPENCODE_STATUS_V2) */
        }
        else if (d.type === "diag") {  // LSP_DIAG_EVENT_V1: async diagnostics after edit
          try {
            var _n = Number(d.count || 0);
            if (typeof showToast === "function") showToast("LSP: " + _n + " issues in " + String(d.file || "").split("/").pop());
          } catch (eD) {}
        }
        else if (d.type === "provider_stream") { try { liveStatus("streaming · " + String(d.model || d.provider || "provider"), {}); } catch (ePS) {} }
        else if (d.type === "phase") livePhase(d.phase || d.label || "run", d.label);
        else if (d.type === "status") liveStatus(d.text, { elapsed_s: d.elapsed_s, step: d.step, max_steps: d.max_steps });
        else if (d.type === "gama_reason") { if (!_rChunk && d.text) handleReasonText(d.text); }
        else if (d.type === "diff" || d.type === "gama_diff") collectTurnDiff(d, sid);
        else if (d.type === "edit_pending") { _pendingSeen[sid] = true; renderPending(d); }
        else if (d.type === "gama_stop") {  /* GAMA_STOP_EVENT_V1: stopped from another client/server */
          try { finishTurn(false, "stopped"); } catch (eGS0) {}
          try { _stO._streamResume = null; if (_stO._sseTimer) { clearTimeout(_stO._sseTimer); _stO._sseTimer = null; } } catch (eGSR) {}
          try { if (_stO.es === _es) _stO.es = null; _es.close(); } catch (eGS1) {}
          try { _stO.sending = false; setSendBusy(false, sid); showStop(false); if (getSid() === sid) renderQueueChip(); } catch (eGS2) {}
        }
        else if (d.type === "reconnect") {  /* STREAM_RECONNECT_NOTICE_V1: quiet reconnect, never rebuild DOM mid-turn */
          if (_stO.es && _stO.es !== _es) return;
          try { if (_stO._sseTimer) { clearTimeout(_stO._sseTimer); _stO._sseTimer = null; } } catch (eRCR) {}
          try { _es.close(); } catch (eRC0) {}
          if (_stO.es === _es) _stO.es = null;
          var _rt0 = Number(_stO._sseRetries || 0);
          if ((_stO.sending || _stO.remoteActive) && _rt0 < 6) {
            _stO._sseRetries = _rt0 + 1;
            var _dly0 = [400, 800, 1600, 3000, 5000, 8000][Math.min(_rt0, 5)];
            try { _stO._sseTimer = setTimeout(function () {
              _stO._sseTimer = null;
              if (_stO.es) return;
              if (mySeq !== undefined && mySeq !== _stO.seq) return;
              if (!_stO.sending && !_stO.remoteActive) return;
              try {
                if (typeof _stO._streamResume === "function") _stO._streamResume();
                else openStream(sid, onText, onTool, mySeq, stArg, onReset, onReason, onEvent).catch(function () { _sseFallbackReplay(); });
              } catch (eRC3) { _sseFallbackReplay(); }
            }, _dly0); } catch (eRC4) {}
          } else if ((_stO.sending || _stO.remoteActive)) {
            _sseFallbackReplay();
          }
        }
        else if (d.type === "done") {
          try { if (_stO._sseTimer) { clearTimeout(_stO._sseTimer); _stO._sseTimer = null; } } catch (eDNR) {}
          try { if (_stO.es === _es) _stO.es = null; _es.close(); } catch (eDN0) {}
          if (mySeq !== undefined) {
            /* SSE_DONE_KEEP_POST_V1: /chat response is the canonical finalizer; clearing sending here
               used to make .then() return early and skip final markdown/saveLog/status. */
            try { _stO.streamDone = true; _stO._streamResume = null; } catch (eDN2) {}
            try {
              if (_stO._doneGuard) clearTimeout(_stO._doneGuard);
              _stO._doneGuard = setTimeout(function () {
                try {
                  if (_stO.seq === mySeq && _stO.sending && _stO.streamDone) {
                    try { if (_stO.abort) _stO.abort.abort(); } catch (eDG0) {}
                    try { refreshCurrentSession(true); } catch (eDG1) {}
                  }
                } catch (eDG2) {}
              }, 15000);
            } catch (eDG3) {}
          } else {
            try { _stO.sending = false; } catch (eDN1) {}
            try { _stO.remoteActive = false; } catch (eDN3) {}
            finishTurn(d.ok !== false);
          }
        }
        else if (d.type === "error") {
          try { if (_stO._sseTimer) { clearTimeout(_stO._sseTimer); _stO._sseTimer = null; } } catch (eERR) {}
          try { if (_stO.es === _es) _stO.es = null; _es.close(); } catch (eER0) {}
          try { if (typeof showToast === "function") showToast("Error: " + String((d && (d.error || d.err || d.message)) || "error")); } catch (eER2) {}
          if (mySeq !== undefined) {
            try { _stO.streamDone = true; _stO._streamResume = null; } catch (eER3) {}
            try {
              if (_stO._doneGuard) clearTimeout(_stO._doneGuard);
              _stO._doneGuard = setTimeout(function () {
                try {
                  if (_stO.seq === mySeq && _stO.sending && _stO.streamDone) {
                    try { if (_stO.abort) _stO.abort.abort(); } catch (eDG4) {}
                    try { refreshCurrentSession(true); } catch (eDG5) {}
                  }
                } catch (eDG6) {}
              }, 15000);
            } catch (eDG7) {}
            /* let /chat .then()/.catch() finalize and clear sending */
          } else {
            try { _stO.sending = false; } catch (eER1) {}
            try { _stO.remoteActive = false; } catch (eER4) {}
            finishTurn(false);
          }
        }
      };
      /* /chat_stream salje imenovani SSE event "reason"; /stream salje data-only. */
      try {
        _es.addEventListener("reason", function (ev) {
          try {
            if (ev && ev.lastEventId) {
              var _eidR = String(ev.lastEventId);
              if (_stO._seenSeq && _stO._seenSeq[_eidR]) return;
              try {
                _stO._seenSeq = _stO._seenSeq || {};
                _stO._seenSeq[_eidR] = 1;
                var _skR = Object.keys(_stO._seenSeq);
                if (_skR.length > 2500) { for (var _siR = 0; _siR < 1000; _siR++) delete _stO._seenSeq[_skR[_siR]]; }
              } catch (eSQ1) {}
              _stO._lastId = _eidR;
            }
          } catch (eLIDR) {}
          if (mySeq !== undefined && mySeq !== _stO.seq) {
            try { _es.close(); } catch (eOldR) {}
            if (_stO.es === _es) _stO.es = null;
            return;
          }
          var d = null;
          try { d = JSON.parse(ev.data); } catch (eR0) { d = ev.data; }
          if (d && typeof d === "object" && !(ev && ev.lastEventId) && d._sse_seq !== undefined) {
            var _eidRF = String(d._sse_seq);
            if (_stO._seenSeq && _stO._seenSeq[_eidRF]) return;
            try { _stO._seenSeq = _stO._seenSeq || {}; _stO._seenSeq[_eidRF] = 1; _stO._lastId = _eidRF; } catch (eSQR) {}
          }
          if (typeof d === "string") handleReasonText(d);
          else if (d && typeof d === "object") handleReasonText(reasoningChunkOf(d) || (typeof d.text === "string" ? d.text : ""));
        });
      } catch (eRL) {}
      var _finOpen = null;
      var _replayed = false;
      function _sseFallbackReplay() {
        /* SSE_REPLAY_V1 fallback: poll server state until done; never rebuild DOM mid-turn (the
           visible bubble stays alive and final /chat response renders the canonical answer). */
        if (!_stO._fallbackReplay && _isCurSid() && (_stO.sending || _stO.remoteActive)) {
          _stO._fallbackReplay = true;
          setTimeout(function () {
            try { if (getSid() === sid && typeof refreshCurrentSession === "function") refreshCurrentSession(false); } catch (eSR) {}
            try { _sessionPollStart(sid); } catch (eSP) {}
          }, 400);
        }
      }
      _es.onerror = function () {
        if (_stO.streamDone) { try { _es.close(); } catch (eEC0) {} try { _finOpen(); } catch (eEO0) {} return; }
        if (_stO.es && _stO.es !== _es) { try { _es.close(); } catch (eEC1) {} return; }
        try { _es.close(); } catch (eEC) {}
        if (_stO.es === _es) _stO.es = null;
        try { if (typeof _finOpen === "function") _finOpen(); } catch (eEO) {}
        /* SSE_RESUME_V2: reconnect with exponential backoff + fresh ticket + Last-Event-ID; server replays ring. */
        var _rt = Number(_stO._sseRetries || 0);
        if ((_stO.sending || _stO.remoteActive) && _rt < 6 && typeof EventSource !== "undefined") {
          var _delays = [400, 800, 1600, 3000, 5000, 8000];
          var _delay = _delays[Math.min(_rt, _delays.length - 1)];
          _stO._sseRetries = _rt + 1;
          try { if (_stO._sseTimer) clearTimeout(_stO._sseTimer); } catch (eSTC) {}
          _stO._sseTimer = setTimeout(function () {
            _stO._sseTimer = null;
            if (_stO.es) return;
            if (mySeq !== undefined && mySeq !== _stO.seq) return;
            if (!_stO.sending && !_stO.remoteActive) return;
            try {
              if (typeof _stO._streamResume === "function") _stO._streamResume();
              else openStream(sid, onText, onTool, mySeq, stArg, onReset, onReason, onEvent)
                .catch(function () { _stO._sseRetries = 9; _sseFallbackReplay(); });
            } catch (eRCON) { _sseFallbackReplay(); }
          }, _delay);
          return;
        }
        _sseFallbackReplay();
      };
      /* STREAM_OPEN_WAIT_V1: wait until /stream subscription is registered before POST /chat,
         otherwise fast/short responses stream all tokens before EventSource connects and UI shows no streaming. */
      return new Promise(function (resolve) {
        var _done = false;
        _finOpen = function () { if (!_done) { _done = true; resolve(true); } };
        try { _es.addEventListener("open", _finOpen); } catch (eOW) {}
        setTimeout(_finOpen, 450);
      });
    });
  }

  /* LINE_STREAM_V1: render line by line, textContent/appendData, no HTML injection.
     Each newline closes a separate <div class="msg-line">; a long line is
     appended to the current row. ``` block goes into <pre><code>. */
  function makeLineStream(bubble) {
    var fullText = "";
    var finished = false;
    var mdOn = false;
    var inCode = false;
    var codeNode = null;
    var codeLineDone = false;
    var lineEl = null, lineNode = null;
    var lineText = "";
    var logBox = $("log");
    bubble.textContent = "";
    bubble.classList.add("streaming");
    /* STREAMING_CURSOR_V1: blinking cursor at the bottom while the stream is running; removed on finish. */
    var cursor = el("span", "streaming-cursor");
    cursor.setAttribute("aria-hidden", "true");
    function ensureCursor() {
      try {
        if (finished || !fullText) {
          /* OPENCODE_NO_EMPTY_CURSOR_V1: no lonely blinking caret in an empty bubble */
          if (cursor && cursor.parentNode) cursor.parentNode.removeChild(cursor);
          return;
        }
        try {
          var _allC = bubble.querySelectorAll(".streaming-cursor");
          for (var _ci = 0; _ci < _allC.length; _ci++) {
            if (_allC[_ci] !== cursor && _allC[_ci].parentNode) _allC[_ci].parentNode.removeChild(_allC[_ci]);
          }
        } catch (eCUR0) {}
        /* STREAM_CURSOR_INLINE_V2: put the caret inside the last text block (p/li/td/code),
           never on a new line below the block. */
        var _host = bubble;
        try {
          var _guard = 0;
          while (_host && _guard++ < 14) {
            var _last = _host.lastElementChild;
            if (!_last || _last === cursor) break;
            var _tn = String(_last.tagName || "").toUpperCase();
            if (_tn === "BR") { _host = _last.parentNode || _host; break; }
            if (_tn === "PRE" || _tn === "CODE" || _tn === "P" || _tn === "LI" || _tn === "UL" || _tn === "OL" ||
                _tn === "TABLE" || _tn === "TBODY" || _tn === "TR" || _tn === "TD" || _tn === "TH" ||
                _tn === "H1" || _tn === "H2" || _tn === "H3" || _tn === "H4" || _tn === "H5" || _tn === "H6" ||
                _tn === "BLOCKQUOTE" || _tn === "STRONG" || _tn === "EM" || _tn === "SPAN" || _tn === "DIV") {
              _host = _last; continue;
            }
            break;
          }
        } catch (eHC0) {}
        if (!_host || _host === cursor) _host = bubble;
        if (cursor.parentNode !== _host) {
          try { _host.appendChild(cursor); } catch (eHC1) { bubble.appendChild(cursor); }
        }
      } catch (eCr) {}
    }
    ensureCursor();

    function newLine() {
      var d = el("div", "msg-line");
      var tn = document.createTextNode("");
      d.appendChild(tn);
      bubble.appendChild(d);
      return { div: d, node: tn };
    }
    function isFenceStart(t) { return /^\s*```[\w#+.-]*\s*$/.test(t); }
    function isFenceLine(t) { return /^\s*```([\w#+.-]*)\s*$/.test(t); }
    function isFenceClose(t) { return /^\s*```\s*$/.test(t); }
    function isFenceClosePrefix(t) { return /^\s*```\s*$/.test(t); }
    function startCode() {
      inCode = true; codeLineDone = false;
      var pre = el("pre", "msg-code");
      var code = el("code");
      codeNode = document.createTextNode("");
      code.appendChild(codeNode);
      pre.appendChild(code);
      bubble.appendChild(pre);
    }
    function endCode() {
      if (codeNode && codeNode.data.slice(-1) === "\n") {
        codeNode.deleteData(codeNode.data.length - 1, 1);
      }
      inCode = false; codeNode = null; codeLineDone = false;
    }
    function appendToCurrent(seg) {
      if (inCode) {
        lineText += seg;
        if (codeLineDone) { if (seg) codeNode.appendData(seg); return; }
        if (isFenceClosePrefix(lineText)) return; // mozda closing fence
        if (lineText) { codeNode.appendData(lineText); codeLineDone = true; }
        return;
      }
      lineText += seg;
      if (!lineEl) {
        if (isFenceStart(lineText)) return; // mozda opening fence
        var ln = newLine(); lineEl = ln.div; lineNode = ln.node;
        lineNode.appendData(lineText);
        return;
      }
      if (seg) lineNode.appendData(seg);
    }
    function endLine() {
      if (inCode) {
        if (isFenceClose(lineText)) endCode();
        else {
          if (!codeLineDone && lineText) codeNode.appendData(lineText);
          codeNode.appendData("\n");
        }
        lineText = ""; codeLineDone = false;
        return;
      }
      if (isFenceLine(lineText)) {
        if (lineEl && lineEl.parentNode) lineEl.parentNode.removeChild(lineEl);
        lineEl = null; lineNode = null;
        startCode();
      } else if (!lineEl) {
        var ln = newLine(); lineEl = ln.div; lineNode = ln.node;
        if (lineText) lineNode.appendData(lineText);
        lineEl = null; lineNode = null;
      } else {
        lineEl = null; lineNode = null;
      }
      lineText = "";
    }
    /* MD_LIVE_V1: when text contains markdown, the whole bubble is re-rendered
       via renderMarkdown (DOM-safe) instead of raw text — the stream looks
       like a finished answer immediately, like opencode. While there's markdown it does full re-render
       (max 1x per rAF frame), otherwise it stays on the cheap line-DOM. */
    function mdDetect(t) {
      return /(^|\n)\s{0,3}(#{1,6}\s|[-*+]\s|\d+[.)]\s|>|```|\|)/.test(t) ||
             /\*\*[^*\n]+\*\*|`[^`\n]+`|\[[^\]\n]+\]\([^)\n]+\)/.test(t);
    }
    var _mdLast = 0, _mdTimer = null;
    var _mdCommitLen = 0, _mdDoneNodes = [], _mdTailNodes = [];
    var _mdTailEl = null, _mdTailNode = null, _mdTailStr = "", _mdTailRich = false;
    function _mdTailNeedRich(t) {
      return /(^|\n)\s{0,3}(#{1,6}\s|[-*+]\s|\d+[.)]\s|>|```|\|)|\*\*[^*\n]+\*\*|`[^`\n]+`|\[[^\]\n]+\]\([^)\n]+\)/.test(String(t || ""));
    }
    function _mdDropNodes(arr) {
      for (var _di = 0; _di < arr.length; _di++) {
        try { if (arr[_di] && arr[_di].parentNode) arr[_di].parentNode.removeChild(arr[_di]); } catch (eDN) {}
      }
    }
    function _mdSafeCut(t) {
      /* INCREMENTAL_MD_V1: commit complete markdown blocks at blank lines outside code fences */
      try {
        var lines = String(t || "").split("\n");
        if (lines.length < 2) return 0;
        var fence = false, pos = 0, cut = 0;
        for (var i = 0; i < lines.length - 1; i++) {
          var ln = lines[i];
          if (/^\s{0,3}```/.test(ln)) fence = !fence;
          pos += ln.length + 1;
          if (!fence && i < lines.length - 2 && ln.trim() === "") {
            var _next = "";
            for (var j = i + 1; j < lines.length; j++) {
              if (lines[j].trim() !== "") { _next = lines[j]; break; }
            }
            if (/^\s{0,3}(?:[-*+]|\d+[.)])\s+/.test(_next) || /^\s{2,}\S/.test(_next)) continue;
            if (_next && /^\[[^\]]+\]:\s*\S/.test(_next)) continue;
            if (_next && (/^\s*\|/.test(_next) || /^\s{0,3}>/.test(_next))) continue;  /* MD_TABLE_BQ_CUT_V2 */
            if (pos < String(t || "").length) cut = pos;
          }
        }
        return cut;
      } catch (eCut) { return 0; }
    }
    function rerenderMd(force) {
      var _nowMd = Date.now();
      var _gap = fullText.length > 8000 ? 350 : (fullText.length > 2500 ? 200 : 90);
      if (!force && mdOn && (_nowMd - _mdLast) < _gap) {  /* MD_LIVE_THROTTLE_V2: manje jank-a na dugom streamu */
        if (!_mdTimer) {
          _mdTimer = setTimeout(function () {
            _mdTimer = null;
            if (!finished) rerenderMd(true);
          }, Math.max(16, _gap - (_nowMd - _mdLast)));
        }
        return;
      }
      if (_mdTimer) { try { clearTimeout(_mdTimer); } catch (eMT) {} _mdTimer = null; }
      _mdLast = _nowMd;
      var _firstMd = !mdOn;
      mdOn = true;
      lineEl = null; lineNode = null; lineText = "";
      inCode = false; codeNode = null; codeLineDone = false;
      bubble.classList.add("md");
      if (_firstMd) {
        /* MD_FIRST_ENTER_CLEAR_V1: remove line-stream DOM before first markdown render */
        bubble.textContent = "";
        _mdCommitLen = 0; _mdDoneNodes = []; _mdTailNodes = [];
        _mdTailEl = null; _mdTailNode = null; _mdTailStr = ""; _mdTailRich = false;
      }
      var _cut = _mdSafeCut(fullText);
      if (_cut < _mdCommitLen) {
        _mdDropNodes(_mdDoneNodes); _mdDropNodes(_mdTailNodes);
        _mdDoneNodes = []; _mdTailNodes = []; _mdCommitLen = 0;
        _mdTailEl = null; _mdTailNode = null; _mdTailStr = ""; _mdTailRich = false;
      }
      if (_cut > _mdCommitLen) {
        /* MD_INCREMENTAL_V1: append only the newly completed block range instead of
           re-rendering the whole committed prefix on every blank line. */
        _mdDropNodes(_mdTailNodes); _mdTailNodes = [];
        _mdTailEl = null; _mdTailNode = null; _mdTailStr = ""; _mdTailRich = false;
        var _mdChunk = fullText.slice(_mdCommitLen, _cut);
        var _mdRoot = null;
        try { _mdRoot = renderMarkdown(_mdChunk); } catch (eMdR) { _mdRoot = document.createElement("div"); _mdRoot.textContent = _mdChunk; }
        if (_mdRoot) {
          bubble.appendChild(_mdRoot);
          _mdDoneNodes.push(_mdRoot);
        }
        _mdCommitLen = _cut;
      }
      var _mdTail = fullText.slice(_mdCommitLen);
      if (_mdTail) {
        /* MD_STABLE_TAIL_V2: plain tail (no markdown markers) appends text into one stable
           node -> no per-tick re-render/flicker while the answer is typing. */
        var _needRich = _mdTailNeedRich(_mdTail);
        if (!_needRich && _mdTailEl && _mdTailRich === false && _mdTailEl.parentNode === bubble) {
          if (_mdTailStr && _mdTail.indexOf(_mdTailStr) === 0) {
            var _tailDelta = _mdTail.slice(_mdTailStr.length);
            if (_tailDelta && _mdTailNode) _mdTailNode.appendData(_tailDelta);
          } else if (_mdTailNode) {
            _mdTailNode.data = _mdTail;
          }
          _mdTailStr = _mdTail;
        } else if (!_needRich) {
          _mdDropNodes(_mdTailNodes); _mdTailNodes = [];
          var _tp = el("div", "md-tail-plain");
          var _tpn = document.createTextNode(_mdTail);
          _tp.appendChild(_tpn);
          bubble.appendChild(_tp);
          _mdTailEl = _tp; _mdTailNode = _tpn; _mdTailStr = _mdTail; _mdTailRich = false;
          _mdTailNodes = [_tp];
        } else {
          _mdDropNodes(_mdTailNodes); _mdTailNodes = [];
          var _mdTailRoot = null;
          try { _mdTailRoot = renderMarkdown(_mdTail); } catch (eMdR2) { _mdTailRoot = document.createElement("div"); _mdTailRoot.textContent = _mdTail; }
          if (_mdTailRoot) {
            bubble.appendChild(_mdTailRoot);
            _mdTailEl = _mdTailRoot; _mdTailNode = null; _mdTailStr = _mdTail; _mdTailRich = true;
            _mdTailNodes = [_mdTailRoot];
          }
        }
      } else if (_mdTailEl) {
        _mdDropNodes(_mdTailNodes); _mdTailNodes = [];
        _mdTailEl = null; _mdTailNode = null; _mdTailStr = ""; _mdTailRich = false;
      }
      ensureCursor();
    }
    function write(chunk) {
      var s = String(chunk === undefined || chunk === null ? "" : chunk).replace(/\r\n?/g, "\n");
      if (!s) return;
      var wasNear = nearBottom(logBox);
      var parts = s.split("\n");
      if (mdOn) {
        for (var j = 0; j < parts.length; j++) {
          fullText += parts[j];
          if (j < parts.length - 1) fullText += "\n";
        }
        rerenderMd();
      } else {
        for (var i = 0; i < parts.length; i++) {
          appendToCurrent(parts[i]);
          fullText += parts[i];
          if (i < parts.length - 1) {
            endLine();
            fullText += "\n";
          }
        }
        if (mdDetect(fullText.length > 400 ? fullText.slice(-400) : fullText)) rerenderMd();  /* MD_DETECT_TAIL_V1 */
      }
      ensureCursor();
      if (wasNear && _stick && logBox) stickJump(logBox);
    }
    function finish() {
      if (finished) return;
      finished = true;
      if (_mdTimer) { try { clearTimeout(_mdTimer); } catch (eMT2) {} _mdTimer = null; }
      if (mdOn) {
        rerenderMd(true);
        bubble.classList.remove("streaming");
        ensureCursor();
        if (logBox && _stick) stickJump(logBox);  /* LINE_FINISH_STICK_RESPECT_V1 */
        return;
      }
      if (inCode) {
        if (isFenceClose(lineText)) endCode();
        else {
          if (!codeLineDone && lineText) codeNode.appendData(lineText);
          lineText = "";
          endCode();
        }
      } else if (!lineEl && lineText) {
        var ln = newLine(); lineEl = ln.div; lineNode = ln.node;
        lineNode.appendData(lineText); lineEl = null; lineNode = null; lineText = "";
      }
      bubble.classList.remove("streaming");
      ensureCursor();
      /* FOLLOW_BOTTOM_FIX_V1: after tool cards nearBottom() falsely triggers (cards
         changed scrollHeight), so scrolling up was overridden. Uses stick. */
      if (logBox && _stick) stickJump(logBox);
    }
    /* STEP_TRANSCRIPT_V1: text the model spoke BEFORE the tool call goes
       chronologically into the transcript (above that command), and the bubble is reset for the next
       step. Finale stays in the bubble. Before, everything was dumped into one bubble
       below all cards -> "talking to itself". */
    function reset() {
      if (_mdTimer) { try { clearTimeout(_mdTimer); } catch (eMT4) {} _mdTimer = null; }
      fullText = "";
      finished = false;
      mdOn = false;
      inCode = false;
      codeNode = null;
      codeLineDone = false;
      lineEl = null; lineNode = null; lineText = "";
      _mdLast = 0;
      _mdCommitLen = 0; _mdDoneNodes = []; _mdTailNodes = [];
      _mdTailEl = null; _mdTailNode = null; _mdTailStr = ""; _mdTailRich = false;
      bubble.textContent = "";
      bubble.classList.add("streaming");
      bubble.classList.remove("md");
      ensureCursor();
    }
    return {
      write: write,
      finish: finish,
      reset: reset,
      cutToBlock: function (tlBox) {
        if (finished || !tlBox) return false;
        var t = String(fullText || "");
        if (!t.trim()) return false;
        var say = el("div", "lp-say md");
        try { say.appendChild(renderMarkdown(t)); } catch (e) { say.textContent = t; }
        tlBox.appendChild(say);  /* STEP_TRANSCRIPT_V2: chronological BOTTOM of the list (insertBefore was
                                    pushing the story BETWEEN the previous two cards) */
        fullText = "";
        lineEl = null; lineNode = null; lineText = "";
        inCode = false; codeNode = null; codeLineDone = false; mdOn = false;
        if (_mdTimer) { try { clearTimeout(_mdTimer); } catch (eMT3) {} _mdTimer = null; }
        _mdCommitLen = 0; _mdDoneNodes = []; _mdTailNodes = [];
        _mdTailEl = null; _mdTailNode = null; _mdTailStr = ""; _mdTailRich = false;
        bubble.classList.remove("md");
        bubble.textContent = "";
        ensureCursor();
        return true;
      },
      text: function () { return fullText; }
    };
  }

  /* ---- chat ---- */
  var _lastUsage = { model: "auto", tokens: null, cost: null, ctx: 0, pct: 0 };
  var _bgPolled = {};
  function _bgJobFetch(id) {
    return fetchJSON("/bgjobs?id=" + encodeURIComponent(id), { timeout: 8000 });
  }
  function pollBgJob(jid, jsid) {  // BACKGROUND_MODE_V1 + BG_JOB_RESUME_V1
    jid = String(jid || "");
    if (!jid || _bgPolled[jid]) return;
    _bgPolled[jid] = true;
    var n = 0, delay = 3000, iv = null, errs = 0;
    function _stopPoll() { try { clearTimeout(iv); } catch (eSP) {} delete _bgPolled[jid]; }
    function _tick() {
      n++;
      _bgJobFetch(jid).then(function (d) {
        if (!d || !d.state) { _stopPoll(); return; }  /* BG_POLL_404_STOP_V1 */
        errs = 0;
        if (d.state === "running") {
          if (n % 20 === 0) delay = Math.min(15000, delay + 2000);  /* BG_POLL_BACKOFF_V1 */
          iv = setTimeout(_tick, delay);
          return;
        }
        _stopPoll();
        if (d.state === "done") {
          var _say = String(d.say || "");
          if (typeof showToast === "function") showToast("Background job finished: " + _say.slice(0, 80));
          try { notifyDone(_say || "Background job finished"); } catch (eBGn) {}
          try { if (jsid && String(jsid) === String(getSid())) refreshCurrentSession(); } catch (eBGr) {}
        } else {
          if (typeof showToast === "function") showToast("Background job: error " + String(d.err || "").slice(0, 60));
        }
      }).catch(function () {
        errs++;
        if (errs <= 5) {  /* BG_POLL_TRANSIENT_RETRY_V1 */
          delay = Math.min(15000, delay + 2000);
          iv = setTimeout(_tick, delay);
        } else _stopPoll();
      });
    }
    iv = setTimeout(_tick, delay);
  }
  function loadBgJobsResume() {
    try {
      if (!token()) {
        try {
          if (_authGate && _authGate.then) {
            _authGate.then(function () { if (token()) loadBgJobsResume(); }, function () {});
            return;
          }
        } catch (eBGAG) {}
        return;
      }
      var _p = fetchJSON("/bgjobs", { timeout: 5000 }).catch(function () { return {}; });
      _p.then(function (j) {
        ((j && j.jobs) || []).forEach(function (jb) {
          if (!jb || !jb.job_id) return;
          if (jb.state === "running") pollBgJob(jb.job_id, jb.sid || "");
          else if (jb.sid && String(jb.sid) === String(getSid())) {
            try { refreshCurrentSession(); } catch (eBGD) {}  /* BG_DONE_REFRESH_V1: job finished while page was closed */
          }
        });
      }).catch(function () {});
    } catch (eBGR0) {}
  }
  /* DOUBLE_SEND_GUARD_V1 (2026-12-04): double Enter/click within the same tick sends
     ONLY one request. sendIsStop() was late because the "stop" flag is set only
     after await; this flag is set synchronously and cleared in finally. */
  var _activeTurnWrap = null;   /* STEER_INLINE_V1: instrukcija usred rada ide u tok, ne ispod odgovora */
  function showSteerNote(text) {
    var w = _activeTurnWrap;
    try {
      if (w && w.parentNode) {
        var box = w.querySelector(".tools.turn-flow");
        var note = el("div", "steer-note", "↪ " + (_uiLang() === "en" ? "New instruction" : "New instruction") + ": " + String(text || "").slice(0, 300));
        if (box) box.appendChild(note); else if (w) w.appendChild(note);
        var lb = $("log"); if (lb && _stick) stickJump(lb);
        return;
      }
    } catch (eSN) {}
    sayUser(text);
  }
  function steerSubagent(text, ssid, files) {
    text = String(text || "").trim();
    if (!text && !(files && files.length)) return false;
    try { sayUser(text); } catch (eSU) {}
    var _inp = $("input"); if (_inp) { _inp.value = ""; try { autoGrow(); } catch (eAG) {} }
    try { _attFiles(ssid).length = 0; _attFiles(getSid()).length = 0; if (typeof renderAttachments === "function") renderAttachments(); } catch (eSAC) {}  /* SUB_STEER_CLEAR_ATT_V1 */
    fetchJSON("/steer", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ sid: ssid, text: text, files: (files || []).map(function (f) { return f.filename || ""; }).filter(Boolean) }),
      timeout: 12000 }).then(function (r) {
        if (r && r.not_running) {
          try { appendMsg("bot", el("div", "bubble muted", "Child agent already finished — instruction not delivered.")); } catch (eND) {}
        }
      }).catch(function (e) {
        try { appendMsg("bot", el("div", "bubble muted", "Steer failed: " + ((e && e.message) || "error"))); } catch (eSE) {}
      });
    return true;
  }
  function btwAsk(question, sid) {
    var q = String(question || "").trim();
    if (!q) return;
    var wrap = el("div", "bubble btw-card");
    try { wrap.dataset.sid = String(sid || getSid() || ""); } catch (eBSID) {}
    try {
      var _bsk = String(sid || getSid() || "");
      if (_bsk) { var _ba = _ephemBySid[_bsk] || (_ephemBySid[_bsk] = []); if (_ba.indexOf(wrap) < 0) _ba.push(wrap); }
    } catch (eBSt) {}
    var head = el("div", "btw-head", "◈ /btw · side question (not saved to history)");
    var qb = el("div", "btw-q", q);
    var ab = el("div", "btw-a muted", "…");
    wrap.appendChild(head); wrap.appendChild(qb); wrap.appendChild(ab);
    if (!sid || String(sid) === String(getSid())) appendMsg("bot", wrap);
    try { if (_stick) stickJump($("log")); } catch (eBTW0) {}
    fetchJSON("/btw", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ sid: sid || getSid(), text: q }), timeout: 70000 }).then(function (r) {
      if (r && r.ok && r.say) {
        ab.classList.remove("muted");
        ab.textContent = "";
        try { ab.appendChild(renderMarkdown(r.say)); } catch (eBTW1) { ab.textContent = r.say; }
        var cp = el("button", "linkbtn", "Copy");
        cp.type = "button";
        cp.onclick = function () { try { copyText(r.say); showToast("Copied"); } catch (e) {} };
        head.appendChild(cp);
      } else {
        ab.textContent = "Error: " + ((r && r.err) || "no answer");
      }
      try { if (_stick) stickJump($("log")); } catch (eBTW2) {}
    }).catch(function (e) { ab.textContent = "Error: " + ((e && e.message) || "failed"); });
  }
  function send(text, sidTarget, attachmentsArg, opts) {
    opts = opts || {};
    var _btwM = /^\/btw\s+([\s\S]+)$/i.exec(String(text || "").trim());
    if (_btwM) {
      var _bsid = sidTarget || getSid();
      try { saveInputDraft(_bsid, ""); } catch (eBtwD) {}
      var _bi = $("input"); if (_bi && (!sidTarget || sidTarget === getSid())) { _bi.value = ""; try { autoGrow(); } catch (eBtwI) {} }
      btwAsk(_btwM[1], _bsid);
      return true;
    }
    if (String(getSid() || "").startsWith("sub-")) {
      return steerSubagent(text, getSid(), attachmentsArg || []);
    }
    text = (text || "").trim();
    if (sidTarget && sidTarget !== getSid()) { try { openTabSession(sidTarget); } catch (eST0pre) {} }
    var _attSid = getSid();
    var _attList = attachmentsArg ? [].concat(attachmentsArg) : _attFiles(_attSid);
    var _attReady = _attList.filter(function (f) { return f && !f.loading && f.filename; });
    var _attBusy = _attList.some(function (f) { return f && f.loading; });
    if (!text && !_attReady.length) { _resumeSend = false; return false; }   // RESUME_FLAG_RESET_V1
    if (_attBusy) {
      try { if (typeof showToast === "function") showToast(_uiLang() === "en" ? "Wait for the attachment upload to finish…" : "Sačekaj da se prilog učita…"); } catch (eAB0) {}
      return false;
    }
    if (!text && _attReady.length) {
      var _hasImgAtt = _attReady.some(function (f) { return f.is_image; });
      text = (_uiLang() === "en")
        ? (_hasImgAtt ? "Describe the attached image." : "Read and analyze the attached file.")
        : (_hasImgAtt ? "Opiši priloženu sliku." : "Pročitaj i analiziraj priloženi fajl.");
    }
    var curSid = getSid();
    var st = _sess(curSid);
    if ((st.sending || st.es || st.remoteActive) && !opts.forceNew) {  // SEND_NEW_SESSION_V1: Send always sends a real new message
      var _act0 = midRunAction(text);
      if (_act0 === "noop") return false;
      if (_act0 === "stop") {
        var _inp0 = $("input");
        if (_inp0 && String(_inp0.value || "").trim() === text) {
          _inp0.value = ""; _lastInput = "";
          try { autoGrow(); } catch (eSC) {}
        }
        stopRun(curSid); return true;
      }
      /* STEER_CHAT_V1: normal Send/Enter while busy = normal chat message injected into the
         current turn (agent considers it and continues). Queue panel only via Queue button. */
      var _sfiles = _attReady.slice();
      if (!attachmentsArg) { try { _attList.length = 0; } catch (eAQ0) {} renderAttachments(); }
      if (_act0 === "interrupt") {
        var _inpI = $("input");
        if (_inpI && String(_inpI.value || "").trim() === text) { _inpI.value = ""; _lastInput = ""; try { autoGrow(); } catch (eSCI) {} }
        try { saveInputDraft(curSid); } catch (eNDI) {}
        try { stopRun(curSid); } catch (eINT0) {}
        setTimeout(function () { try { send(text, curSid, _sfiles); } catch (eINT1) {} }, 220);
        return true;
      }
      steerRun(text, curSid, _sfiles);
      return true;
    }
    /* TOKEN_PRECHECK_V1 */
    if (!token()) {
      _resumeSend = false;
      var _tb = "Token missing — enter token (X-Token) in the top-right field or open /ui#token=…";
      showAuthBanner(_tb);
      try { if (typeof showToast === "function") showToast(_tb); } catch (eT) {}
      focusToken();
      return false;
    }
    st.sending = true;
    try { st._seenSeq = {}; st._lastId = ""; st._sseRetries = 0; st._fallbackReplay = false; st.streamDone = false; } catch (eSID0) {}
    var mySeq = ++st.seq;
    try { st.abort = (typeof AbortController !== "undefined") ? new AbortController() : null; } catch (eAbc) { st.abort = null; }
    closeStream(curSid);
    hideMenu();
    /* STICK_FOLLOW_V4: always follow the bottom when a new turn starts. */
    stickForce();
    if (!opts.skipUser) { sayUser(text, curSid, _attReady); }
    setSid(curSid);
    ensureTab(curSid);
    renderSessionTabs();
    renderRecentSessions();
    updateEmpty();
    setSendBusy(true, curSid);
    showStop(true);
    try { _subWatchStart(curSid); } catch (eSW0) {}
    if (!opts.preserveInput) {
      if ($("input").value) {
        _undoStack.push($("input").value);
        if (_undoStack.length > 200) _undoStack.shift();
        _redoStack = [];
      }
      $("input").value = "";
      _lastInput = "";
      updateUndoBtns();
      autoGrow();
      try { saveInputDraft(curSid); } catch (eD0) {}
    }

    var currentAttachments = _attReady.slice();
    liveReset();
    try { _clearLiveBubble(); } catch (eLBC) {}
    var shell = addMessage("bot", "", { ts: Date.now() });
    var wrap = shell.wrap, bubble = shell.bubble;
    _activeTurnWrap = wrap;
    /* LIVE_TURN_KEEP_V1: remember the live DOM per session so tab switch/reopen keeps it. */
    try { _LIVE_TURN_WRAPS[curSid] = wrap; wrap.dataset.liveTurn = "1"; } catch (eLTW) {}
    bubble.textContent = "";
    var _toolsUserToggled = false;
    // UI_FLOW_V2 (20.12.2026): one chronological flow inside the message:
    // status (live status bar) -> reasoning -> steps/tools/text -> final answer.
    // No duplicate panels/cards and no sticky elements overlapping.
    /* TOOLS_COLLAPSED_V1: steps/tools are hidden in a collapsed <details>; click to inspect. */
    var toolsDetails = el("details", "turn-steps");
    toolsDetails.open = false;
    toolsDetails.hidden = true;  /* STEPS_ONLY_WHEN_CONTENT_V1 */
    var toolsSummary = el("summary", "turn-steps-sum", (_uiLang() === "en" ? "Steps" : "Koraci"));
    toolsDetails.appendChild(toolsSummary);
    var toolsBox = el("div", "tools turn-flow");
    toolsDetails.appendChild(toolsBox);
    try { toolsSummary.addEventListener("click", function () { _toolsUserToggled = true; }); } catch (eTSU) {}
    wrap.insertBefore(toolsDetails, bubble);
    var liveRoot = el("div", "live-panels");
    wrap.insertBefore(liveRoot, toolsDetails);
    liveMount(liveRoot);
    var tlBox = toolsBox;  /* STEP_TRANSCRIPT_V1: outputs go into the same flow as tool cards */
    function refreshStepsSummary() {
      try {
        var _ch = toolsBox.children ? Array.prototype.slice.call(toolsBox.children) : [];
        var _tc = _ch.filter(function (c) {
          return !(c.classList && (c.classList.contains("lp-say") || c.classList.contains("step-receipt") || c.classList.contains("compaction-divider")));
        });
        try { toolsDetails.hidden = (_ch.length === 0); } catch (eTSH) {}
        var _items = _tc.map(function (c) {
          var _nm = (c.getAttribute && c.getAttribute("data-tool")) || (c.querySelector && (c.querySelector(".tool-name") || {}).textContent) || "tool";
          var _run = !!(c.classList && c.classList.contains("run"));
          var _err = !!(c.classList && c.classList.contains("err"));
          return { name: String(_nm), running: _run, ok: !_run && !_err, cat: (c.getAttribute && c.getAttribute("data-cat")) || "" };
        });
        var _sum = _stepsSummary(_items);
        toolsSummary.textContent = _sum.label;
        toolsSummary.title = _sum.title;
        try { toolsDetails.setAttribute("data-running", _sum.run > 0 ? "1" : "0"); } catch (eDR0) {}
      } catch (eTS0) {}
    }
    refreshStepsSummary();
    // LIVE_START_V1: status/elapsed vidljiv odmah (ne cekamo prvi server event)
    livePhase("thinking", "sending");
    try { showTakeover(true); } catch (e) {}
    try { planReset(); } catch (e) {}
    liveStatus("thinking…", {});
    var got = "";
    /* toolsBox is created above (UI_FLOW_V2) */
    var t0 = (window.performance && performance.now) ? performance.now() : Date.now();

    // ULTRA_GLATKI_STREAM_V1 -> LINE_STREAM_V1: akumuliraj tokene, renderuj
    // gotove linije u rAF-u (max 1 DOM update po frame-u), stick-to-bottom.
    var streamBuffer = "";
    var streamEnded = false;
    var streamRaf = null;
    var lineStream = makeLineStream(bubble);
    /* REASONING_BLOCK_V1: lazily create collapsible reasoning block above answer. */
    var reasonCtl = null;
    var _answerStarted = false;
    function reasonEnsure() {
      if (!reasonCtl) {
        reasonCtl = makeReasoningBlock(wrap, bubble);
        try { wrap.__reasonCtl = reasonCtl; } catch (eRCW) {}
      }
      return reasonCtl;
    }
    var _myReasonHook = { append: function (txt) { try { reasonEnsure().append(txt); } catch (eRH) {} } };
    _activeReason = _myReasonHook;
    var _raf = (typeof requestAnimationFrame === "function")
      ? requestAnimationFrame
      : function (fn) { return setTimeout(fn, 16); };
    function startTypewriter() {
      if (streamRaf) return;
      streamRaf = _raf(function () {
        streamRaf = null;
        if (mySeq !== st.seq) { streamBuffer = ""; return; }
        if (streamBuffer) {
          var chunk = streamBuffer;
          streamBuffer = "";
          var _lb = $("log");
          lineStream.write(chunk);
          got = lineStream.text();
          try {
            var _nw = Date.now();
            if (_nw - _draftTs > 700) { _draftTs = _nw; saveDraft(curSid, got); }
          } catch (eD) {}
          if (_lb && _stick && getSid() === curSid) stickJump(_lb);   /* FOLLOW_BOTTOM_FIX_V1 + TAB_ISOLATION */
        }
        if (streamBuffer) startTypewriter();
      });
    }

    var _openToolCards = {};   /* TOOL_FALLBACK_DEDUPE_V1: jedan card po tool pozivu */
    var _lastToolByName = {};
    var _openToolSeq = 0;
    var _lastResSig = "", _lastResTs = 0;
    var _streamReady = openStream(curSid, function (chunk) {
      if (chunk && !_answerStarted) {
        _answerStarted = true;
        try { if (reasonCtl) reasonCtl.markAnswerStart(); } catch (eRm) {}
        try { livePhase("answering", ""); } catch (eLPAns) {}  /* STATUS_ANSWERING_V1 */
      }
      streamBuffer += chunk;
      startTypewriter();
    }, function (d) {
      try {  /* STEP_TRANSCRIPT_V2: flush tipkace PA rezani, inace dio price ostane u bubble-u
                 i ispada ispod kartica ("price sam sebi"). */
        if (d && (d.type === "toolevent" || d.type === "tool_call")) {
          if (streamBuffer) { lineStream.write(streamBuffer); streamBuffer = ""; }
          var _cut = lineStream.cutToBlock(tlBox);
          /* OPENCODE_STEPS_COLLAPSED_V1: work text stays in the flow, steps stay collapsed */
          if (_cut) { try { toolsDetails.hidden = false; } catch (eTO0) {} }
        }
        try { if (d && d.type !== "tool_result") { toolsDetails.hidden = false; } } catch (eTO1) {}
        try { refreshStepsSummary(); } catch (eTO2) {}
        try { var _lbw = $("log"); if (_lbw && _stick && getSid() === curSid) stickJump(_lbw); } catch (eTO3) {}
      } catch (e) {}
      /* TOOLCARD_CLEAN_V1: app.js uvijek crta .tool-card kartice (panel drzi status/fazu). */
      /* toolsBox lives inside toolsDetails which is already inserted before bubble */
      var _evType = String((d && d.type) || "");
      if (_evType === "compaction") {
        try { renderCompactionMarker(d, (typeof wrap !== "undefined" && wrap) ? wrap : null); } catch (eCM0) {}
        try { refreshStepsSummary(); } catch (eCM1) {}
        try { updateBgActivity(); } catch (eCM2) {}
        return;
      }
      var _isStart = _evType === "toolevent" || _evType === "tool_call";
      var _isRes = _evType === "tool_result";
      var _tname = String((d && (d.name || d.tool || d.action)) || "tool");
      if (_isStart) {
        try { liveStatus(toolStepStatus(_tname, d && d.args, d), {}); } catch (eLS0) {}
        var _fp = _tname + "|" + JSON.stringify((d && (d.args !== undefined ? d.args : (d.preview || ""))) || "");
        var _key = null;
        if (d && d.id !== undefined && d.id !== null) _key = "id:" + d.id;
        else {
          var _ks0 = Object.keys(_openToolCards);
          for (var _kx = 0; _kx < _ks0.length; _kx++) {
            var _rc0 = _openToolCards[_ks0[_kx]];
            if (_rc0 && _rc0.name === _tname && _rc0.fp === _fp && (Date.now() - Number(_rc0.ts || 0)) < 2000) { _key = _ks0[_kx]; break; }
          }
          if (!_key) _key = _tname + ":" + (++_openToolSeq);
        }
        if (!_openToolCards[_key]) {  /* TOOL_UPSERT_BY_ID_V1: ignore duplicate start for same id/fingerprint */
          var _c1 = renderToolCard(d);
          try { _openToolCards[_key] = { node: _c1, name: _tname, args: d && d.args, preview: d && d.preview, fp: _fp, ts: Date.now() }; _lastToolByName[_tname] = _openToolCards[_key]; } catch (eOC) {}
          toolsBox.appendChild(_c1);
        }
      } else if (_isRes) {
        var _resHasId = !!(d && d.id !== undefined && d.id !== null);
        var _key2 = _resHasId ? ("id:" + d.id) : null;
        var _pick = null;
        if (_key2 && _openToolCards[_key2]) _pick = _key2;
        if (!_pick && !_resHasId) {
          /* TOOL_RESULT_MATCH_V1: parallel same-name calls -> prefer matching args/preview */
          var _wantSig = JSON.stringify(d && (d.args || d.preview || "") || "");
          var _ks = Object.keys(_openToolCards);
          for (var _ki = 0; _ki < _ks.length; _ki++) {
            var _c = _openToolCards[_ks[_ki]];
            if (_c && _c.name === _tname && JSON.stringify(_c.args || _c.preview || "") === _wantSig) { _pick = _ks[_ki]; break; }
          }
          if (!_pick) {
            for (var _kj = 0; _kj < _ks.length; _kj++) {
              if (_openToolCards[_ks[_kj]] && _openToolCards[_ks[_kj]].name === _tname) { _pick = _ks[_kj]; break; }
            }
          }
        }
        /* TOOL_RESULT_DEDUPE_V2: a repeated result with no matching open call must not
           create a second completed card (e.g. reconnect/replay/duplicate event). */
        var _resSig = _tname + "|" + String(d && d.ok !== false) + "|" + String(d && d.text || "").slice(0, 240) + "|" + String(d && d.id || "");
        if (!_pick) {
          if (_resSig === _lastResSig && (Date.now() - _lastResTs) < 1500) {
            refreshStepsSummary();
            return;
          }
        }
        _lastResSig = _resSig; _lastResTs = Date.now();
        /* DIFF_CARD_V1: when the tool returns a diff, show a diff card instead of plain output */
        var hasDiff = !!(d && typeof d.diff === "string" && d.diff.length);
        var _updRec = _pick ? _openToolCards[_pick] : null;
        if (_updRec && !hasDiff && _updRec.node && typeof _updRec.node.__result === "function") {
          try { _updRec.node.__result(d); } catch (eUR) { try { toolsBox.appendChild(renderToolCard(d)); } catch (eUR2) {} }
          delete _openToolCards[_pick];
          try { if (_lastToolByName[_tname] === _updRec) delete _lastToolByName[_tname]; } catch (eLT0) {}
        } else {
          if (_pick) {
            try { if (_openToolCards[_pick].node && _openToolCards[_pick].node.parentNode) _openToolCards[_pick].node.parentNode.removeChild(_openToolCards[_pick].node); } catch (eOR) {}
            delete _openToolCards[_pick];
          }
          toolsBox.appendChild(hasDiff ? renderDiffCard(d) : renderToolCard(d));
        }
      } else if (_evType === "step_receipt") {
        try { renderStepReceipt(d, toolsBox); } catch (eSR0) {}
      } else if (_evType === "tool_output" || _evType === "tool_progress") {
        try {
          var _recLive = null;
          if (d && d.id !== undefined && d.id !== null && _openToolCards["id:" + d.id]) _recLive = _openToolCards["id:" + d.id];
          if (!_recLive) _recLive = _lastToolByName[_tname] || null;
          if (_recLive && _recLive.node) {
            var _lv = _recLive.node.querySelector(".tool-live");
            if (!_lv) {
              _lv = el("div", "tool-live");
              try { _recLive.node.appendChild(_lv); } catch (eAL) {}
            }
            if (_lv) {
              var _lvt = _evType === "tool_output" ? ("$ " + String(d.text || "").replace(/\s+$/, ""))
                        : ((_uiLang() === "en" ? "preparing args… " : "pripremam args… ") + String(d.chars || 0) + " B");
              _lv.textContent = (_lv.textContent ? _lv.textContent + "\n" : "") + _lvt;
              if (_lv.textContent.length > 1200) _lv.textContent = "…" + _lv.textContent.slice(-1200);
              try { _lv.scrollTop = _lv.scrollHeight; } catch (eLV2) {}
            }
            try { liveStatus(toolStepStatus(_tname, _recLive.args, (_evType === "tool_output" ? { _out: true, name: _tname, args: _recLive.args } : d)), {}); } catch (eLS1) {}
          }
        } catch (eTL) {}
      } else {
        var hasDiff2 = !!(d && typeof d.diff === "string" && d.diff.length);
        toolsBox.appendChild(hasDiff2 ? renderDiffCard(d) : renderToolCard(d));
      }
      refreshStepsSummary();
      var box = $("log");
      if (box && _stick && getSid() === curSid) stickJump(box);   /* STICK_BOTTOM_FIX_V1 */
    }, mySeq, st, function () {
      try { if (reasonCtl && reasonCtl.reset) reasonCtl.reset(); } catch (eRRz) {}
      try {  /* RESET_KEEP_WORK_V1: never silently erase streamed work text on gama_reset */
        if (streamBuffer) { lineStream.write(streamBuffer); streamBuffer = ""; }
        var _prevWork = String(lineStream.text() || "");
        if (_prevWork.trim()) {
          lineStream.cutToBlock(tlBox);
          try { toolsDetails.hidden = false; } catch (eTO0r) {}
          try { refreshStepsSummary(); } catch (eTO2r) {}
        }
      } catch (eGRp) {}
      streamBuffer = "";
      got = "";
      _answerStarted = false;
      try { lineStream.reset(); } catch (eGR2) {}
    }, function (txt) {
      try { reasonEnsure().append(String(txt)); } catch (eOR0) {}
    }).catch(function () { /* fallback: /chat carries everything */ });

    var payload = { text: text, sid: curSid };
    if (_resumeSend) { payload.resume = true; _resumeSend = false; }  // trosi se tacno jednom  // CHECKPOINT_RESUME_V1
    /* BACKGROUND_MODE_V1: background mode is one-shot and never silently drops attachments. */
    if (window.__bgMode && !currentAttachments.length) {
      payload.background = true;
      window.__bgMode = false;
      try { if (typeof _syncComposerMenuState === "function") _syncComposerMenuState(); } catch (eBG0) {}
    } else if (window.__bgMode && currentAttachments.length) {
      window.__bgMode = false;
      try { if (typeof _syncComposerMenuState === "function") _syncComposerMenuState(); } catch (eBG1) {}
    }
    if (currentAttachments.length > 0) {
      payload.files = currentAttachments.map(function (f) { return f.filename; });
      /* MULTIMODAL_INLINE_V1: images also as images[] (vision inline / structured fallback server-side) */
      var _imgs = currentAttachments.filter(function (f) { return f.is_image && f.path; })
        .map(function (f) { return f.path; });
      if (_imgs.length) payload.images = _imgs.slice(0, 4);
      if (!attachmentsArg) { try { _attList.length = 0; } catch (eACL) {} renderAttachments(); }
    }
    try { if (typeof toolModeCurrent === "function") payload.tool_mode = toolModeCurrent(); } catch (eTM0) {}
    var _m = modelValue();
    if (_m) payload.model = _m;
    try { var _effS = reasoningEffort(); if (_effS && _effS !== "auto") payload.reasoning_effort = _effS; } catch (eEF) {}
    payload.mode = (loadMode() === "plan") ? "plan" : "act";  /* MODE_PILL_V1 */
    try { if (localStorage.getItem("gama_manual_approve") === "1") payload.approve_edits = true; } catch (eAp) {}  // OWNER_NO_APPROVALS_V1: default without approval prompts
    slSet("slModel", "model: " + (_m || "auto"));
    var _sidSend = curSid;
    slSet("slSid", "sid: " + _sidSend.slice(0, 8));
    var _snSend = $("slSid"); if (_snSend) _snSend.title = _sidSend;
    var _logBox0 = $("log");
    var wasNear = _logBox0 ? nearBottom(_logBox0) : true;
    // RETRY_429_V1: if the session is busy, wait and retry (context is not lost)
    function _postChat(attempt) {
      if (mySeq !== st.seq || !st.sending) {
        var _ae = new Error("abort"); _ae.name = "AbortError";
        return Promise.reject(_ae);
      }
      var _opts = {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload)
      };
      if (st.abort) _opts.signal = st.abort.signal;
      return fetchJSON("/chat", _opts).catch(function (e) {
        if (mySeq !== st.seq) throw e;
        if (e && (e.status === 429 || e.status === 503) && attempt < 8) {
          var ra = (e.body && e.body.retry_after) ? Number(e.body.retry_after) : 2;
          liveStatus("previous answer is finishing… waiting " + ra + "s", {});
          return new Promise(function (res) { setTimeout(res, Math.max(1, ra) * 1000); })
            .then(function () { return _postChat(attempt + 1); });
        }
        throw e;
      });
    }
    Promise.resolve(_streamReady).catch(function () {}).then(function () { return _postChat(0); }).then(function (j) {
      if (mySeq !== st.seq || !st.sending) return;
      if (j && j.background && j.job_id) {  // BACKGROUND_MODE_V1: job primljen
        try { if (lineStream) lineStream.write("Running in background (job " + String(j.job_id).slice(0, 12) + ")…"); } catch (e0) {}
        try { finishTurn(true); } catch (eFB) {}
        try { closeStream(curSid); } catch (e1) {}
        setSendBusy(false);
        if (typeof showToast === "function") showToast("Running in background…");
        pollBgJob(j.job_id, j.sid);
        return;
      }
      var t1 = (window.performance && performance.now) ? performance.now() : Date.now();
      var logBox = $("log");
      /* FOLLOW_BOTTOM_FIX_V1: do NOT re-measure (cards have already changed height). */
      closeStream(curSid);  /* TAB_STREAM_ISOLATION_V1: close only THIS session stream, never another tab */
      streamEnded = true;
      if (streamBuffer) { lineStream.write(streamBuffer); streamBuffer = ""; }
      var streamedText = lineStream.text();
      lineStream.finish();
      got = streamedText;
      var wall = (t1 - t0) / 1000;
      j = j || {};
      // FINAL_TEXT_BOTTOM_V1: the final text is ALWAYS rendered in the bubble below
      // the tool card/panel; if the stream produced no text, take "say" from the response.
      // FINAL_MARKDOWN_V1: one canonical render at the end; no duplication and no raw markdown.
      var _lastWork = "";
      try {
        var _wss = wrap ? wrap.querySelectorAll(".turn-flow .lp-say, .turn-flow .dlg-answer") : [];
        if (_wss && _wss.length) _lastWork = String(_wss[_wss.length - 1].innerText || "").trim();
      } catch (eLW0) {}
      var _stepsHaveWork = false;
      try { _stepsHaveWork = !!(wrap && wrap.querySelector(".turn-flow .lp-say")); } catch (eSW0) {}
      var _fallbackWork = _stepsHaveWork ? "" : _lastWork;
      var finalText = answerText(j) || streamedText || _fallbackWork || (_uiLang() === "en" ? "(no final text returned — see reasoning/steps above)" : "(nema završnog teksta — vidi Reasoning/Koraci iznad)");
      if (getSid() !== curSid) {
        try {
          wrap.__finalText = String(finalText || "");
          if (wrap.__diffs && Object.keys(wrap.__diffs).length) _TURN_DIFFS_BY_SID[curSid] = wrap.__diffs;
          renderTurnChanges(wrap);
        } catch (eTCBg) {}
        try { saveLog("bot", finalText, curSid); saveDraft(curSid, ""); } catch (eBG0) {}
        st.dirty = true;
        try { closeStream(curSid); } catch (eBG1) {}
        return;
      }
      /* RETURNED_MIDRUN_V1: if the user switched away and came back while this turn was
         running, the visible DOM was rebuilt by openSession(); refresh it with the final
         history (reasoning + tool steps) instead of writing into a detached old bubble. */
      try {
        if (wrap && !document.body.contains(wrap)) {
          try { refreshCurrentSession(); } catch (eRF0) {}
        }
      } catch (eRF1) {}
      /* FOLLOW_BOTTOM_FIX_V1 (2026-12-04): one decision for the whole turn = whether the user
         was looking at the bottom when the response started. Previously wasNear was re-measured AFTER inserted
         tool cards (+48px tolerance), so scrolling up could get overridden. */
      var keepBottom = wasNear && _stick && !_userWant;  /* SCROLL_NO_FINISH_YANK_V1 */
      /* FINAL_NO_FADE_V1: instant canonical swap (no opacity flash / perceived restart). */
      var _swapFade = false;
      var _reasonFinal = j.reasoning_content || j.reasoning || j.reason_text || "";
      if (_reasonFinal) {
        try { reasonEnsure().setFinal(String(_reasonFinal)); } catch (eRF) {}
      }
      try { if (reasonCtl) reasonCtl.markAnswerStart(); } catch (eRC) {}
      try { if (reasonCtl && reasonCtl.finish) reasonCtl.finish(); } catch (eRFn) {}
      var _sameFinalBubble = false;
      try {
        var _normFT = function (x) { return String(x || "").replace(/\r\n?/g, "\n").replace(/[ \t]+\n/g, "\n").trim(); };
        var _finalHasMd = /(^|\n)\s{0,3}(#{1,6}\s|[-*+]\s|\d+[.)]\s|>|```|\|)|\*\*[^*\n]+\*\*|`[^`\n]+`|\[[^\]\n]+\]\([^)\n]+\)/.test(String(finalText || ""));
        var _bubbleRenderedMd = bubble.classList.contains("md");
        /* FINAL_SAME_GUARD_V2: only keep the streamed DOM when it is already markdown-rendered
           (or the final text has no markdown at all); otherwise render canonical markdown. */
        _sameFinalBubble = !!(streamedText && _normFT(finalText) === _normFT(streamedText)
          && String(bubble.textContent || "").trim()
          && (_bubbleRenderedMd || !_finalHasMd));
      } catch (eSFB0) {}
      if (_sameFinalBubble) {  /* FINAL_NO_RERENDER_V1: keep streamed DOM/selection/scroll if text is identical */
        try { bubble.classList.remove("streaming"); } catch (eSFB1) {}
        try { var _scur = bubble.querySelector(".streaming-cursor"); if (_scur && _scur.parentNode) _scur.parentNode.removeChild(_scur); } catch (eSFB2) {}
      } else {
        bubble.textContent = "";
        bubble.classList.remove("streaming");
        bubble.classList.add("md");
        bubble.appendChild(renderMarkdown(finalText));
        try { if (!String(bubble.textContent || "").trim()) bubble.textContent = finalText; } catch (eBF0) {}
      }
      try {
        wrap.__finalText = String(finalText || "");
        if (wrap.__diffs && Object.keys(wrap.__diffs).length) _TURN_DIFFS_BY_SID[curSid] = wrap.__diffs;
      } catch (eFTX) {}
      try { wrap.dataset.finalized = "1"; } catch (eFIN0) {}  /* FINAL_DOM_AUTHORITATIVE_V1 */
      try {
        var _jrecs = Array.isArray(j.step_receipts) ? j.step_receipts : [];
        if (_jrecs.length && toolsBox && !wrap.querySelector(".step-receipt")) {
          _jrecs.forEach(function (r) { renderStepReceipt(r, toolsBox); });
          try { refreshStepsSummary(); } catch (eJR0) {}
        }
      } catch (eJR1) {}
      /* OPENCODE_STEPS_V2: after the answer is done, steps collapse to a single summary row
         (unless the user opened/toggled them manually). */
      try {
        if (!_toolsUserToggled) toolsDetails.open = false;
        toolsDetails.hidden = !(toolsBox.children && toolsBox.children.length);
        refreshStepsSummary();
      } catch (eTC2) {}
      renderBotAudio(bubble, finalText);
      renderBotImages(bubble, finalText);
      speakAnswer(finalText);
      if (_swapFade) {
        var _fadeIn = function () {
          try { bubble.style.opacity = "1"; } catch (eFI) {}
          setTimeout(function () {
            try { bubble.style.transition = ""; bubble.style.opacity = ""; } catch (eFI2) {}
          }, 220);
        };
        if (typeof requestAnimationFrame === "function") {
          requestAnimationFrame(function () { requestAnimationFrame(_fadeIn); });
        } else { setTimeout(_fadeIn, 30); }
      }
      if (keepBottom) { var _lb2 = $("log"); if (_lb2) stickJump(_lb2); }
      var _settleBottom = function () { if (!keepBottom || !_stick || _userWant) return; try { var _lbS = $("log"); if (_lbS) stickJump(_lbS); } catch (eSB0) {} };
      setTimeout(_settleBottom, 60); setTimeout(_settleBottom, 220);  /* FINAL_SCROLL_SETTLE_V1 */
      finishTurn(j.ok !== false);   // THINK_GUARD_V1: stanje/indikator/kartice u jednom pozivu
      applyValidatedBadge(bubble, j);
      try { showTakeover(false); } catch (e) {}
      saveLog("bot", finalText);
      try { saveDraft(curSid, ""); } catch (eD2) {}
      updateStatusline(j, wall, payload.model);
      try {
        var _mh = wrap.querySelector ? wrap.querySelector(".msg-head") : null;
        if (_mh && !_mh.querySelector(".model-build")) {
          var _mbl = _shortModelBuild(j.model_served || j.model || payload.model);
          if (_mbl) _mh.appendChild(el("span", "msg-badge model-build", _mbl));
        }
      } catch (eMB1) {}
      showFallbackBanner(wrap, j);
      notifyDone(finalText);
      var traj = j.trajectory || j.tools || null;
      if (Array.isArray(traj) && traj.length && !(toolsBox && toolsBox.children && toolsBox.children.length)) {
        if (!toolsBox) { toolsBox = el("div", "tools"); }
        traj.forEach(function (t) {
          var hd = !!(t && typeof t.diff === "string" && t.diff.length);
          toolsBox.appendChild(hd ? renderDiffCard(t) : renderToolCard(t));
        });
      }
      var meta = [];
      // MODEL_SERVED_V1: show the actual model; if it is a fallback, say so clearly.
      if (j.model_fallback) {  /* META_OPENCODE_MIN_V1: model badge above already shows model; keep only useful info */
        meta.push("fallback model: " + (j.model_served || j.model || "?") + " (requested: " + (j.model_requested || j.model || "?") + ")");
      }
      var dur = usageElapsed(j, wall); if (dur !== null && dur !== undefined && !isNaN(dur)) meta.push("time: " + Number(dur).toFixed(2) + "s");
      if (j.steps !== undefined) meta.push("steps: " + j.steps);
      if (meta.length) {
        var metaEl = el("div", "meta", meta.join(" · "));
        wrap.appendChild(metaEl);
      }
      var bonChip = renderBonChip(j.bon);
      if (bonChip) wrap.appendChild(bonChip);
      renderApproval(j, wrap);
      if (todoFrom(j)) renderTodo(j);
      else if (getSid()) loadTodos();
      else renderTodo(null);
      if (j.plan_id) renderPlanCard(wrap, j.plan_id, j.plan_path);
      try { renderTurnChanges(wrap); } catch (eTCF) {}
      if (keepBottom) { var _lb3 = $("log"); if (_lb3) stickJump(_lb3); }
      setTimeout(_settleBottom, 80); setTimeout(_settleBottom, 300);  /* SCROLL_AFTER_META_V1 */
    }).catch(function (e) {
      if (mySeq !== st.seq || (e && (e.name === "AbortError" || e.code === 20))) return;
      if (getSid() !== curSid) {  /* ERROR_NO_SWALLOW_V1: report background turn errors */
        st.sending = false; st.abort = null; st.dirty = true;
        try { closeStream(curSid); } catch (eBG3) {}
        try { if (typeof showToast === "function") showToast("Turn error (background): " + ((e && e.message) || "error")); } catch (eBG4) {}
        return;
      }
      finishTurn(false);            // THINK_GUARD_V1: the indicator must disappear on error/timeout too
      try { clearStreamingCursors(); } catch (eECls) {}  /* ERROR_REASON_FINISH_V1 */
      try { if (wrap && wrap.__reasonCtl && wrap.__reasonCtl.finish) wrap.__reasonCtl.finish(); } catch (eECr) {}
      try { showTakeover(false); } catch (eTO1) {}
      closeStream(curSid);
      streamEnded = true;
      try { lineStream.finish(); } catch (eLF) {}
      got = lineStream.text();
      /* ERROR_KEEP_TRACE_V1: keep reasoning/tool cards collected before the error */
      if (wrap && document.body.contains(wrap)) {
        var _eb = el("div", "bubble err", "Error: " + ((e && e.message) || "error"));
        wrap.appendChild(_eb);
      } else {
        appendMsg("bot", el("div", "bubble err", "Error: " + ((e && e.message) || "error")));
      }
      try { renderTurnChanges(wrap); } catch (eTCErr) {}
      var lb = $("log");
      if (lb && wasNear && _stick && !_userWant) stickJump(lb);  /* ERROR_NO_YANK_V1 */
    }).then(function () {
      if (mySeq !== st.seq) return;
      st.abort = null;
      if (getSid() === curSid) {
        setSendBusy(false, curSid);
        showStop(false);
        updateEmpty();
        try { refreshResume(); } catch (e) {}
      }
    }).finally(function () {
      var _fresh = (mySeq === st.seq);
      try { if (_activeTurnWrap === wrap) _activeTurnWrap = null; } catch (eAW) {}
      try { if (_LIVE_TURN_WRAPS[curSid] === wrap) delete _LIVE_TURN_WRAPS[curSid]; } catch (eLTF) {}
      if (_fresh) {
        st.sending = false;
        st.abort = null;
        try { if (st._doneGuard) { clearTimeout(st._doneGuard); st._doneGuard = null; } } catch (eDG8) {}
        try {
          if (st._pendingHistoryRefresh) {
            st._pendingHistoryRefresh = false;
            if (getSid() === curSid) setTimeout(function () { try { refreshCurrentSession(true); } catch (ePHR2) {} }, 60);
          }
        } catch (ePHR1) {}
      }
      if (getSid() === curSid) {
        try { if (_activeReason === _myReasonHook) _activeReason = null; } catch (eAR) {}
        try { clearStreamingCursors(); } catch (eCS1) {}
        try { finalizeToolCards(true); } catch (eF2) {}
        try { refreshStepsSummary(); } catch (eRS1) {}
        try { _subWatchStop(curSid); } catch (eSW2) {}
        try {
          var _stF = _sess(curSid);
          var _lbF = $("log");
          var _hasBubble = !!(_lbF && _lbF.querySelector && _lbF.querySelector(".bubble.streaming"));
          if (!_hasBubble) _sessionPollStart(curSid);
        } catch (eSP) {}
        try { flushQueue(curSid); } catch (eFQ) {}
      } else if (_fresh) {
        st.dirty = true;
      }
    });
    return true;
  }

  try {
    var _rc = $("resumeChip");
    if (_rc) {
      _rc.addEventListener("click", sendResume);
      _rc.setAttribute("aria-label", "Resume from saved state");
    }
  } catch (e) {}
  try {
    var _emp = $("empty");
    if (_emp) {
      _emp.addEventListener("click", function (ev) {
        var b = ev && ev.target && ev.target.closest ? ev.target.closest(".empty-chip") : null;
        if (!b) return;
        var pr = String(b.getAttribute("data-prompt") || "");
        var inp = $("input");
        if (!inp || !pr) return;
        inp.value = pr;
        try { inp.focus(); autoGrow(); } catch (eEC0) {}
      });
    }
  } catch (eEC) {}

  /* ---- metrics ---- */
  function flatten(obj, prefix, out) {
    out = out || []; prefix = prefix || "";
    if (obj && typeof obj === "object" && !Array.isArray(obj)) {
      Object.keys(obj).forEach(function (k) { flatten(obj[k], prefix ? prefix + "." + k : k, out); });
    } else if (Array.isArray(obj)) {
      out.push([prefix, "[" + obj.length + " items]"]);
    } else {
      out.push([prefix, String(obj)]);
    }
    return out;
  }
  function kvTable(rows) {
    var t = el("table", "stats");
    var thead = el("thead"), tr = el("tr");
    tr.appendChild(el("th", null, "key"));
    tr.appendChild(el("th", null, "vrijednost"));
    thead.appendChild(tr); t.appendChild(thead);
    var tb = el("tbody");
    rows.forEach(function (r) {
      var row = el("tr");
      row.appendChild(el("td", null, r[0]));
      row.appendChild(el("td", null, r[1]));
      tb.appendChild(row);
    });
    t.appendChild(tb);
    return t;
  }
  function loadStats() {
    var meta = $("statsMeta"), box = $("stats");
    if (!box) return;
    if (meta) meta.textContent = "…";
    fetchJSON("/stats", { timeout: 5000 }).then(function (j) {
      var rows = flatten(j);
      box.textContent = "";
      box.appendChild(kvTable(rows));
      if (meta) meta.textContent = rows.length + " fields";
    }).catch(function (e) {
      if (meta) meta.textContent = e && e.timeout ? "unavailable (timeout)" : "error: " + e.message;
    });
  }

  /* ---- admin ---- */
  function adminTable(title, rows) {
    var box = el("div", "adminBlock");
    box.appendChild(el("h3", null, title));
    box.appendChild(kvTable(rows));
    return box;
  }
  function loadAdmin() {
    var meta = $("adminMeta"), box = $("adminPanel");
    if (!meta || !box) return;
    meta.textContent = "…";
    fetchJSON("/admin/panel").then(function (j) {
      j = j || {};
      box.textContent = "";
      box.appendChild(adminTable("Overview", [
        ["ver", j.ver], ["uptime_s", j.uptime_s], ["sessions", j.sessions],
        ["threads", j.threads], ["providers_dead", j.providers_dead]
      ]));
      box.appendChild(adminTable("Stats", flatten(j.stats || {})));
      var jobs = Array.isArray(j.jobs) ? j.jobs : [];
      box.appendChild(adminTable("Jobs (" + jobs.length + ")", jobs.map(function (x) {
        return [String((x && x.id) || "?"),
                String((x && x.status) || "") + " · " + String((x && x.preview) || "")];
      })));
      var ap = Array.isArray(j.approvals_pending) ? j.approvals_pending : [];
      box.appendChild(adminTable("Approvals (" + ap.length + ")", ap.map(function (x) {
        return [String((x && x.id) || "?"),
                String((x && x.tool) || "") + " · " + String((x && x.expires) || "")];
      })));
      meta.textContent = "ok";
    }).catch(function (e) {
      meta.textContent = "error: " + e.message;
    });
  }

  /* ---- fleet ---- */
  function loadFleet() {
    return;  /* product build: no fleet UI/endpoint */
    var meta = $("fleetMeta"), box = $("fleetGrid");
    if (!meta || !box) return;
    meta.textContent = "…";
    fetchJSON("/fleet/grid", { timeout: 5000 }).then(function (j) {
      j = j || {};
      box.textContent = "";
      var thumbs = Array.isArray(j.thumbs) ? j.thumbs : [];
      if (!thumbs.length) {
        box.appendChild(el("div", "bubble muted",
          "No thumbnails (online " + String(j.online || 0) + "/" + String(j.total || 0) + ")"));
      }
      function _fmtB(n) {
        n = Number(n || 0);
        if (n >= 1048576) return (n / 1048576).toFixed(1) + " MB";
        if (n >= 1024) return (n / 1024).toFixed(1) + " KB";
        return n + " B";
      }
      thumbs.forEach(function (t) {
        var card = el("div", "fleet-card");
        var node = String((t && t.node) || "?");
        var img = el("img");
        img.alt = "";  /* FLEET_THUMB_AUTH_V1: no duplicate alt text; the label is below */
        img.loading = "lazy";
        img.decoding = "async";
        var ph = el("div", "fleet-ph", node.slice(0, 1).toUpperCase());
        card.appendChild(ph);
        /* FLEET_THUMB_AUTH_V1: /fleet/thumb trazi X-Token header (img src ne salje header) */
        fetch("/fleet/thumb/" + encodeURIComponent(node) + "?t=" + Date.now(), { headers: headers({}) })
          .then(function (r) { if (!r.ok) throw new Error("HTTP " + r.status); return r.blob(); })
          .then(function (blob) {
            if (!/^image\//.test(blob.type || "")) throw new Error("not an image");
            try { img.src = URL.createObjectURL(blob); img.onload = function () { try { ph.hidden = true; } catch (e0) {} card.appendChild(img); }; card.insertBefore(img, ph); } catch (e1) {}
          }).catch(function () { /* placeholder inicijal ostaje */ });
        card.appendChild(el("div", "fleet-node", node));
        card.appendChild(el("div", "fleet-bytes", _fmtB(t && t.bytes)));
        box.appendChild(card);
      });
      meta.textContent = String(j.online || 0) + "/" + String(j.total || 0) + " online";
      slSet("slFleet", "fleet: " + String(j.online || 0) + "/" + String(j.total || 0));
    }).catch(function (e) {
      meta.textContent = e && e.timeout ? "Fleet unavailable (timeout)" : "error: " + e.message;
      slSet("slFleet", "fleet: " + (e && e.timeout ? "timeout" : "offline"));
    });
  }

  /* ---- health ---- */
  var _healthInfo = { ver: "", build: "", model: "" };
  function _shortModelBuild(model) {
    try {
      var _mv = modelValue();
      var m = String(model || _healthInfo.model || (_mv && _mv !== "auto" ? _mv : "") || "auto");
      if (m.indexOf("/") >= 0) m = m.split("/").pop();
      m = m.replace(/^\s+|\s+$/g, "");
      if (m.length > 22) m = m.slice(0, 22);
      var b = String(_healthInfo.build || "").slice(0, 8);
      return m + (b ? " · " + b : "");
    } catch (e) { return ""; }
  }
  function setHealth(up, info) {
    var dot = $("dot"), txt = $("statusText");
    if (dot) dot.className = "dot " + (up ? "on" : "off");
    if (txt) txt.textContent = up ? (info || "online") : "offline";
    var hd = $("healthDot"); if (hd) hd.className = "dot " + (up ? "on" : "off");
    var hs = $("slHealthDot"); if (hs) hs.className = "dot " + (up ? "on" : "off");
    var ht = $("healthText"); if (ht) ht.textContent = up ? "online" : "offline";
    var sh = $("slHealthText"); if (sh) sh.textContent = up ? "online" : "offline";
  }
  function _mergeHealthInfo(j, v) {
    try {
      if (j && (j.build || j.version || j.ver || j.model)) {
        _healthInfo = {
          ver: String((j && (j.version || j.ver)) || _healthInfo.ver || v || ""),
          build: String((j && j.build) || _healthInfo.build || ""),
          model: String((j && j.model) || _healthInfo.model || "")
        };
      }
    } catch (eMHI) {}
  }
  function ping() {
    fetchJSON("/health", { timeout: 5000 }).then(function (j) {
      var v = (j && (j.version || j.ver || j.ok)) ? String(j.version || j.ver || "ok") : "ok";
      _mergeHealthInfo(j, v);
      if (!_healthInfo.build) {
        /* gateway :8443 maps /health to another service; /harness/health returns the harness build */
        fetchJSON("/harness/health", { timeout: 4000 }).then(function (jh) {
          _mergeHealthInfo(jh, v);
        }).catch(function () {});
      }
      setHealth(true, v);
      showOnboard("");
      if (token()) hideAuthBanner();
    }).catch(function (e) {
      setHealth(false, e.status ? "HTTP " + e.status : "offline");
      if (e && e.status === 401) {
        showAuthBanner("Token invalid or missing — enter token (X-Token).");
      } else if (!token()) {
        showOnboard("Server unavailable. Set token at top right or check that the harness is running.");
      } else {
        showOnboard("Server unavailable — check connection to the harness.");
      }
    });
  }

  /* ---- notifications ---- */
  function notifyEnabled() {
    try { return localStorage.getItem(NOTIFY_KEY) !== "off"; } catch (e) { return true; }
  }
  function setNotify(on) {
    try { localStorage.setItem(NOTIFY_KEY, on ? "on" : "off"); } catch (e) {}
    if (on) requestNotifyPermission();
  }
  function requestNotifyPermission() {
    try {
      if (typeof Notification === "undefined") return;
      if (Notification.permission === "default") Notification.requestPermission();
    } catch (e) {}
  }
  function playBeep() {
    try {
      var AC = window.AudioContext || window.webkitAudioContext;
      if (!AC) return;
      var ctx = new AC();
      var osc = ctx.createOscillator(), gain = ctx.createGain();
      osc.type = "sine";
      osc.frequency.value = 880;
      gain.gain.value = 0.05;
      osc.connect(gain); gain.connect(ctx.destination);
      osc.start();
      osc.stop(ctx.currentTime + 0.16);
      setTimeout(function () { try { ctx.close(); } catch (eC) {} }, 400);  /* BEEP_CTX_CLOSE_V1 */
    } catch (e) {}
  }
  function notifyDone(text) {
    if (!notifyEnabled()) return;
    var focused = true;
    try { focused = !document.hidden && document.hasFocus(); } catch (e) { focused = false; }
    if (focused) return;
    playBeep();
    try {
      if (typeof Notification !== "undefined" && Notification.permission === "granted") {
        var body = String(text || "Answer is ready").replace(/\s+/g, " ").slice(0, 140);
        var _no = { body: body, tag: "gamacode-done" };
        if (navigator.serviceWorker && navigator.serviceWorker.ready) {
          navigator.serviceWorker.ready.then(function (reg) {
            try { reg.showNotification("GAMACODE", _no); } catch (eSN) { try { new Notification("GAMACODE", _no); } catch (eSN2) {} }
          }).catch(function () { try { new Notification("GAMACODE", _no); } catch (eSN3) {} });
        } else new Notification("GAMACODE", _no);
      }
    } catch (e) {}
  }

  /* ---- themes ---- */
  var MODE_KEY = "gama.mode";
  function loadMode() {
    try { return localStorage.getItem(MODE_KEY) === "plan" ? "plan" : "build"; } catch (e) { return "build"; }
  }
  function setMode(m) {
    var v = (m === "plan") ? "plan" : "build";
    try { localStorage.setItem(MODE_KEY, v); } catch (e) {}
    var b = $("modePill");
    if (b) {
      b.textContent = v;
      b.classList.toggle("mode-plan", v === "plan");
      b.setAttribute("title", v === "plan" ? "Plan mode: plan only, no execution (click: build)"
                                            : "Build mode: executes (click: plan)");
    }
  }
  function toggleMode() { setMode(loadMode() === "plan" ? "build" : "plan"); }
  function applyTheme(t) {
    t = String(t || "").toLowerCase();
    if (t !== "dark") t = "light";   /* legacy names/auto -> clean light */
    try { document.documentElement.setAttribute("data-theme", t); } catch (e) {}
    try { localStorage.setItem(THEME_KEY, t); } catch (e2) {}
    try { Array.prototype.forEach.call(document.querySelectorAll('meta[name="theme-color"]'), function (_mt) { _mt.setAttribute("content", t === "dark" ? "#0e1014" : "#ffffff"); }); } catch (e2b) {}
    var b = $("themeBtn");
    if (b) {
      var _i = function (k, d) { try { return (window.GamaI18n && window.GamaI18n.t && window.GamaI18n.t(k)) || d; } catch (e) { return d; } };
      var lbl = _i(t === "dark" ? "themeDark" : "themeLight", THEME_LABELS[t] || t);
      b.textContent = "◐ " + lbl;  /* THEME_COMPACT_LABEL_V1 */
      b.setAttribute("title", _i("themeTitle", "Theme: %s (click to toggle, T)").replace("%s", lbl));
      b.setAttribute("aria-label", _i("themeAria", "Theme: %s").replace("%s", lbl));
    }
  }
  try {
    document.addEventListener("gama:lang", function () {
      try { applyTheme(localStorage.getItem(THEME_KEY) || "light"); } catch (e0) {}
    });
  } catch (e1) {}
  function srModeOn() {
    try { return localStorage.getItem("gama_sr_mode") === "1"; } catch (e) { return false; }
  }
  function srAnnounce(t) {
    try {
      if (!srModeOn()) return;
      var n = $("srAnnounce");
      if (!n) { n = el("div", "sr-only"); n.id = "srAnnounce"; n.setAttribute("role", "status"); n.setAttribute("aria-live", "polite"); document.body.appendChild(n); }
      n.textContent = "";
      setTimeout(function () { try { n.textContent = String(t || ""); } catch (e0) {} }, 30);
    } catch (e) {}
  }
  function applySrMode() {
    try {
      var on = srModeOn();
      document.body.classList.toggle("sr-mode", on);
      var b = document.querySelector('[data-more="sr"]');
      if (b) { b.textContent = (on ? "◉ Screen reader mode: ON" : "○ Screen reader mode"); b.setAttribute("aria-pressed", on ? "true" : "false"); }
      if (on) srAnnounce("Screen reader mode on");
    } catch (e) {}
  }
  function toggleSrMode() {
    try { localStorage.setItem("gama_sr_mode", srModeOn() ? "0" : "1"); } catch (e0) {}
    applySrMode();
    try { if (typeof showToast === "function") showToast(srModeOn() ? "Screen reader mode ON" : "Screen reader mode OFF"); } catch (e1) {}
  }
  function loadTheme() {
    var t = THEME_DEFAULT;
    try { t = localStorage.getItem(THEME_KEY) || THEME_DEFAULT; } catch (e) {}
    applyTheme(t);
  }
  function openThemeGrid() {
    var m = $("themeModal"), g = $("themeGrid");
    if (!m || !g) return;
    m.hidden = false;
        try { trapTab($("themeModal")); } catch (eTTm) {}
    g.textContent = "";
    var cur = THEME_DEFAULT;
    try { cur = localStorage.getItem(THEME_KEY) || THEME_DEFAULT; } catch (e) {}
    if (cur !== "dark") cur = "light";
    THEMES.forEach(function (t) {
      var lbl = THEME_LABELS[t] || t;
      var b = el("button", "theme-swatch" + (t === cur ? " active" : ""), lbl);
      b.type = "button";
      b.setAttribute("aria-label", "Set theme " + lbl);
      b.setAttribute("data-theme-sample", t);
      b.onclick = function () {
        applyTheme(t);
        var all = g.querySelectorAll(".theme-swatch");
        for (var i = 0; i < all.length; i++) all[i].classList.remove("active");
        b.classList.add("active");
      };
      g.appendChild(b);
    });
  }
  function closeThemeGrid() { var m = $("themeModal"); if (m) m.hidden = true; }
  function cycleTheme() {
    var cur = THEME_DEFAULT;
    try { cur = localStorage.getItem(THEME_KEY) || THEME_DEFAULT; } catch (e) {}
    var i = THEMES.indexOf(cur);
    applyTheme(THEMES[(i + 1) % THEMES.length]);
  }

  /* ---- undo/redo inputa ---- */
  var _undoStack = [], _redoStack = [], _lastInput = "";
  function updateUndoBtns() {
    var u = $("undoBtn"), r = $("redoBtn");
    if (u) u.disabled = !_undoStack.length;
    if (r) r.disabled = !_redoStack.length;
  }
  function snapshotInput() {
    var inp = $("input");
    if (!inp) return;
    var v = inp.value;
    if (v === _lastInput) return;
    _undoStack.push(_lastInput);
    if (_undoStack.length > 200) _undoStack.shift();
    _lastInput = v;
    _redoStack = [];
    updateUndoBtns();
  }
  function setInputVal(v) {
    var inp = $("input");
    if (!inp) return;
    inp.value = v;
    _lastInput = v;
    autoGrow();
    try { inp.focus(); } catch (e) {}
  }
  function undoInput() {
    if (!_undoStack.length) return;
    _redoStack.push(_lastInput);
    setInputVal(_undoStack.pop());
    updateUndoBtns();
  }
  function redoInput() {
    if (!_redoStack.length) return;
    _undoStack.push(_lastInput);
    setInputVal(_redoStack.pop());
    updateUndoBtns();
  }
  function initUndo() {
    var inp = $("input");
    if (!inp) return;
    _lastInput = inp.value;
    inp.addEventListener("input", snapshotInput);
    inp.addEventListener("keydown", function (ev) {
      var mod = ev.ctrlKey || ev.metaKey;
      if (mod && !ev.altKey && (ev.key === "z" || ev.key === "Z")) {
        ev.preventDefault();
        if (ev.shiftKey) redoInput(); else undoInput();
      } else if (mod && !ev.altKey && (ev.key === "y" || ev.key === "Y")) {
        ev.preventDefault(); redoInput();
      }
    });
    var u = $("undoBtn"), r = $("redoBtn");
    if (u) u.addEventListener("click", undoInput);
    if (r) r.addEventListener("click", redoInput);
    updateUndoBtns();
  }

  /* ---- help / keybindings ---- */
  var _helpFocus = null;
  function openHelp() {
    var m = $("helpModal");
    if (!m) return;
    _helpFocus = document.activeElement;
    m.hidden = false;
    renderKeybindTable();
    var box = m.querySelector(".modal-box");
    if (box) { box.tabIndex = -1; try { box.focus(); } catch (e) {} }
  }
  function closeHelp() {
    var m = $("helpModal");
    if (m) m.hidden = true;
    _recKeyAction = null;  /* HELP_REC_CANCEL_V1: never leave key capture armed */
    if (_helpFocus && _helpFocus.focus) { try { _helpFocus.focus(); } catch (e) {} }
    _helpFocus = null;
  }
  function expandAllSteps() {
    var ds = document.querySelectorAll("#log details.turn-steps, #log details.reasoning-block");
    var anyClosed = false;
    for (var i = 0; i < ds.length; i++) if (!ds[i].open) anyClosed = true;
    for (var j = 0; j < ds.length; j++) ds[j].open = anyClosed;
    try { if (typeof showToast === "function") showToast(anyClosed ? "Expanded all steps" : "Collapsed all steps"); } catch (eEAS) {}
  }
  var _trSeq = 0;
  function openTranscript() {
    try {
      var m0 = $("transcriptModal");
      if (m0 && !m0.hidden) { m0.hidden = true; return; }  /* CTRL_O_TOGGLE_V1 */
      var m = m0;
      var pfx = ""; try { pfx = String(location.pathname || "").replace(/\/ui.*$/, ""); } catch (e0) {}
      if (!m) {
        m = el("div", "modal"); m.id = "transcriptModal"; m.hidden = false;
        m.setAttribute("role", "dialog"); m.setAttribute("aria-modal", "true");
        var box = el("div", "modal-box diff-modal-box"); box.tabIndex = -1;
        var head = el("div", "diff-modal-head");
        var h2 = el("h2", "", "Transcript · " + (_uiLang() === "en" ? "current session" : "trenutna sesija"));
        var cp = el("button", "btn", "Copy all"); cp.type = "button";
        var xb = el("button", "icon-btn", "×"); xb.type = "button"; xb.title = "Close (Esc)";
        xb.onclick = function () { m.hidden = true; };
        head.appendChild(h2); head.appendChild(cp); head.appendChild(xb);
        var body = el("div", "diff-modal-body transcript-body"); body.id = "transcriptBody";
        box.appendChild(head); box.appendChild(body); m.appendChild(box);
        document.body.appendChild(m);
        cp.onclick = function () { try { copyText(body.innerText || ""); showToast("Transcript copied"); } catch (e) {} };
        m.addEventListener("click", function (ev) { if (ev.target === m) m.hidden = true; });
        try { trapTab(m); } catch (eTT0) {}
      }
      var tb = $("transcriptBody"); tb.textContent = "";
      var sid = getSid(), _myTr = ++_trSeq;
      fetchJSON("/session?sid=" + encodeURIComponent(sid), { timeout: 8000 }).then(function (j) {
        if (_myTr !== _trSeq || getSid() !== sid) return;  /* TRANSCRIPT_RACE_V1 */
        tb.textContent = "";
        var ms = (j && j.msgs) || [];
        if (!ms.length) { tb.appendChild(el("div", "muted", "No messages yet.")); return; }
        ms.forEach(function (msg, idx) {
          var row = el("div", "tr-row tr-" + (msg.role || "user"));
          var rh = el("div", "tr-head", "#" + (idx + 1) + " · " + String(msg.role || "") +
            (msg.model ? " · " + _shortModelName(msg.model) : "") +
            (msg.steer ? " · steer" : ""));
          var rb = el("div", "tr-body");
          rb.textContent = String(msg.content || "");
          row.appendChild(rh); row.appendChild(rb);
          var steps = msg.steps || [];
          if (steps.length) {
            var sd = el("details", "tr-steps");
            sd.appendChild(el("summary", "", "Steps (" + steps.length + ")"));
            steps.forEach(function (st) {
              sd.appendChild(el("div", "tr-step", "• " + String((st && (st.tool || st.name)) || "tool") + " " + String((st && (st.err || (st.ok === false ? "failed" : ""))) || "")));
            });
            row.appendChild(sd);
          }
          tb.appendChild(row);
        });
      }).catch(function (e) { if (_myTr === _trSeq) tb.appendChild(el("div", "muted", "Failed to load transcript: " + ((e && e.message) || "error"))); });
      m.hidden = false;
    } catch (eOT) {}
  }
  /* SESSION_IMPORT_UI_V1: import Claude/Codex/GAMA transcript into a session. */
  var _importLastFile = "";
  var _importFocus = null;
  var _importSeq = 0;
  var _importFileSeq = 0;
  function _importResetFields() {
    _importLastFile = "";
    var ta = $("importText"); if (ta) ta.value = "";
    var fn = $("importFilename"); if (fn) fn.textContent = "";
    var fi = $("importFile"); if (fi) { try { fi.value = ""; } catch (eIR0) {} }
    var st = $("importStatus"); if (st) { st.textContent = ""; st.className = "import-status"; }
    var sb = $("importSubmit"); if (sb) { sb.disabled = false; sb.removeAttribute("aria-busy"); }
    var ap = $("importAppend"); if (ap) ap.checked = false;
    var si = $("importSid"); if (si) si.value = "";
    var fe = $("importFormat"); if (fe) fe.value = "auto";
  }
  function closeImportModal() {
    _importSeq++;
    var m = $("importModal");
    if (m) m.hidden = true;
    var sb = $("importSubmit");
    if (sb) { sb.disabled = false; sb.removeAttribute("aria-busy"); }
    var f = _importFocus; _importFocus = null;
    if (f && f.focus && document.documentElement.contains(f)) { try { f.focus(); } catch (eIF0) {} }
  }
  function openImportModal() {
    try {
      var m = $("importModal");
      if (!m || m.hidden) { try { _importFocus = document.activeElement || null; } catch (eIF1) { _importFocus = null; } }
      _importSeq++;
      if (!m) {
        m = el("div", "modal import-modal");
        m.id = "importModal";
        m.hidden = true;
        m.setAttribute("role", "dialog");
        m.setAttribute("aria-modal", "true");
        m.setAttribute("aria-labelledby", "importModalTitle");
        var box = el("div", "modal-box diff-modal-box import-box");
        box.tabIndex = -1;
        var head = el("div", "diff-modal-head");
        var h2 = el("h2", "", "Import session");
        h2.id = "importModalTitle";
        var xb = el("button", "icon-btn", "×");
        xb.type = "button";
        xb.id = "importClose";
        xb.title = "Close (Esc)";
        xb.setAttribute("aria-label", "Close import dialog");
        head.appendChild(h2);
        head.appendChild(xb);

        var body = el("div", "diff-modal-body import-body");

        var fileRow = el("div", "import-file-row");
        var fileLbl = el("label", "import-file-label");
        fileLbl.appendChild(el("span", "import-label", "Choose transcript file (.json, .jsonl, .md, .txt)"));
        var fileInp = el("input");
        fileInp.type = "file";
        fileInp.id = "importFile";
        fileInp.accept = ".json,.jsonl,.md,.txt";
        fileLbl.appendChild(fileInp);
        fileRow.appendChild(fileLbl);
        var fname = el("span", "import-filename muted", "");
        fname.id = "importFilename";
        fileRow.appendChild(fname);
        body.appendChild(fileRow);

        var ta = el("textarea", "import-text");
        ta.id = "importText";
        ta.rows = 12;
        ta.placeholder = "Paste Claude/Codex/GAMA JSON/JSONL transcript…";
        ta.setAttribute("aria-label", "Transcript text");
        body.appendChild(ta);

        var optsRow = el("div", "import-row");
        var fmtWrap = el("label", "import-field");
        fmtWrap.appendChild(el("span", "import-label", "Format"));
        var fmtSel = el("select");
        fmtSel.id = "importFormat";
        ["auto", "codex", "claude", "generic"].forEach(function (v) {
          var o = el("option", "", v);
          o.value = v;
          fmtSel.appendChild(o);
        });
        fmtWrap.appendChild(fmtSel);
        optsRow.appendChild(fmtWrap);

        var sidWrap = el("label", "import-field");
        sidWrap.appendChild(el("span", "import-label", "Session id (optional)"));
        var sidInp = el("input");
        sidInp.type = "text";
        sidInp.id = "importSid";
        sidInp.placeholder = "auto (import-xxxx)";
        sidInp.autocomplete = "off";
        sidWrap.appendChild(sidInp);
        optsRow.appendChild(sidWrap);
        body.appendChild(optsRow);

        var chkWrap = el("label", "import-check");
        var chk = el("input");
        chk.type = "checkbox";
        chk.id = "importAppend";
        chkWrap.appendChild(chk);
        chkWrap.appendChild(el("span", "", "Append to existing session"));
        body.appendChild(chkWrap);

        body.appendChild(el("small", "import-hint muted",
          "Paste a JSON/JSONL transcript, or choose a file. Leave session id blank to create a new import-xxxx session; check Append to add messages to the current session."));

        var foot = el("div", "import-foot");
        var submit = el("button", "import-submit", "Import");
        submit.type = "button";
        submit.id = "importSubmit";
        var status = el("span", "import-status", "");
        status.id = "importStatus";
        status.setAttribute("role", "status");
        status.setAttribute("aria-live", "polite");
        foot.appendChild(submit);
        foot.appendChild(status);
        body.appendChild(foot);

        box.appendChild(head);
        box.appendChild(body);
        m.appendChild(box);
        document.body.appendChild(m);
        xb.onclick = function () { closeImportModal(); };
        m.addEventListener("click", function (ev) { if (ev.target === m) closeImportModal(); });
        m.addEventListener("keydown", function (ev) {
          if (ev.key === "Escape" && m && !m.hidden) {
            ev.preventDefault();
            ev.stopPropagation();
            closeImportModal();
          }
        });
        try { trapTab(m); } catch (eIT0) {}

        ta.addEventListener("input", function () {
          _importLastFile = "";
          var fnEl0 = $("importFilename");
          if (fnEl0) fnEl0.textContent = "";
        });
        fileInp.addEventListener("change", function () {
          var f = fileInp.files && fileInp.files[0];
          var st = $("importStatus");
          if (!f) return;
          var myRead = ++_importFileSeq;
          _importLastFile = String(f.name || "");
          var fnEl = $("importFilename");
          if (fnEl) fnEl.textContent = _importLastFile;
          try { fileInp.value = ""; } catch (eIFR) {}
          function applyImportText(txt) {
            if (myRead !== _importFileSeq) return;
            txt = String(txt || "").replace(/^\uFEFF/, "");
            if (txt.length > 1500000) {
              if (st) {
                st.textContent = "File too large (" + txt.length + " chars; max 1,500,000).";
                st.className = "import-status err";
              }
              return;
            }
            var taEl = $("importText");
            if (taEl) taEl.value = txt;
            if (st) {
              st.textContent = "Loaded " + _importLastFile + " (" + txt.length + " chars)";
              st.className = "import-status";
            }
          }
          if (typeof f.text === "function") {
            f.text().then(applyImportText).catch(function (e) {
              if (myRead !== _importFileSeq) return;
              if (st) {
                st.textContent = "Read failed: " + ((e && e.message) || "error");
                st.className = "import-status err";
              }
            });
          } else if (typeof FileReader !== "undefined") {
            try {
              var fr = new FileReader();
              fr.onload = function () { applyImportText(fr.result); };
              fr.onerror = function () {
                if (myRead !== _importFileSeq) return;
                if (st) { st.textContent = "Read failed"; st.className = "import-status err"; }
              };
              fr.readAsText(f);
            } catch (eFR) {
              if (st) {
                st.textContent = "Read failed: " + ((eFR && eFR.message) || "error");
                st.className = "import-status err";
              }
            }
          } else if (st) {
            st.textContent = "File reading not supported in this browser.";
            st.className = "import-status err";
          }
        });

        submit.addEventListener("click", function () {
          var st = $("importStatus");
          function _impStatus(msg, isErr) {
            if (!st) return;
            st.textContent = String(msg || "");
            st.className = "import-status" + (isErr ? " err" : "");
          }
          var textEl = $("importText");
          var text = String((textEl && textEl.value) || "").replace(/^\uFEFF/, "").trim();
          if (!text) { _impStatus("Paste or choose a transcript first.", true); return; }
          if (text.length > 1500000) {
            _impStatus("Transcript too large (" + text.length + " chars; max 1,500,000).", true);
            return;
          }
          var fmtEl = $("importFormat");
          var fmt = String((fmtEl && fmtEl.value) || "auto");
          var sidEl = $("importSid");
          var sid = String((sidEl && sidEl.value) || "").trim();
          var appendEl = $("importAppend");
          var append = !!(appendEl && appendEl.checked);
          if (append && !sid) {
            try { sid = String(getSid() || ""); } catch (eIGS) { sid = ""; }
            if (!sid) { _impStatus("sid required for append", true); return; }
          }
          var payload = { transcript: text, format: fmt, filename: String(_importLastFile || "") };
          if (sid) payload.sid = sid;
          payload.append = append;
          var curSid = "";
          try { curSid = String(getSid() || ""); } catch (eIGS2) {}
          var myReq = ++_importSeq;
          submit.disabled = true;
          _impStatus("Importing…", false);
          fetchJSON("/session/import", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload),
            timeout: 30000
          }).then(function (j) {
            if (myReq !== _importSeq) return;
            if (!j || j.ok === false) {
              var ej = new Error((j && j.err) || "import failed");
              ej.body = j || {};
              throw ej;
            }
            closeImportModal();
            _importResetFields();
            if (j.sid) {
              var _target = String(j.sid);
              try { openSession(_target); } catch (eIOS) {}
              if (append && _target === curSid) { try { openSession(_target); } catch (eIOS2) {} }
            }
            try { showToast("Imported " + (j.count || j.messages || 0) + " messages"); } catch (eIToast) {}
          }).catch(function (e) {
            if (myReq !== _importSeq) return;
            var bd = (e && e.body) || null;
            var msg = (bd && bd.err) || (e && e.message) || "import failed";
            var ws = bd && bd.transcript && bd.transcript.warnings;
            if (Array.isArray(ws) && ws.length) msg += " — warnings: " + ws.slice(0, 8).join("; ");
            var te = bd && bd.transcript && bd.transcript.error;
            if (te) msg += " — " + String(te).slice(0, 200);
            _impStatus(msg, true);
            var sbEl = $("importSubmit");
            if (sbEl) sbEl.disabled = false;
          });
        });
      }
      _importResetFields();
      m.hidden = false;
      try { trapTab(m); } catch (eIT1) {}
      var first = $("importText");
      if (first && first.focus) { try { first.focus(); } catch (eIT2) {} }
    } catch (eOTI) {}
  }
  function toggleHelp() {
    var m = $("helpModal");
    if (!m) return;
    if (m.hidden) openHelp(); else closeHelp();
  }
  function loadKeybinds() {
    var map = {};
    Object.keys(KEYBIND_DEFAULTS).forEach(function (k) { map[k] = KEYBIND_DEFAULTS[k]; });
    try {
      var raw = JSON.parse(localStorage.getItem(KEYBINDS_KEY) || "{}") || {};
      Object.keys(map).forEach(function (k) {
        if (raw[k] && typeof raw[k] === "string") map[k] = raw[k];
      });
    } catch (e) {}
    return map;
  }
  function saveKeybinds(map) {
    var out = {};
    Object.keys(KEYBIND_DEFAULTS).forEach(function (k) {
      out[k] = (map && typeof map[k] === "string" && map[k]) ? map[k] : KEYBIND_DEFAULTS[k];
    });
    try { localStorage.setItem(KEYBINDS_KEY, JSON.stringify(out)); } catch (e) {}
    return out;
  }
  function fmtKey(spec) {
    if (!spec) return "";
    return String(spec).split("+").map(function (p) {
      p = p.trim();
      if (!p) return "";
      if (p.toLowerCase() === "ctrl") return "Ctrl";
      if (p.toLowerCase() === "meta") return "Meta";
      if (p.toLowerCase() === "alt") return "Alt";
      if (p.toLowerCase() === "shift") return "Shift";
      if (p.toLowerCase() === "escape" || p.toLowerCase() === "esc") return "Esc";
      if (p.toLowerCase() === "space") return "Space";
      return p.length === 1 ? p.toUpperCase() : p.charAt(0).toUpperCase() + p.slice(1);
    }).filter(Boolean).join("+");
  }
  function matchKey(ev, spec) {
    if (!spec) return false;
    var parts = String(spec).toLowerCase().split("+").filter(Boolean);
    if (!parts.length) return false;
    var key = parts.pop();
    if (key === "esc") key = "escape";
    var ctrl = parts.indexOf("ctrl") >= 0 || parts.indexOf("cmd") >= 0 || parts.indexOf("meta") >= 0;
    var alt = parts.indexOf("alt") >= 0;
    var shift = parts.indexOf("shift") >= 0;
    var ek = String(ev.key || "").toLowerCase();
    if (ek === "esc") ek = "escape";
    if (ek === " ") ek = "space";
    if (ek !== key) return false;
    if (ctrl !== !!(ev.ctrlKey || ev.metaKey)) return false;
    if (alt !== !!ev.altKey) return false;
    if (shift !== !!ev.shiftKey) return false;
    return true;
  }
  function keybindRows() {
    var kb = loadKeybinds();
    return [
      ["palette", "Command palette", kb.palette],
      ["new", "New session", kb["new"]],
      ["model", "Next model", kb.model],
      ["stop", "Stop work", kb.stop],
      ["help", "Help", kb.help]
    ];
  }
  var _recKeyAction = null;
  function _keySpecFromEvent(ev) {
    var spec = [];
    if (ev.ctrlKey || ev.metaKey) spec.push("ctrl");
    if (ev.altKey) spec.push("alt");
    if (ev.shiftKey) spec.push("shift");
    var k = String(ev.key || "").toLowerCase();
    if (k === " ") k = "space";
    if (["control", "alt", "shift", "meta"].indexOf(k) >= 0) return "";
    spec.push(k);
    if (spec.length < 2) return "";  /* the button alone is not enough */
    return spec.join("+");
  }
  function recordKeybind(action) {
    _recKeyAction = action;
    renderKeybindTable();
  }
  function renderKeybindTable() {
    var tbody = document.querySelector("#keybindings tbody");
    if (!tbody) return;
    tbody.textContent = "";
    keybindRows().forEach(function (r) {
      var tr = el("tr");
      tr.appendChild(el("td", null, _recKeyAction === r[0] ? "… press a shortcut (Esc to cancel)" : (fmtKey(r[2]) || "—")));
      tr.appendChild(el("td", null, r[1]));
      var act = el("td", "kb-actions");
      var b = el("button", "kb-remap", "Change");
      b.type = "button";
      b.setAttribute("aria-label", "Change key for " + r[1]);
      b.onclick = function () { recordKeybind(r[0]); };
      var d = el("button", "kb-reset", "Default");
      d.type = "button";
      d.setAttribute("aria-label", "Restore default for " + r[1]);
      d.onclick = function () {
        var map = loadKeybinds(); map[r[0]] = KEYBIND_DEFAULTS[r[0]]; saveKeybinds(map); renderKeybindTable();
      };
      act.appendChild(b); act.appendChild(d);
      tr.appendChild(act);
      tbody.appendChild(tr);
    });
    [
      ["Ctrl+Z / Ctrl+Y", "Undo / redo input"],
      ["Enter", "Send message"], ["Ctrl+Enter", "Send message"],
      ["Shift+Enter", "New line"], ["?", "This help"], ["T", "Next theme"],
      ["/theme <ime>", "Set theme (24 themes)"], ["/notify on|off", "Notifications + sound"],
      ["/rewind", "Rewind session to turn"],
      ["Esc Esc", "Rewind session menu"],
      ["Shift+Tab", "Cycle permission mode"],
      ["Ctrl+R", "Refresh session"],
      ["Alt+P", "Toggle plan/build mode"]
    ].forEach(function (r) {
      var tr = el("tr");
      tr.appendChild(el("td", null, r[0]));
      tr.appendChild(el("td", null, r[1]));
      tr.appendChild(el("td", "kb-actions", ""));
      tbody.appendChild(tr);
    });
  }
  document.addEventListener("keydown", function (ev) {
    var _hmNow = $("helpModal");
    if (!_recKeyAction || !_hmNow || _hmNow.hidden) { _recKeyAction = null; return; }  /* HELP_REC_VISIBLE_V1 */
    ev.preventDefault(); ev.stopPropagation();
    if (String(ev.key || "") === "Escape") { _recKeyAction = null; renderKeybindTable(); return; }
    var spec = _keySpecFromEvent(ev);
    if (!spec) return;
    var map = loadKeybinds();
    /* KEYBIND_CONFLICT_V1: ista kombinacija ne smije dvije akcije */
    var conflict = null;
    Object.keys(map).forEach(function (k) {
      if (k !== _recKeyAction && String(map[k]).toLowerCase() === spec) conflict = k;
    });
    if (conflict) {
      try { alert("That shortcut is already assigned: " + conflict); } catch (e) {}
      return;
    }
    map[_recKeyAction] = spec;
    saveKeybinds(map);
    _recKeyAction = null;
    renderKeybindTable();
  }, true);
  function showKeybinds() {
    var lines = ["Current keys (localStorage " + KEYBINDS_KEY + "):"];
    keybindRows().forEach(function (r) { lines.push(fmtKey(r[2]) + " — " + r[1]); });
    appendMsg("bot", el("div", "bubble muted", lines.join("\n")));
  }
  function toggleNotify() {
    setNotify(!notifyEnabled());
    appendMsg("bot", el("div", "bubble muted", "Notifications: " + (notifyEnabled() ? "on" : "off")));
  }

  /* ---- sidebar / context panel ---- */
  function openSidebar() {
    try { document.body.classList.add("nav-open"); } catch (e) {}
    var b = $("sidebarBackdrop"); if (b) b.hidden = false;
  }
  function closeSidebar() {
    try { document.body.classList.remove("nav-open"); } catch (e) {}
    var b = $("sidebarBackdrop"); if (b) b.hidden = true;
  }
  /* DRAWER_RESIZE_FIX: phone rotation / wider window -> the drawer must close,
     otherwise the left "nav-open" blocks content on tablets. */
  var _lastMobile = null;
  function _drawerAutoClose() {
    try {
      var wide = window.innerWidth > 760;
      if (wide && document.body.classList.contains("nav-open")) { closeSidebar(); }
      _lastMobile = !wide;
    } catch (e) {}
  }
  try { window.addEventListener("resize", _drawerAutoClose, { passive: true }); } catch (e) {}
  var _ctxOpen = false;  /* CTX_CLOSED_DEFAULT_V1: cleaner chat, open via context button */
  function isMobileCtx() {
    try { return window.matchMedia && window.matchMedia("(max-width:980px)").matches; } catch (e) { return false; }
  }
  function applyCtx() {
    try {
      var _ct = $("contextToggle");
      if (_ct) { _ct.setAttribute("aria-expanded", _ctxOpen ? "true" : "false"); _ct.title = _ctxOpen ? "Close context panel" : "Open context panel"; }
      if (isMobileCtx()) {
        document.body.classList.remove("ctx-closed");
        document.body.classList.toggle("ctx-open", !!_ctxOpen);
      } else {
        document.body.classList.remove("ctx-open");
        document.body.classList.toggle("ctx-closed", !_ctxOpen);
      }
    } catch (e) {}
  }
  function toggleCtx() {
    _ctxOpen = !_ctxOpen;
    applyCtx();
  }

  /* ---- command palette ---- */
  var PALETTE_COMMANDS = [
    { id: "new-session", label: "New session", key: "Ctrl+N", run: function () { var b = $("newSession"); if (b) b.click(); } },
    { id: "stop", label: "Stop — stop work", key: "Esc", run: stopRun },
    { id: "undo", label: "Undo input", key: "Ctrl+Z", run: undoInput },
    { id: "redo", label: "Redo input", key: "Ctrl+Y", run: redoInput },
    { id: "model-next", label: "Model — next in list", key: "Ctrl+M", run: function () { nextModel(); } },
    { id: "metrics", label: "Show Metrics", key: "", run: function () { switchTab("metrics"); } },
    { id: "admin", label: "Show Admin", key: "", run: function () { switchTab("admin"); } },
    { id: "approve", label: "Approve request (approve)", key: "", run: function () { paletteApprove("approve"); } },
    { id: "deny", label: "Deny request (deny)", key: "", run: function () { paletteApprove("deny"); } },
    { id: "rename", label: "Rename session", key: "", run: function () { renameSession(getSid()); } },
    { id: "fork", label: "Fork session", key: "", run: function () { forkSession(getSid()); } },
    { id: "share", label: "Share session", key: "", run: function () { shareSession(getSid()); } },
    { id: "export", label: "Export session (JSON)", key: "", run: function () { exportSession(getSid()); } },
    { id: "export_md", label: "Export session (Markdown)", key: "", run: function () { exportSession(getSid(), "md"); } },
    { id: "export_html", label: "Export session (HTML)", key: "", run: function () { exportSession(getSid(), "html"); } },
    { id: "import_session", label: "Import session…", key: "", run: openImportModal },
    /* PALETTE_PARITY_UI_V1: reach new parity features from the command palette */
    { id: "usage", label: "Usage details (cost & tokens)", key: "", run: function () { openUsageModal(); } },
    { id: "agents-view", label: "Agents view (sessions & subagents)", key: "", run: function () { openAgentsModal(); } },
    { id: "settings-providers", label: "Settings — AI providers", key: "", run: function () { openMcpSettings("providers"); } },
    { id: "settings-mcp", label: "Settings — MCP servers & resources", key: "", run: function () { openMcpSettings("servers"); } },
    { id: "settings-status", label: "Settings — status", key: "", run: function () { openMcpSettings("status"); } },
    { id: "settings-permissions", label: "Settings — permissions & rules", key: "", run: function () { openMcpSettings("permissions"); } },
    { id: "settings-skills", label: "Settings — skills", key: "", run: function () { openMcpSettings("skills"); } },
    { id: "settings-memory", label: "Settings — memory", key: "", run: function () { openMcpSettings("memory"); } },
    { id: "settings-schedules", label: "Settings — automation / scheduled jobs", key: "", run: function () { openMcpSettings("schedules"); } },
    { id: "settings-plugins", label: "Settings — plugins", key: "", run: function () { openMcpSettings("plugins"); } },
    { id: "dev-files", label: "Files & changes panel", key: "", run: function () { openDevPanel("files"); } },
    { id: "dev-worktree", label: "Worktree panel (git status)", key: "", run: function () { openDevPanel("worktree"); } },
    { id: "context", label: "Context panel (plan/todo, files, usage)", key: "", run: function () { toggleCtx(); } },
    { id: "transcript", label: "Transcript (Ctrl+O)", key: "", run: function () { openTranscript(); } },
    { id: "find", label: "Find in chat (Ctrl+F)", key: "", run: function () { openFind(); } },
    { id: "sr", label: "Screen reader mode on/off", key: "", run: function () { toggleSrMode(); } },
    { id: "rewind", label: "Rewind session (/rewind)", key: "", run: rewindSession },
    { id: "theme", label: "Theme — next (/theme <name>)", key: "T", run: cycleTheme },
    { id: "theme-grid", label: "Theme — pick (grid, 2 themes)", key: "", run: openThemeGrid },
    { id: "keybinds", label: "Keys — show current (/keybinds)", key: "", run: showKeybinds },
    { id: "notify", label: "Notifications on/off (/notify on|off)", key: "", run: toggleNotify },
    { id: "help", label: "Keyboard help (Ctrl+K palette)", key: "Ctrl+/", run: openHelp },
    { id: "terminal", label: "Terminal (PTY) — open/close", key: "Ctrl+`", run: termToggle },
    { id: "editor", label: "Edit file… (editor)", key: "", run: function () {
        var pth = window.prompt("File path to edit: ", "");
        if (pth) openEditor(pth);
      } },
    { id: "clear", label: "Clear chat view", key: "", run: function () { var l = $("log"); if (l) l.textContent = ""; updateEmpty(); } }
  ];
  var _pIdx = 0, _pItems = [], _paletteFocus = null;
  function sysAction(action) {
    var out = $("sysOut");
    var box = $("systemPanel");
    if (!out) return;
    var msg = action === "restart" ? "Restart gama-harness service?"
      : (action === "update" ? "Pull update from local/master (git pull --ff-only)?" : "Run gama doctor?");
    if (!window.confirm(msg)) return;
    out.hidden = false;
    out.textContent = "working…";
    var _sbtns = box.querySelectorAll ? box.querySelectorAll("button") : [];
    Array.prototype.forEach.call(_sbtns, function (b0) { b0.disabled = true; });
    function _reenable() { Array.prototype.forEach.call(_sbtns, function (b0) { b0.disabled = false; }); }
    fetchJSON("/admin/system", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ action: action }),
      timeout: 90000
    }).then(function (r) {
      _reenable();
      if (r && r.out) out.textContent = String(r.out);
      else if (r && r.err) out.textContent = "Error: " + String(r.err);
      else out.textContent = JSON.stringify(r, null, 2);
      if (action === "restart" && r && r.ok) {
        out.textContent += "\n\nRestart scheduled — page will refresh in 5 s…";
        setTimeout(function () { try { location.reload(); } catch (e) {} }, 5000);
      }
      if (action === "update" && r && r.ok) {
        try { loadSystem(); } catch (e2) {}
      }
    }).catch(function (e) {
      _reenable();
      out.textContent = "error: " + (e && e.message ? e.message : e);
    });
  }
  function loadSystem() {
    var meta = $("systemMeta"), box = $("systemPanel");
    if (!meta || !box) return;
    meta.textContent = "…";
    fetchJSON("/admin/system", { timeout: 15000 }).then(function (j) {
      j = j || {};
      box.textContent = "";
      meta.textContent = j.ok ? ("v" + (j.version || "?") + " · " + (j.service || "?")) : "error";
      function _fmtUp(s) {
        s = Number(s || 0);
        if (s >= 86400) return Math.floor(s / 86400) + " d " + Math.floor((s % 86400) / 3600) + " h";
        if (s >= 3600) return Math.floor(s / 3600) + " h " + Math.floor((s % 3600) / 60) + " min";
        if (s >= 60) return Math.floor(s / 60) + " min " + (s % 60) + " s";
        return s + " s";
      }
      box.appendChild(adminTable("Harness", [
        ["Version", j.version], ["Build SHA", j.build_sha], ["Git HEAD", j.git_head],
        ["Branch", j.branch], ["Uncommitted", j.git_dirty], ["Behind (local)", j.behind_local],
        ["Ahead (local)", j.ahead_local], ["Service", j.service], ["PID", j.pid],
        ["Uptime", _fmtUp(j.uptime_s)], ["Python", j.python], ["Model", j.model]
      ]));
      var ctl = el("div", "adminBlock");
      ctl.appendChild(el("h3", null, "Update / service"));
      var row = el("div", "row");
      var bu = el("button", null, "Pull update (git ff-only)");
      bu.type = "button"; bu.onclick = function () { sysAction("update"); };
      var br = el("button", "danger", "Restart harness");
      br.type = "button"; br.onclick = function () { sysAction("restart"); };
      var bd = el("button", null, "gama doctor");
      bd.type = "button"; bd.onclick = function () { sysAction("doctor"); };
      row.appendChild(bu); row.appendChild(br); row.appendChild(bd);
      ctl.appendChild(row);
      var out = el("pre", "sys-out", "");
      out.id = "sysOut"; out.hidden = true;
      ctl.appendChild(out);
      box.appendChild(ctl);
      var provs = Array.isArray(j.providers) ? j.providers : [];
      box.appendChild(adminTable("Providers (" + provs.length + ")", provs.map(function (p) {
        return [String(p.name || "?"),
          String(p.model || "") + " · " + String(p.tier || "") +
          " · " + (p.key_configured ? "key:yes" : "key:no") +
          (p.enabled === false ? " · OFF" : "") + (p.dead ? " · DEAD" : "")];
      })));
      fetchJSON("/models/health?limit=30", { timeout: 8000 }).then(function (h) {
        var ms = h && Array.isArray(h.models) ? h.models : [];
        if (ms.length && box && !box.querySelector("#sysHealthBlock")) {
          var blk = adminTable("Model health", ms.map(function (m) {
            var st = m.healthy === true ? "OK" : (m.healthy === false ? "FAIL" : "?");
            if (m.ok === true) st = "OK"; else if (m.ok === false) st = "FAIL";
            return [String(m.id || m.name || m.model || "?"), st + (m.ms != null ? (" · " + m.ms + "ms") : "")];
          }));
          blk.id = "sysHealthBlock";
          box.appendChild(blk);
        }
      }).catch(function () {});
    }).catch(function (e) {
      meta.textContent = "error: " + (e && e.message ? e.message : e);
      box.textContent = "";
      box.appendChild(el("div", "muted", "Unable to load /admin/system"));
    });
  }
  function switchTab(name) {
    /* PANEL_TAB_DIRECT_V1: Metrics/Admin/Fleet are in the "More" menu (opencode-style topbar) */
    document.querySelectorAll(".tab").forEach(function (x) { x.classList.remove("active"); });
    document.querySelectorAll(".pane").forEach(function (p) { p.classList.remove("active"); });
    var pane = $("tab-" + name);
    if (pane) pane.classList.add("active");
    var crumb = $("crumbTitle"); if (crumb) crumb.textContent = name;
    try { document.body.classList.toggle("panel-open", name !== "chat"); } catch (ePO) {}
    if (name === "metrics") loadStats();
    else if (name === "admin") loadAdmin();
    else if (name === "system") loadSystem();
  }
  function nextModel() {
    var sel = $("model");
    if (!sel || !sel.options || !sel.options.length) return;
    var i = sel.selectedIndex + 1;
    if (i >= sel.options.length) i = 0;
    sel.selectedIndex = i;
    updateModelChip();
    var o = sel.options[i];
    appendMsg("bot", el("div", "bubble muted", "Model: " + (o && o.textContent ? o.textContent : "")));
  }
  function paletteApprove(action) {
    var id = window.prompt("ID for " + action + ":", "");
    if (!id) return;
    var box = el("div", "approval");
    box.textContent = action + ": " + id.trim() + " …";
    appendMsg("bot", box);
    decide(id.trim(), action, box);
  }
  function themeCommand(name) {
    return {
      id: "/theme " + name,
      label: "/theme " + name,
      key: "",
      run: function () {
        applyTheme(name);
        appendMsg("bot", el("div", "bubble muted", "Theme: " + name));
      }
    };
  }
  /* SLASH_AUTOCOMPLETE_V1: dynamic remote slash commands from GET /slash/list */
  var _slashRemote = [], _slashRemoteTs = 0, _slashRemoteLoading = false, _slashRemoteLoaded = false;
  function loadSlashCommands(force) {
    if (!token()) return Promise.resolve([]);
    if (!force && _slashRemoteTs && (Date.now() - _slashRemoteTs) < 60000) {
      return Promise.resolve(_slashRemote || []);
    }
    if (_slashRemoteLoading) return Promise.resolve(_slashRemote || []);
    _slashRemoteLoading = true;
    return fetchJSON("/slash/list", { timeout: 4000 }).then(function (j) {
      var arr = (j && Array.isArray(j.commands)) ? j.commands : [];
      var list = [];
      arr.forEach(function (raw) {
        if (!raw || typeof raw !== "object") return;
        var nm = String(raw.name || "").trim();
        if (!nm) return;
        if (nm.charAt(0) !== "/") nm = "/" + nm;
        list.push({
          name: nm,
          description: String(raw.description || ""),
          example: String(raw.example || ""),
          min_args: Number(raw.min_args || 0) || 0,
          source: String(raw.source || "custom"),
          argument_hint: String(raw.argument_hint || ""),
          model: String(raw.model || ""),
          allowed_tools: Array.isArray(raw.allowed_tools) ? raw.allowed_tools : []
        });
      });
      _slashRemote = list;
      _slashRemoteLoaded = true;
      _slashRemoteTs = Date.now();
      _slashRemoteLoading = false;
      if (_menuKind === "cmd") {
        var _inp = $("input");
        var _pop = $("mentionPop");
        if (_inp && String(_inp.value || "").charAt(0) === "/" && _pop && !_pop.hidden &&
            typeof paletteMatches === "function" && typeof renderMention === "function") {
          var _cmds = paletteMatches(_inp.value);
          if (_cmds && _cmds.length) renderMention(_cmds, "cmd");
        }
      }
      return list;
    }).catch(function () {
      _slashRemoteLoading = false;
      _slashRemoteTs = Date.now();
      return _slashRemote || [];
    });
  }
  function ensureSlashCommands() {
    if (_slashRemoteLoaded || _slashRemoteLoading) return;
    if (!token()) return;
    if (_slashRemoteTs && (Date.now() - _slashRemoteTs) < 60000) return;
    try { loadSlashCommands().catch(function () {}); } catch (e) {}
  }
  function slashRemoteItems() {
    var out = [];
    (_slashRemote || []).forEach(function (cmd) {
      if (!cmd || typeof cmd !== "object") return;
      var name = String(cmd.name || "").trim();
      if (!name) return;
      if (name.charAt(0) !== "/") name = "/" + name;
      var hint = String(cmd.argument_hint || "");
      var minArgs = Number(cmd.min_args || 0) || 0;
      var desc = String(cmd.description || "");
      var source = String(cmd.source || "custom");
      var label = name + (hint ? " " + hint : "") + (desc ? " — " + desc : "");
      out.push({
        id: name,
        label: label,
        key: source,
        desc: desc,
        hint: hint,
        source: source,
        minArgs: minArgs,
        run: function () {
          var inp = $("input");
          if (hint || minArgs > 0) {
            if (inp) {
              inp.value = name + " ";
              try { inp.focus(); } catch (e1) {}
              try { if (typeof autoGrow === "function") autoGrow(); } catch (e2) {}
            }
            try { if (typeof updateMentionMenu === "function") updateMentionMenu(); } catch (e3) {}
            return;
          }
          if (typeof send === "function") {
            send(name, getSid(), [], {});
            return;
          }
          if (inp) {
            inp.value = name + " ";
            try { inp.focus(); } catch (e4) {}
            try { if (typeof autoGrow === "function") autoGrow(); } catch (e5) {}
            try { if (typeof updateMentionMenu === "function") updateMentionMenu(); } catch (e6) {}
          }
        }
      });
    });
    return out;
  }
  function slashMatches(q) {
    ensureSlashCommands();
    var raw = q.slice(1);
    var parts = raw.split(/\s+/).filter(function (x) { return x; });
    var cmd = (parts[0] || "").toLowerCase();
    var rest = parts.slice(1).join(" ").toLowerCase();
    var themeCmds = THEMES.map(themeCommand);
    var _localIds = {
      "/theme": 1, "/keybinds": 1, "/notify": 1, "/rewind": 1
    };
    function _mergeRemote(localList, limit) {
      var res = localList.slice();
      slashRemoteItems().forEach(function (c) {
        var idl = String(c.id || "").toLowerCase();
        if (_localIds[idl]) return;
        var dup = false;
        for (var i = 0; i < res.length; i++) {
          if (String(res[i].id || "").toLowerCase() === idl) { dup = true; break; }
        }
        if (!dup) res.push(c);
      });
      if (limit && res.length > limit) res = res.slice(0, limit);
      return res;
    }
    if (!cmd) {
      return _mergeRemote([{
        id: "/theme", label: "/theme <name> — set theme", key: "",
        run: function () { appendMsg("bot", el("div", "bubble muted", "Themes: " + THEMES.join(", "))); }
      }, { id: "/keybinds", label: "/keybinds — show current keys", key: "", run: showKeybinds },
        { id: "/notify", label: "/notify on|off — notifications", key: "", run: toggleNotify },
        { id: "/rewind", label: "/rewind — rewind session to turn", key: "", run: rewindSession }], 80);
    }
    if ("theme".indexOf(cmd) === 0) {
      if (!rest) return themeCmds;
      return themeCmds.filter(function (c) { return c.id.toLowerCase().indexOf(("/theme " + rest)) >= 0; });
    }
    if ("keybinds".indexOf(cmd) === 0) {
      return [{ id: "/keybinds", label: "/keybinds — show current keys", key: "", run: showKeybinds }];
    }
    if ("notify".indexOf(cmd) === 0) {
      return [{
        id: "/notify on", label: "/notify on — enable", key: "",
        run: function () { setNotify(true); appendMsg("bot", el("div", "bubble muted", "Notifications: on")); }
      }, {
        id: "/notify off", label: "/notify off — disable", key: "",
        run: function () { setNotify(false); appendMsg("bot", el("div", "bubble muted", "Notifications: off")); }
      }].filter(function (c) { return c.id.indexOf("/notify " + rest) >= 0 || !rest; });
    }
    if ("rewind".indexOf(cmd) === 0) {
      return [{ id: "/rewind", label: "/rewind — rewind session to turn", key: "", run: rewindSession }];
    }
    var all = [{
      id: "/theme", label: "/theme <name> — set theme", key: "",
      run: function () { appendMsg("bot", el("div", "bubble muted", "Themes: " + THEMES.join(", "))); }
    }, { id: "/keybinds", label: "/keybinds — show current keys", key: "", run: showKeybinds },
      { id: "/notify", label: "/notify on|off — notifications", key: "", run: toggleNotify },
      { id: "/rewind", label: "/rewind — rewind session to turn", key: "", run: rewindSession }];
    var locals = all.filter(function (c) { return c.id.indexOf("/" + cmd) >= 0; });
    var remotes = slashRemoteItems().filter(function (c) {
      var idl = String(c.id || "").toLowerCase();
      if (idl.indexOf("/" + cmd) === 0) return true;
      var bare = idl.charAt(0) === "/" ? idl.slice(1) : idl;
      return bare.indexOf(cmd) === 0;
    });
    var merged = locals.slice();
    remotes.forEach(function (c) {
      var idl = String(c.id || "").toLowerCase();
      if (_localIds[idl]) return;
      var dup = false;
      for (var i = 0; i < merged.length; i++) {
        if (String(merged[i].id || "").toLowerCase() === idl) { dup = true; break; }
      }
      if (!dup) merged.push(c);
    });
    if (merged.length > 80) merged = merged.slice(0, 80);
    return merged;
  }
  var _paletteFiles = [], _paletteFilesQ = "", _paletteSeq = 0;
  function _paletteDynamic(raw) {
    var out = [];
    if (raw.charAt(0) === "#") {
      var qs = raw.slice(1);
      mergedSessions().slice(0, 200).forEach(function (s) {
        var lbl = String(s.name || s.preview || s.title || s.sid);
        if (qs && (lbl + " " + s.sid).toLowerCase().indexOf(qs) < 0) return;
        out.push({ id: "sess:" + s.sid, label: lbl, key: "session",
                   run: function () { openSession(s.sid); } });
      });
    } else if (raw.charAt(0) === ":") {
      var qm = raw.slice(1);
      modelMenuEntries().slice(0, 300).forEach(function (m) {
        var lbl = String(m.label || m.id);
        if (qm && (lbl + " " + m.id + " " + m.provider).toLowerCase().indexOf(qm) < 0) return;
        out.push({ id: "model:" + m.id, label: lbl + " · " + m.provider, key: "model",
                   run: function () { chooseModel(m.id); } });
      });
    } else if (raw.charAt(0) === "@") {
      var qf = raw.slice(1).toLowerCase();
      _paletteFiles.forEach(function (pth) {
        if (qf && String(pth).toLowerCase().indexOf(qf) < 0) return;
        out.push({ id: "file:" + pth, label: String(pth), key: "file",
                   run: function () { openFileViewer(pth, 0); } });
      });
      if (qf && qf !== _paletteFilesQ) {
        _paletteFilesQ = qf;
        var _seq = ++_paletteSeq;
        fetchJSON("/files/search?q=" + encodeURIComponent(qf) + "&limit=40", { timeout: 6000 }).then(function (r) {
          if (_seq !== _paletteSeq) return;
          var arr = (r && (r.files || r.hits || r.items)) || [];
          _paletteFiles = arr.map(function (x) { return typeof x === "string" ? x : (x.path || x.file || ""); })
                              .filter(Boolean);
          var pin = $("paletteInput");
          if (pin && String(pin.value || "").charAt(0) === "@") renderPalette(pin.value);
        }).catch(function () {});
      }
    }
    return out;
  }
  function paletteMatches(q) {
    var raw = String(q || "").trim().toLowerCase();
    if (raw.charAt(0) === "/") return slashMatches(raw);
    if (raw.charAt(0) === "#" || raw.charAt(0) === ":" || raw.charAt(0) === "@") {
      var dyn = _paletteDynamic(raw);
      if (dyn.length) return dyn;
      return [{ id: raw, label: (raw.charAt(0) === "@" ? "No loaded files for: " :
               (raw.charAt(0) === "#" ? "No session for: " : "No model for: ")) + raw.slice(1),
                key: "", run: function () {} }];
    }
    q = raw;
    if (!q) return PALETTE_COMMANDS.slice();
    return PALETTE_COMMANDS.filter(function (c) {
      return (c.label + " " + c.id + " " + (c.key || "")).toLowerCase().indexOf(q) >= 0;
    });
  }
  function renderPalette(q) {
    var list = $("paletteList");
    if (!list) return;
    _pItems = paletteMatches(q);
    if (_pIdx >= _pItems.length) _pIdx = _pItems.length ? _pItems.length - 1 : 0;
    if (_pIdx < 0) _pIdx = 0;
    list.textContent = "";
    if (!_pItems.length) {
      list.appendChild(el("div", "palette-empty", "No command for that input."));
      return;
    }
    _pItems.forEach(function (c, i) {
      var row = el("div", "palette-item" + (i === _pIdx ? " active" : ""));
      row.id = "palette-opt-" + i;
      row.setAttribute("role", "option");
      row.setAttribute("aria-selected", i === _pIdx ? "true" : "false");
      row.appendChild(el("span", "pl", c.label));
      row.appendChild(el("span", "pk", c.key || ""));
      row.addEventListener("click", function () { runPalette(c); });
      list.appendChild(row);
    });
    var pin = $("paletteInput");
    if (pin) pin.setAttribute("aria-activedescendant", "palette-opt-" + _pIdx);
  }
  function runPalette(c) {
    if (!c) return;
    closePalette();
    try { c.run(); } catch (e) {
      appendMsg("bot", el("div", "bubble err", "Command '" + c.id + "' error: " + e.message));
    }
  }
  function openPalette() {
    var m = $("paletteModal"), inp = $("paletteInput");
    if (!m) return;
    _paletteFocus = document.activeElement;
    m.hidden = false;
    _pIdx = 0;
    if (inp) { inp.value = ""; inp.setAttribute("aria-expanded", "true"); try { inp.focus(); } catch (e) {} }
    renderPalette("");
  }
  var _findState = { hits: [], idx: -1 };
  function _clearFindMarks() {
    var log = $("log");
    if (!log) return;
    var marks = log.querySelectorAll("mark.find-hit");
    for (var i = 0; i < marks.length; i++) {
      var m = marks[i];
      var parent = m.parentNode;
      if (!parent) continue;
      parent.replaceChild(document.createTextNode(m.textContent || ""), m);
      parent.normalize();
    }
    _findState.hits = []; _findState.idx = -1;
    var cnt = $("findCount"); if (cnt) cnt.textContent = "0/0";
  }
  function _findJump(delta) {
    var hits = _findState.hits;
    if (!hits.length) return;
    _findState.idx = (_findState.idx + delta + hits.length) % hits.length;
    hits.forEach(function (h, i) { h.classList.toggle("find-cur", i === _findState.idx); });
    try { hits[_findState.idx].scrollIntoView({ block: "center" }); } catch (e) {}
    var cnt = $("findCount");
    if (cnt) cnt.textContent = (_findState.idx + 1) + "/" + hits.length;
  }
  function findInChat() {
    var inp = $("findInput"), log = $("log"), cnt = $("findCount");
    if (!inp || !log) return;
    var q = String(inp.value || "");
    _clearFindMarks();
    if (q.length < 2) { if (cnt) cnt.textContent = "0/0"; return; }
    var walker = document.createTreeWalker(log, NodeFilter.SHOW_TEXT, null);
    var nodes = [], n;
    while ((n = walker.nextNode())) nodes.push(n);
    var lq = q.toLowerCase();
    nodes.forEach(function (tn) {
      var txt = tn.nodeValue || "", low = txt.toLowerCase(), pos = 0, at;
      while ((at = low.indexOf(lq, pos)) >= 0 && _findState.hits.length < 500) {
        var range = document.createRange();
        range.setStart(tn, at); range.setEnd(tn, at + q.length);
        var mk = document.createElement("mark");
        mk.className = "find-hit";
        try { range.surroundContents(mk); } catch (e) { break; }
        _findState.hits.push(mk);
        tn = mk.nextSibling; if (!tn) break;
        txt = tn.nodeValue || ""; low = txt.toLowerCase(); pos = 0;
      }
    });
    if (cnt) cnt.textContent = _findState.hits.length ? ("1/" + _findState.hits.length) : "0/0";
    if (_findState.hits.length) { _findState.idx = -1; _findJump(1); }
  }
  var _fvPath = "";
  var _fvPrevFocus = null, _edPrevFocus = null;
  function closeFileViewer() {
    var m = $("fileViewer"); if (m) m.hidden = true;
    try { if (_fvPrevFocus && _fvPrevFocus.focus) _fvPrevFocus.focus(); } catch (eFVF) {}
    _fvPrevFocus = null;
  }
  /* JCODE_UI_CSS_V1: small CSS layer without external deps (reliability badge + full-width preview). */
  function ensureJcodeUiCss() {
    if ($("jcodeUiCss")) return;
    var st = document.createElement("style");
    st.id = "jcodeUiCss";
    st.textContent = [
      ".todo-text{flex:1 1 auto;min-width:0;overflow-wrap:anywhere}",
      ".todo-conf{display:inline-flex;align-items:center;gap:4px;margin-left:auto;padding:1px 6px;border-radius:999px;font-size:10px;line-height:1.5;font-family:var(--mono,ui-monospace,monospace);border:1px solid currentColor;white-space:nowrap;flex-shrink:0;text-decoration:none}",
      ".todo-conf-dot{width:6px;height:6px;border-radius:50%;background:currentColor;display:inline-block}",
      ".todo-conf-speculative{color:#d29922}",
      ".todo-conf-plausible{color:#58a6ff}",
      ".todo-conf-validated{color:#3fb950}",
      ".todo-conf-verified{color:#a371f7}",
      ".fv-fw[aria-pressed=\"true\"]{border-color:var(--acc,#58a6ff);color:var(--acc,#58a6ff)}",
      "#fileViewer.fv-fullwidth .modal-box{width:min(1600px,98vw)!important;max-width:none!important;max-height:96vh!important}",
      "#fileViewer.fv-fullwidth .fv-body{max-height:none!important;flex:1 1 auto}",
      "#fileViewer.fv-fullwidth .fv-src{white-space:pre-wrap;word-break:break-word}"
    ].join("\n");
    try { (document.head || document.documentElement).appendChild(st); } catch (e) {}
  }
  function previewFullWidthSaved() {
    try { return localStorage.getItem(PREVIEW_FW_KEY) === "1"; } catch (e) { return false; }
  }
  function applyPreviewFullWidth(on) {
    on = !!on;
    var m = $("fileViewer"), b = $("fileViewerFullWidth");
    if (m) m.classList.toggle("fv-fullwidth", on);
    if (b) {
      b.setAttribute("aria-pressed", on ? "true" : "false");
      b.classList.toggle("on", on);
      try { b.textContent = _mt("previewFullWidth"); } catch (e0) {}
    }
    return on;
  }
  function setPreviewFullWidth(on, persist) {
    on = !!on;
    if (persist !== false) { try { localStorage.setItem(PREVIEW_FW_KEY, on ? "1" : "0"); } catch (e) {} }
    return applyPreviewFullWidth(on);
  }
  function togglePreviewFullWidth() {
    var m = $("fileViewer");
    var cur = m ? m.classList.contains("fv-fullwidth") : previewFullWidthSaved();
    return setPreviewFullWidth(!cur, true);
  }
  function initPreviewFullWidth() {
    ensureJcodeUiCss();
    var b = $("fileViewerFullWidth");
    if (b) b.addEventListener("click", function () { togglePreviewFullWidth(); });
    applyPreviewFullWidth(previewFullWidthSaved());
    try {
      window.__gamaPreviewFullWidth = {
        toggle: togglePreviewFullWidth, set: setPreviewFullWidth,
        saved: previewFullWidthSaved, key: PREVIEW_FW_KEY
      };
    } catch (e2) {}
  }
  /* FILE_EDITOR_V1 (2026-12-03): in-app editor with CAS protection (409 if the file changed). */
  var _ed = { path: "", sha: "", dirty: false };

  function editorSyncGutter() {
    var t = $("editorText"), g = $("editorGutter");
    if (!t || !g) return;
    var n = (t.value.match(/\n/g) || []).length + 1;
    var out = [];
    for (var i = 1; i <= n; i++) out.push(i);
    g.textContent = out.join("\n");
    g.scrollTop = t.scrollTop;
  }

  function editorMark(dirty) {
    _ed.dirty = !!dirty;
    var d = $("editorDirty");
    if (d) d.hidden = !dirty;
    var b = $("editorSave");
    if (b) b.disabled = !dirty;
  }

  function openEditor(path) {
    var m = $("editorModal");
    if (!m) return;
    _ed.path = String(path || "");
    var t = $("editorText");
    if (t) t.value = "";
    editorMark(false);
    if (splitActive()) {
      try { var _dp2 = $("devPanel"); if (_dp2 && !_dp2.hidden) closeDevPanel(); } catch (e0) {}
      try { var _tp2 = $("termPanel"); if (_tp2 && !_tp2.hidden) termShow(false); } catch (e1) {}
      try { var _fm3 = $("fileViewer"); if (_fm3) _fm3.hidden = true; } catch (e2) {}
    }
    if (m.hidden) { try { _edPrevFocus = document.activeElement; } catch (eEDF0) {} }
    m.hidden = false;
    try { trapTab(m); } catch (eEDT) {}  /* EDITOR_FOCUS_TRAP_V1 */
    if (splitActive()) { try { splitSyncPanels(); } catch (e3) {} }
    var st = $("editorStatus");
    if (st) st.textContent = "Loading…";
    var pe = $("editorPath");
    if (pe) pe.textContent = _ed.path;
    _edSeq = (_edSeq || 0) + 1;
    var _edMy = _edSeq, _edPath0 = _ed.path;
    fetchJSON("/file/view?path=" + encodeURIComponent(_ed.path) + "&max=400000", { timeout: 15000 })
      .then(function (j) {
        if (_edMy !== _edSeq || _ed.path !== _edPath0) return;  /* EDITOR_LOAD_RACE_V1 */
        if (!j || j.ok === false) throw new Error((j && j.err) || "not allowed");
        _ed.sha = String(j.sha256 || "");
        var txt = String(j.text || "");
        if (t) t.value = txt;
        if (st) st.textContent = (j.lines || 0) + " lines · " + (j.bytes || 0) + " B" + (j.truncated ? " · truncated (cannot be saved)" : "");
        if (t) t.disabled = !!j.truncated;
        editorSyncGutter();
        editorMark(false);
        try { if (t) t.focus(); } catch (e) {}
      }).catch(function (e) {
        if (st) st.textContent = "Error: " + (e && e.message ? e.message : e);
      });
  }

  function closeEditorSafe() {
    try {
      if (_ed.dirty && !window.confirm("Close editor and lose unsaved changes?")) return;  /* EDITOR_DIRTY_CONFIRM_V1 */
    } catch (eCE0) {}
    var m = $("editorModal"); if (m) m.hidden = true;
    try { if (_edPrevFocus && _edPrevFocus.focus) _edPrevFocus.focus(); } catch (eEDF) {}
    _edPrevFocus = null;
  }
  function saveEditor() {
    var t = $("editorText"), st = $("editorStatus");
    if (!t || !_ed.path) return;
    if (!_ed.dirty) return;
    var body = { path: _ed.path, content: t.value };
    if (_ed.sha) body.expected_sha256 = _ed.sha;
    fetchJSON("/file/save", {
      method: "POST", timeout: 20000,
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body)
    }).then(function (j) {
      if (!j || j.ok === false) throw new Error((j && j.err) || "save failed");
      _ed.sha = String(j.sha256 || "");
      editorMark(false);
      if (st) st.textContent = "Saved · " + (j.bytes || 0) + " B";
      try { showToast("Saved: " + _ed.path.split("/").pop()); } catch (e) {}
    }).catch(function (e) {
      var msg = (e && e.message) ? e.message : String(e);
      if (st) st.textContent = "Error: " + msg;
      if (msg.indexOf("409") >= 0) {
        if (st) st.textContent = "File changed meanwhile — click Refresh (your edits are in the field).";
      }
    });
  }

  function initEditor() {
    if (!$("editorModal")) return;
    try { window.__openEditor = openEditor; } catch (e) {}  // TEST_HOOK_EDITOR_V1
    var t = $("editorText");
    if (t) {
      t.addEventListener("input", function () { editorMark(true); editorSyncGutter(); });
      t.addEventListener("scroll", function () { var g = $("editorGutter"); if (g) g.scrollTop = t.scrollTop; });
      t.addEventListener("keydown", function (e) {
        if ((e.ctrlKey || e.metaKey) && (e.key === "s" || e.key === "S")) { e.preventDefault(); saveEditor(); }
        else if (e.key === "Tab") {
          e.preventDefault();
          var st = t.selectionStart, en = t.selectionEnd;
          t.value = t.value.slice(0, st) + "    " + t.value.slice(en);
          t.selectionStart = t.selectionEnd = st + 4;
          editorMark(true); editorSyncGutter();
        } else if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); closeEditorSafe(); }
      });
    }
    var b = $("editorSave"); if (b) b.addEventListener("click", saveEditor);
    var r = $("editorReload"); if (r) r.addEventListener("click", function () {
      if (_ed.dirty && !window.confirm("Refresh and lose changes?")) return;
      openEditor(_ed.path);
    });
    var c = $("editorClose"); if (c) c.addEventListener("click", closeEditorSafe);
  }

  var _fvSeq = 0;
  function openFileViewer(path, line) {
    var m = $("fileViewer"), b = $("fileViewerBody"), t = $("fileViewerTitle"), st = $("fileViewerStatus");
    if (!m || !b) return;
    _fvPath = String(path || "");
    var _myFv = ++_fvSeq, _fvP0 = _fvPath;  /* FILEVIEW_RACE_V1 */
    applyPreviewFullWidth(previewFullWidthSaved());
    if (splitActive()) {
      try { var _dp3 = $("devPanel"); if (_dp3 && !_dp3.hidden) closeDevPanel(); } catch (e0) {}
      try { var _tp3 = $("termPanel"); if (_tp3 && !_tp3.hidden) termShow(false); } catch (e1) {}
      try { var _em3 = $("editorModal"); if (_em3) _em3.hidden = true; } catch (e2) {}
    }
    if (m.hidden) { try { _fvPrevFocus = document.activeElement; } catch (eFVF0) {} }
    m.hidden = false;
    try { trapTab(m); } catch (eFVT) {}  /* FILEVIEWER_FOCUS_TRAP_V1 */
    if (splitActive()) { try { splitSyncPanels(); } catch (e3) {} }
    try { var _fvc = $("fileViewerClose"); if (_fvc) _fvc.focus(); } catch (eFVC) {}
    if (t) t.textContent = _fvPath.split("/").pop() || "File";
    if (st) st.textContent = _fvPath;
    b.textContent = "";
    b.appendChild(el("p", "diff-info", "Loading…"));
    fetchJSON("/file/view?path=" + encodeURIComponent(_fvPath) + "&max=400000", { timeout: 12000 }).then(function (j) {
      if (_myFv !== _fvSeq || _fvPath !== _fvP0) return null;
      if (!j || j.ok === false) throw new Error((j && j.err) || "not allowed");
      return String(j.text || "");
    }).then(function (txt) {
      if (txt === null || _myFv !== _fvSeq || _fvPath !== _fvP0) return;
      b.textContent = "";
      var head = el("div", "fv-head");
      head.appendChild(el("span", "fv-path", _fvPath));
      var be = el("button", "fv-edit", "Edit");
      be.type = "button";
      be.onclick = function () { openEditor(_fvPath); };
      head.appendChild(be);
      var slice = String(txt || "").slice(0, 400000);
      var _isHtml = /\.html?$/i.test(String(_fvPath || ""));
      var _iframe = null, _preRef = null, _pvBtn = null;
      if (_isHtml) {
        _pvBtn = el("button", "fv-preview", "Preview");
        _pvBtn.type = "button";
        _pvBtn.setAttribute("aria-pressed", "false");
        _pvBtn.onclick = function () {
          if (!_iframe) return;
          var _showPv = _iframe.hidden;
          _iframe.hidden = !_showPv;
          if (_preRef) _preRef.hidden = _showPv;
          _pvBtn.setAttribute("aria-pressed", _showPv ? "true" : "false");
          _pvBtn.textContent = _showPv ? "Code" : "Preview";
          if (_showPv) { try { _iframe.setAttribute("srcdoc", slice); } catch (ePVI) {} }
        };
        head.appendChild(_pvBtn);
      }
      b.appendChild(head);
      var pre = el("div", "fv-code");
      _preRef = pre;
      var lines = slice.split("\n");
      var target = parseInt(line, 10) || 0;
      for (var i = 0; i < lines.length; i++) {
        var row = el("div", "fv-line" + ((i + 1) === target ? " fv-target" : ""));
        row.appendChild(el("span", "fv-num", String(i + 1)));
        row.appendChild(el("span", "fv-src", lines[i]));
        pre.appendChild(row);
      }
      b.appendChild(pre);
      if (_isHtml) {
        _iframe = document.createElement("iframe");
        _iframe.className = "fv-html-preview";
        _iframe.setAttribute("sandbox", "allow-scripts");
        _iframe.setAttribute("title", "HTML preview");
        _iframe.hidden = true;
        b.appendChild(_iframe);
      }
      if (target) {
        var hit = pre.querySelector(".fv-target");
        if (hit) { try { hit.scrollIntoView({ block: "center" }); } catch (e) {} }
      }
    }).catch(function (e) {
      if (_myFv !== _fvSeq) return;
      b.textContent = "";
      b.appendChild(el("p", "diff-info", "Cannot open file: " + ((e && e.message) || e)));
    });
    var cp = $("fileViewerCopy");
    if (cp) cp.onclick = function () { copyText(_fvPath); if (st) st.textContent = "path copied"; };
    var dl = $("fileViewerDownload");
    if (dl) dl.onclick = function () {
      try {
        if (typeof downloadPath === "function") { downloadPath(_fvPath, st); return; }
        fetch("/download?path=" + encodeURIComponent(_fvPath), { headers: headers({}) })
          .then(function (r) { if (!r.ok) throw new Error("HTTP " + r.status); return r.blob(); })
          .then(function (blob) {
            var u = URL.createObjectURL(blob); var a = document.createElement("a");
            a.href = u; a.download = String(_fvPath || "file").split("/").pop(); document.body.appendChild(a); a.click();
            setTimeout(function () { try { a.remove(); URL.revokeObjectURL(u); } catch (e0) {} }, 800);
          }).catch(function (eD) { if (st) st.textContent = "error: " + (eD && eD.message ? eD.message : eD); });
      } catch (e) {}
    };
  }

  function openFind() {
    var bar = $("findBar");
    if (!bar) return;
    bar.hidden = false;
    var inp = $("findInput");
    if (inp) { try { inp.focus(); inp.select(); } catch (e) {} }
  }
  function closeFind() {
    var bar = $("findBar");
    if (bar) bar.hidden = true;
    _clearFindMarks();
  }
  function closePalette() {
    var m = $("paletteModal");
    if (m) m.hidden = true;
    var inp = $("paletteInput"); if (inp) inp.setAttribute("aria-expanded", "false");
    if (_paletteFocus && _paletteFocus.focus) { try { _paletteFocus.focus(); } catch (e) {} }
    _paletteFocus = null;
  }
  function togglePalette() {
    var m = $("paletteModal");
    if (m && !m.hidden) closePalette(); else openPalette();
  }
  function movePalette(d) {
    if (!_pItems.length) return;
    _pIdx = (_pIdx + d + _pItems.length) % _pItems.length;
    renderPalette($("paletteInput") ? $("paletteInput").value : "");
  }
  function trapTab(modal) {
    if (!modal || modal.__trap) return;
    modal.__trap = true;
    modal.addEventListener("keydown", function (ev) {
      if (ev.key !== "Tab") return;
      var f = Array.prototype.filter.call(
        modal.querySelectorAll('button,input,select,textarea,a[href],[tabindex]:not([tabindex="-1"])'),
        function (e) { return !e.disabled && e.offsetParent !== null; });
      if (!f.length) return;
      var first = f[0], last = f[f.length - 1];
      if (ev.shiftKey && document.activeElement === first) { ev.preventDefault(); last.focus(); }
      else if (!ev.shiftKey && document.activeElement === last) { ev.preventDefault(); first.focus(); }
    });
  }

  /* ---- composer: auto-grow, @ files, / commands ---- */
  /* MENTION_CONTEXT_UI_V1: quick context tokens (@git, @folder:<path>) rendered above file matches. */
  var _menuItems = [], _menuIdx = 0, _menuKind = "", _mentionStart = -1, _mentionEnd = -1;
  var _mentionQuery = "";
  var _menuUserNav = false;   /* ENTER_SEND_V1: Enter sends the message unless the user selected a menu item with the arrow keys */
  function autoGrow() {
    var inp = $("input");
    if (!inp) return;
    inp.style.height = "auto";
    var cap = Math.round(window.innerHeight * 0.4);
    var h = Math.min(inp.scrollHeight, cap);
    inp.style.maxHeight = cap + "px";
    inp.style.height = Math.max(44, h) + "px";
  }
  function hideMenu() {
    _menuItems = []; _menuIdx = 0; _menuKind = ""; _mentionStart = -1; _mentionEnd = -1; _menuUserNav = false;
    _mentionQuery = "";
    if (_mentionTimer) { clearTimeout(_mentionTimer); _mentionTimer = null; }
    if (_mentionAc) { try { _mentionAc.abort(); } catch (e) {} _mentionAc = null; }
    _mentionSeq++;
    var p = $("mentionPop"); if (p) { p.hidden = true; p.textContent = ""; }
    var inp = $("input");
    if (inp) {
      inp.setAttribute("aria-expanded", "false");
      inp.removeAttribute("aria-activedescendant");
    }
  }
  function mentionName(p) {
    var a = String(p).split("/");
    return a[a.length - 1] || String(p);
  }
  function mentionQuickItems(q) {
    var s = String(q || "");
    var ql = s.toLowerCase();
    var out = [], seen = {};
    function add(it) {
      var k = String(it.insert || it.label || "");
      if (!k || seen[k]) return;
      seen[k] = true;
      out.push(it);
    }
    if (!ql || "git".indexOf(ql) === 0) {
      add({ ctx: true, label: "@git", insert: "@git ", desc: "git status + diff --stat" });
    }
    if (ql.indexOf("folder:") === 0 && ql.length > "folder:".length) {
      var tail = s.slice("folder:".length);
      add({ ctx: true, label: "@folder:" + tail, insert: "@folder:" + tail + " ", desc: "Folder listing context" });
    }
    if (!ql || "folder".indexOf(ql) === 0 || ql === "folder:") {
      add({ ctx: true, label: "@folder:.", insert: "@folder:. ", desc: "Workspace folder listing" });
    }
    return out.slice(0, 4);
  }
  function renderMention(items, kind) {
    var pop = $("mentionPop");
    if (!pop) return;
    if (kind === "file") {
      /* MENTION_DEDUPE_V1: quick ctx items first, dedupe by final token/path */
      var _rawAll = mentionQuickItems(_mentionQuery).concat(items || []);
      var _seen = {};
      var _merged = [];
      _rawAll.forEach(function (x) {
        if (!x) return;
        var k = x.ctx ? String(x.insert || x.label || "") : String(x.path || "");
        if (!k || _seen[k]) return;
        _seen[k] = 1;
        _merged.push(x);
      });
      items = _merged;
    }
    var all = items || [];
    _menuItems = all; _menuKind = kind; _menuUserNav = false;
    _menuIdx = Math.min(_menuIdx, Math.max(0, all.length - 1));
    pop.textContent = "";
    if (!all.length) {
      var empty = el("div", "mp-item mention-item mp-empty");
      empty.id = "mention-opt-0";
      empty.setAttribute("role", "option");
      empty.setAttribute("aria-disabled", "true");
      empty.appendChild(el("span", "mp-name", "no files"));
      pop.appendChild(empty);
      pop.hidden = false;
      var einp = $("input");
      if (einp) {
        einp.setAttribute("aria-expanded", "true");
        einp.removeAttribute("aria-activedescendant");
      }
      return;
    }
    all.forEach(function (it, i) {
      var row = el("div", "mp-item mention-item" + (i === _menuIdx ? " active" : ""));
      row.id = "mention-opt-" + i;
      row.setAttribute("role", "option");
      row.setAttribute("aria-selected", i === _menuIdx ? "true" : "false");
      if (kind === "file") {
        if (it && it.ctx) {
          row.className += " mp-ctx";
          row.appendChild(el("span", "mp-icon", "@"));
          row.appendChild(el("span", "mp-name", it.label));
          row.appendChild(el("span", "mp-path", it.desc || ""));
        } else {
          var dir = /\/$/.test(it.path) || it.dir === true || it.type === "dir";
          row.appendChild(el("span", "mp-icon", dir ? "📁" : "📄"));
          row.appendChild(el("span", "mp-name", mentionName(it.path) + (dir ? "/" : "")));
          row.appendChild(el("span", "mp-path", String(it.path)));
        }
      } else {
        row.appendChild(el("span", "mp-name", it.label));
        row.appendChild(el("span", "pk", it.key || it.id || ""));
      }
      row.onclick = function () { pickMention(it); };
      pop.appendChild(row);
    });
    pop.hidden = false;
    var inp = $("input");
    if (inp) {
      inp.setAttribute("aria-expanded", "true");
      inp.setAttribute("aria-activedescendant", "mention-opt-" + _menuIdx);
    }
  }
  function pickMention(it) {
    var inp = $("input");
    if (!inp) return;
    if (_menuKind === "file") {
      var v = inp.value;
      var ppos = inp.selectionStart;
      if (ppos === null || ppos === undefined) ppos = v.length;
      var phead = v.slice(0, ppos);
      var pm = /(^|[\s(])@([\w./:-]*)$/.exec(phead);
      if (!pm) { hideMenu(); return; }
      var pstart = ppos - pm[2].length - 1;
      if (it && it.ctx && it.insert) {
        /* MENTION_CTX_PICK_V1: recompute mention range at pick time (avoid stale caret) */
        var cins = String(it.insert);
        inp.value = v.slice(0, pstart) + cins + v.slice(ppos);
        var cpos = pstart + cins.length;
        try { inp.setSelectionRange(cpos, cpos); } catch (eMC) {}
        hideMenu();
        inp.focus();
        autoGrow();
        return;
      }
      var ins = "@" + it.path + " ";
      inp.value = v.slice(0, pstart) + ins + v.slice(ppos);
      var pos = pstart + ins.length;
      try { inp.setSelectionRange(pos, pos); } catch (e) {}
      addFilesToContext([it.path]);
      hideMenu();
      inp.focus();
      autoGrow();
      return;
    }
    if (_menuKind === "cmd") {
      inp.value = "";
      hideMenu();
      autoGrow();
      try { runPalette(it); } catch (e) {}
    }
  }
  var _mentionTimer = null, _mentionAc = null, _mentionSeq = 0;
  var _repoSearchOk = null;   // REPO_PICKER_V1: /repo/files (cijeli repo, fuzzy); null=nepoznato
  var _repoPickPrimed = false; // prefetch (empty q) so the backend fills the cache before typing
  function filesSearchFallback(q, seq) {
    /* REPO_PICKER_V1: fallback na staro ponasanje (/files/search po WORKDIR). */
    var ac = null;
    if (typeof AbortController !== "undefined") {
      ac = new AbortController();
      _mentionAc = ac;
    }
    var opts = { timeout: 0 };
    if (ac) opts.signal = ac.signal;
    fetchJSON("/files/search?q=" + encodeURIComponent(q) + "&limit=20", opts).then(function (j) {
      if (seq !== _mentionSeq) return;
      _filesSearchOk = true;
      var arr = Array.isArray(j) ? j : (j.files || j.results || j.matches || j.data || []);
      var items = arr.map(function (x) {
        if (typeof x === "string") return { path: x };
        return {
          path: String((x && (x.path || x.file || x.name)) || ""),
          type: x && x.type,
          dir: !!(x && x.dir)
        };
      }).filter(function (x) { return x.path; }).slice(0, 20);
      _menuIdx = 0;
      renderMention(items, "file");
    }).catch(function (e) {
      if (seq !== _mentionSeq) return;
      if (e && (e.status === 404 || e.status === 405)) _filesSearchOk = false;
      if (mentionQuickItems(_mentionQuery).length) {
        _menuIdx = 0;
        renderMention([], "file");
      } else {
        hideMenu();
      }
    });
  }
  function searchFiles(q) {
    if (_filesSearchOk === false && _repoSearchOk === false) {
      if (mentionQuickItems(_mentionQuery).length) {
        _menuIdx = 0;
        renderMention([], "file");
      } else {
        hideMenu();
      }
      return;
    }
    if (_mentionTimer) { clearTimeout(_mentionTimer); _mentionTimer = null; }
    var seq = ++_mentionSeq;
    if (_mentionAc) { try { _mentionAc.abort(); } catch (e) {} _mentionAc = null; }
    _mentionTimer = setTimeout(function () {
      _mentionTimer = null;
      if (seq !== _mentionSeq) return;
      if (_repoSearchOk === false) { filesSearchFallback(q, seq); return; }
      var rid = "";
      try { rid = String(getSid() || ""); } catch (e) { rid = ""; }
      /* REPO_PICKER_V1: prefetch empty q on the first '@' — the backend then sets the repo and fills the cache,
         so every subsequent keystroke comes from the cache (~0.3 s) without blocking. */
      if (!_repoPickPrimed && !q && _repoSearchOk !== false) {
        _repoPickPrimed = true;
        try {
          fetchJSON("/repo/files?sid=" + encodeURIComponent(rid) + "&q=&limit=1", { timeout: 2500 })
            .then(function (j) { if (!j || j.ok === false) _repoSearchOk = false; })
            .catch(function () {});
        } catch (e) {}
      }
      var rac = null;
      if (typeof AbortController !== "undefined") {
        rac = new AbortController();
        _mentionAc = rac;
      }
      var ropts = { timeout: 2500 };  /* MENTION_TIMEOUT_V1: ne visi na /repo/files */
      if (rac) ropts.signal = rac.signal;
      fetchJSON("/repo/files?sid=" + encodeURIComponent(rid) + "&q=" + encodeURIComponent(q) + "&limit=50", ropts).then(function (j) {
        if (seq !== _mentionSeq) return;
        if (!j || j.ok === false) {           // no repo root or error -> old behavior
          _repoSearchOk = false;
          filesSearchFallback(q, seq);
          return;
        }
        _repoSearchOk = true;
        var arr = Array.isArray(j.files) ? j.files : [];
        var items = arr.map(function (x) {
          return { path: String((x && (x.path || x.file)) || ""), score: x && x.score };
        }).filter(function (x) { return x.path; }).slice(0, 50);
        _menuIdx = 0;
        renderMention(items, "file");
      }).catch(function (e) {
        if (seq !== _mentionSeq) return;
        _repoSearchOk = false;
        filesSearchFallback(q, seq);  /* MENTION_FALLBACK_ANY_V1: i na timeout/abort predji na /files/search */
      });
    }, 150);
  }
  function updateMentionMenu() {
    var inp = $("input");
    if (!inp) return;
    var v = inp.value || "";
    var pos = inp.selectionStart;
    if (pos === null || pos === undefined) pos = v.length;
    if (v.charAt(0) === "/") {
      ensureSlashCommands();
      var cmds = paletteMatches(v);
      if (cmds.length) { renderMention(cmds, "cmd"); return; }
      hideMenu(); return;
    }
    var head = v.slice(0, pos);
    var m = /(^|[\s(])@([\w./:-]*)$/.exec(head);
    if (m) {
      _mentionStart = pos - m[2].length - 1;
      _mentionEnd = pos;
      _mentionQuery = m[2];
      searchFiles(m[2]);
      return;
    }
    hideMenu();
  }
  function moveMenu(d) {
    if (!_menuItems.length) return;
    _menuIdx = (_menuIdx + d + _menuItems.length) % _menuItems.length;
    var pop = $("mentionPop");
    if (!pop) return;
    var rows = pop.querySelectorAll(".mention-item");
    for (var i = 0; i < rows.length; i++) {
      rows[i].className = "mp-item mention-item" + (i === _menuIdx ? " active" : "");
      rows[i].setAttribute("aria-selected", i === _menuIdx ? "true" : "false");
    }
    var inp = $("input");
    if (inp) inp.setAttribute("aria-activedescendant", "mention-opt-" + _menuIdx);
  }
  function initComposer() {
    var inp = $("input");
    if (!inp) return;
    autoGrow();
    inp.addEventListener("input", function () { autoGrow(); updateMentionMenu(); try { saveInputDraft(getSid()); } catch (eD) {} });
    inp.addEventListener("keydown", function (ev) {
      if (_menuKind) {
        if (ev.key === "ArrowDown") {
          if (_menuItems.length) { ev.preventDefault(); _menuUserNav = true; moveMenu(1); }
          return;
        }
        if (ev.key === "ArrowUp") {
          if (_menuItems.length) { ev.preventDefault(); _menuUserNav = true; moveMenu(-1); }
          return;
        }
        if (ev.key === "Escape") { ev.preventDefault(); hideMenu(); return; }
        /* ENTER_SEND_V1: Enter must NEVER "eat" the message when the menu was not explicitly
           navigated with the arrow keys; Tab still selects completion, click too. */
        if ((ev.key === "Enter" && !ev.shiftKey && _menuUserNav) || ev.key === "Tab") {
          if (_menuItems[_menuIdx]) {
            ev.preventDefault();
            pickMention(_menuItems[_menuIdx]);
            return;
          }
          hideMenu();
        } else if (ev.key === "Enter" && !ev.shiftKey) {
          hideMenu();   /* nastavi na normalan Enter=send ispod */
        }
      }
      /* PROMPT_SHORTCUTS_V1: Enter = posalji, Shift+Enter = novi red (default textarea), Ctrl/Cmd+Enter = posalji. */
      if (ev.key === "Enter" && (ev.ctrlKey || ev.metaKey)) {
        ev.preventDefault();
        send(inp.value); return;        // SEND_QUEUE_V1: busy -> queue, nikad tiho odbijanje
      }
      if (ev.key === "Enter" && !ev.shiftKey && !ev.isComposing) {
        ev.preventDefault();
        send(inp.value);
      }
    });
    var qb = $("queueBtn");
    if (qb) qb.addEventListener("click", function (ev) {
      if (ev && ev.preventDefault) ev.preventDefault();
      var v = ($("input") && $("input").value) || "";
      var qfiles = _attSnapshot(_attFiles().filter(function (f) { return !f.loading; }));
      if (!String(v).trim() && !qfiles.length) {
        try { if (typeof showToast === "function") showToast(_uiLang() === "en" ? "Type a message to queue" : "Upiši poruku za red") ; } catch (eQT) {}
        return;
      }
      enqueueSend(v, null, qfiles);
      try { $("input").focus(); } catch (eQF) {}
    });
    var sb = $("slashBtn");
    if (sb) sb.addEventListener("click", function () {
      if (inp.value.charAt(0) !== "/") inp.value = "/" + inp.value;
      inp.focus(); autoGrow();
      try { loadSlashCommands().catch(function () {}); } catch (e) {}
      updateMentionMenu();
    });
    if (token()) { try { loadSlashCommands().catch(function () {}); } catch (e) {} }
    if (IMAGE_SUPPORTED) {
      var ab = $("attachBtn");
      if (ab) ab.hidden = false;
    }
  }

  /* ---- attachments frontend ---- */
  function renderAttachments() {
    var box = $("attachments");
    if (!box) return;
    box.textContent = "";
    var _list = _attFiles();
    if (_list.length === 0) {
      box.hidden = true;
      return;
    }
    box.hidden = false;
    _list.forEach(function (f, idx) {
      var chip = el("div", "attachment-chip" + (f.loading ? " loading" : ""));
      if (f.is_image && f.local_url) {
        var img = el("img");
        img.src = f.local_url;
        chip.appendChild(img);
      } else {
        var icon = el("span", "", f.is_audio ? "♪" : "▤");
        chip.appendChild(icon);
      }
      var _imgNo = 0;
      if (f.is_image) {
        var _allIm = _list.filter(function (x) { return x && x.is_image; });
        _imgNo = _allIm.indexOf(f) + 1;
      }
      var name = el("span", "", f.is_image ? ("[Image #" + _imgNo + "] " + f.filename) : f.filename);
      chip.appendChild(name);
      var rm = el("span", "remove-btn", "×");
      try { rm.setAttribute("role", "button"); rm.setAttribute("tabindex", "0"); rm.setAttribute("aria-label", "Remove attachment"); } catch (eARM) {}
      rm.addEventListener("keydown", function (ev) {
        if (ev && (ev.key === "Enter" || ev.key === " ")) { ev.preventDefault(); rm.click(); }
      });
      rm.addEventListener("click", function () {
        var _ar = _attFiles();
        var _ri = _ar.indexOf(f);
        if (_ri !== -1) {
        try { if (f.local_url) URL.revokeObjectURL(f.local_url); } catch (eRv0) {}
        _ar.splice(_ri, 1);
      }
        renderAttachments();
      });
      chip.appendChild(rm);
      box.appendChild(chip);
    });
  }

  function uploadFile(file) {
    var _upSid = getSid();
    var item = { filename: file.name, loading: true, is_image: file.type.startsWith("image/"), is_audio: file.type.startsWith("audio/") };
    if (item.is_image) {
      try { item.local_url = URL.createObjectURL(file); } catch (e) {}
    }
    _attFiles(_upSid).push(item);
    renderAttachments();
    var fd = new FormData();
    fd.append("sid", _upSid);
    fd.append("file", file);
    return fetch("/session/upload", {
      method: "POST",
      headers: headers({}),
      body: fd
    }).then(function (res) {
      if (!res.ok) {
        return res.json().catch(function () { return {}; }).then(function (_je) {
          throw new Error((_je && _je.err) || ("HTTP " + res.status));
        });
      }
      return res.json();
    }).then(function (j) {
      if (j && j.ok) {
        item.loading = false;
        item.filename = j.filename;
        item.path = j.path || "";                /* MULTIMODAL_INLINE_V1: path for /chat images[] */
        item.is_image = !!j.is_image;
        item.is_audio = !!j.is_audio;
        item.mime = j.mime || "";
        renderAttachments();
      } else {
        throw new Error((j && j.err) || "fail");
      }
    }).catch(function (e) {
      var _al = _attFiles(_upSid);
      var idx = _al.indexOf(item);
      if (idx !== -1) {
        try { if (item.local_url) URL.revokeObjectURL(item.local_url); } catch (eRv1) {}
        _al.splice(idx, 1);
      }
      renderAttachments();
      try { if (typeof showToast === "function") showToast((_uiLang() === "en" ? "File import error: " : "Greška pri uvozu fajla: ") + (e && e.message ? e.message : "error"), { ms: 3500 }); else alert("File import error: " + e.message); } catch (eUF) {}
    });
  }

  /* VOICE_UI_V1 (2026-11-23): mikrofon -> /stt, TTS odgovor -> /tts */
  var _micRec = null, _micChunks = [], _micStream = null, _voiceAudio = null;
  var _micVadIv = null, _micVadActx = null, _micDiscard = false, _micStarting = false;
  var _pageUnloading = false;  /* QUEUE_UNLOAD_GUARD_V1: never auto-flush queue while reloading/closing */
  var VOICE_KEY = "gama_voice_out";
  function voiceOutOn() { try { return localStorage.getItem(VOICE_KEY) === "1"; } catch (e) { return false; } }
  function setVoiceOut(on) {
    try { localStorage.setItem(VOICE_KEY, on ? "1" : "0"); } catch (e) {}
    var b = $("voiceBtn"); if (b) { b.setAttribute("aria-pressed", on ? "true" : "false"); b.classList.toggle("on", !!on); }
    try { _syncComposerMenuState(); } catch (eVS) {}
  }
  var _ttsGen = 0;
  function stopVoiceAudio() {
    _ttsGen++;  /* TTS_CANCEL_QUEUE_V1: stop queued sentences too */
    try {
      if (_voiceAudio) {
        if (_voiceAudio.src && _voiceAudio.src.indexOf("blob:") === 0) URL.revokeObjectURL(_voiceAudio.src);
        _voiceAudio.pause(); _voiceAudio = null;
      }
    } catch (e) {}
  }
  function _splitSentences(t) {
    var out = [], cur = "";
    String(t || "").replace(/([.!?])\s+/g, "$1\n").split("\n").forEach(function (part) {
      if ((cur + " " + part).trim().length > 220 && cur) { out.push(cur.trim()); cur = part; }
      else { cur = (cur ? cur + " " : "") + part; }
    });
    if (cur.trim()) out.push(cur.trim());
    return out.slice(0, 6);
  }
  function _ttsBlob(text) {
    return fetchJSON("/tts", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ text: text }), timeout: 60000 })
      .then(function (r) {
        var u = r && (r.url || ("/download?path=" + encodeURIComponent(r.path || "")));
        return fetch(u, { headers: headers({}) });
      }).then(function (res) { if (!res.ok) throw new Error("tts " + res.status); return res.blob(); });
  }
  /* STREAM_TTS_V1: TTS po recenici — prvi zvuk brzo, ostatak se nadovezuje. */
  function speakAnswer(text) {
    try {
      if (!voiceOutOn() || !text) return;
      var clean = String(text).replace(/\[FILE:[^\]]*\]/gi, "").replace(/[#*_`>]/g, "").trim().slice(0, 1500);
      if (!clean) return;
      stopVoiceAudio();
      var parts = _splitSentences(clean);
      if (!parts.length) return;
      var i = 0, gen = _ttsGen;
      function playNext() {
        if (i >= parts.length || gen !== _ttsGen) return;
        var piece = parts[i++];
        if (!voiceOutOn()) return;
        _ttsBlob(piece).then(function (blob) {
          if (!voiceOutOn() || gen !== _ttsGen) return;
          var _url = URL.createObjectURL(blob);
          var a = new Audio(_url);
          _voiceAudio = a;
          function _done() { try { URL.revokeObjectURL(_url); } catch (eU) {} if (_voiceAudio === a) _voiceAudio = null; if (gen === _ttsGen) playNext(); }
          a.onended = _done;
          a.onerror = _done;
          a.play().catch(_done);
        }).catch(function () { if (gen === _ttsGen) playNext(); });
      }
      playNext();
    } catch (e) {}
  }
  /* LIVE_MODE_V1 (2026-11-23): stalni mikrofon + VAD; govor prekida TTS (barge-in) i salje poruku */
  var _micLive = { on: false, stream: null, actx: null, an: null, rec: null, chunks: [], spoke: false, quiet: 0, iv: null, sentAt: 0 };
  function micLiveStop() {
    _micLive.on = false;
    try { if (_micLive.iv) clearInterval(_micLive.iv); } catch (e) {}
    try { if (_micLive.rec && _micLive.rec.state === "recording") _micLive.rec.stop(); } catch (e) {}
    try { if (_micLive.stream) _micLive.stream.getTracks().forEach(function (t) { t.stop(); }); } catch (e) {}
    try { if (_micLive.actx) _micLive.actx.close(); } catch (e) {}
    _micLive.stream = null; _micLive.actx = null; _micLive.an = null; _micLive.rec = null;
    _micLive.spoke = false; _micLive.quiet = 0;
    var b = $("liveBtn"); if (b) { b.setAttribute("aria-pressed", "false"); b.classList.remove("on"); }
    try { _syncComposerMenuState(); } catch (eLSM) {}
  }
  function _liveSendText(txt) {
    if (!txt || !String(txt).trim()) return;
    var ta = $("input") || document.querySelector("textarea");
    if (!ta) return;
    var _kept = String(ta.value || "");
    if (_kept.trim()) { try { saveInputDraft(getSid()); } catch (eLD0) {} }  /* LIVE_KEEP_DRAFT_V1 */
    ta.value = String(txt).trim();
    ta.dispatchEvent(new Event("input"));
    var f = $("sendForm");
    if (f && f.requestSubmit) f.requestSubmit();
    if (_kept.trim()) {
      setTimeout(function () {
        try { if (ta && !String(ta.value || "").trim()) { ta.value = _kept; ta.dispatchEvent(new Event("input")); } } catch (eLD1) {}
      }, 350);
    }
  }
  function _liveStartRec() {
    if (!_micLive.on || !_micLive.stream || (_micLive.rec && _micLive.rec.state === "recording")) return;
    try {
      var mime = (window.MediaRecorder && MediaRecorder.isTypeSupported && MediaRecorder.isTypeSupported("audio/webm;codecs=opus")) ? "audio/webm;codecs=opus" : "";
      _micLive.chunks = [];
      _micLive.rec = mime ? new MediaRecorder(_micLive.stream, { mimeType: mime }) : new MediaRecorder(_micLive.stream);
      _micLive.rec.ondataavailable = function (e) { if (e.data && e.data.size) _micLive.chunks.push(e.data); };
      _micLive.rec.onstop = function () {
        if (!_micLive.on) { _micLive.chunks = []; return; }  /* LIVE_STOP_DISCARD_V1 */
        var blob = new Blob(_micLive.chunks, { type: "audio/webm" });
        if (!blob.size || (Date.now() - (_micLive.sentAt || 0) < 1200)) return;
        _micLive.sentAt = Date.now();
        var fd = new FormData(); fd.append("file", blob, "live.webm");
        fetch("/stt", { method: "POST", headers: headers({}), body: fd })
          .then(function (r) { return r.json(); })
          .then(function (j) { if (j && j.ok && j.text) _liveSendText(j.text); })
          .catch(function () {});
      };
      _micLive.rec.start();
      var _lt0 = Date.now();
      setTimeout(function () {
        try {
          if (_micLive.rec && _micLive.rec.state === "recording" && (Date.now() - _lt0) >= 15000) {
            _micLive.spoke = false; _micLive.quiet = 0;  /* LIVE_TAIL_CHUNK_V1: continue utterance in next chunk */
            _micLive.rec.stop();
          }
        } catch (e) {}
      }, 15100);
    } catch (e) {}
  }
  function liveStart() {
    if (document.hidden) { try { if (typeof showToast === "function") showToast("Live conversation requires a visible tab"); } catch (eLH) {} return; }
    if (_micLive.on) {
      micLiveStop();
      try { if (typeof showToast === "function") showToast(_uiLang() === "en" ? "Live conversation OFF" : "Live razgovor ISKLJUČEN"); } catch (eLS0b) {}
      return;
    }
    if (!navigator.mediaDevices || !window.MediaRecorder) {
      try { if (typeof showToast === "function") showToast(_uiLang() === "en" ? "Microphone needs HTTPS/localhost and permission" : "Mikrofon nije dostupan (potreban HTTPS i dozvola)"); } catch (eLS0) {}
      return;
    }
    /* mutual exclusion: stop single recording before live mode */
    try { if (_micRec && _micRec.state === "recording") micRecordStop(true); } catch (eLS0c) {}
    if (_micLive.starting) return;
    _micLive.starting = true;
    navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } }).then(function (stream) {
      if (document.hidden) { stream.getTracks().forEach(function (t) { t.stop(); }); _micStarting = false; _micLive.starting = false; return; }
      _micLive.starting = false;
      if (_micLive.on || (_micRec && _micRec.state === "recording")) { try { stream.getTracks().forEach(function (t) { t.stop(); }); } catch (eLS0d) {} return; }
      _micLive.on = true; _micLive.stream = stream;
      var b = $("liveBtn"); if (b) { b.setAttribute("aria-pressed", "true"); b.classList.add("on"); }
      var AC = window.AudioContext || window.webkitAudioContext;
      _micLive.actx = new AC();
      try { if (_micLive.actx && _micLive.actx.resume) _micLive.actx.resume(); } catch (eLS0e) {}
      var src = _micLive.actx.createMediaStreamSource(stream);
      _micLive.an = _micLive.actx.createAnalyser(); _micLive.an.fftSize = 1024; src.connect(_micLive.an);
      var buf = new Uint8Array(_micLive.an.fftSize);
      try { _syncComposerMenuState(); } catch (eLS1) {}
      try { if (typeof showToast === "function") showToast(_uiLang() === "en" ? "Live conversation ON — click Stop live to end" : "Live razgovor UKLJUČEN — klikni Stop live za kraj"); } catch (eLS1b) {}
      _micLive.iv = setInterval(function () {
        if (!_micLive.on) return;
        try {
          _micLive.an.getByteTimeDomainData(buf);
          var sum = 0;
          for (var k = 0; k < buf.length; k++) { var v = (buf[k] - 128) / 128; sum += v * v; }
          var rms = Math.sqrt(sum / buf.length);
          if (rms > 0.035) {
            if (!_micLive.spoke) { _micLive.spoke = true; stopVoiceAudio(); _liveStartRec(); }
            _micLive.quiet = 0;
          } else if (_micLive.spoke) {
            _micLive.quiet += 100;
            if (_micLive.quiet >= 900) {
              _micLive.spoke = false; _micLive.quiet = 0;
              try { if (_micLive.rec && _micLive.rec.state === "recording") _micLive.rec.stop(); } catch (e) {}
            }
          }
        } catch (eLSloop) {}
      }, 100);
    }).catch(function (eLSerr) {
      _micLive.starting = false;
      _micLive.on = false;
      try { if (typeof showToast === "function") showToast((_uiLang() === "en" ? "Microphone not allowed: " : "Mikrofon nije dozvoljen: ") + ((eLSerr && eLSerr.message) || "error")); } catch (eLSerr2) {}
      try { _syncComposerMenuState(); } catch (eLSerr3) {}
    });
  }

  function _stopMicTracks() {
    try { if (_micStream) _micStream.getTracks().forEach(function (t) { t.stop(); }); } catch (e) {}
    _micStream = null;
  }
  function _clearMicVad() {
    try { if (_micVadIv) clearInterval(_micVadIv); } catch (e) {}
    _micVadIv = null;
    try { if (_micVadActx) _micVadActx.close(); } catch (e) {}
    _micVadActx = null;
  }
  function micRecordStop(discard) {
    var was = !!(_micRec && _micRec.state === "recording");
    if (discard) _micDiscard = true;
    try { if (was) _micRec.stop(); } catch (e) {}
    if (!was) { _micDiscard = false; _stopMicTracks(); _micRec = null; }
    _clearMicVad();
    var mb = $("micBtn"); if (mb) mb.classList.remove("rec");
    if (discard) liveStatus("", {});
    try { _syncComposerMenuState(); } catch (eMRS) {}
  }
  function micRecordStart() {
    if (document.hidden) { try { if (typeof showToast === "function") showToast("Microphone requires a visible tab"); } catch (eMH) {} return; }
    if (_micRec && _micRec.state === "recording") { micRecordStop(); return; }
    if (_micStarting) return;
    if (_micLive.on) { try { micLiveStop(); } catch (eMR0) {} }
    if (!navigator.mediaDevices || !window.MediaRecorder) {
      try { if (typeof showToast === "function") showToast(_uiLang() === "en" ? "Microphone needs HTTPS/localhost and permission" : "Mikrofon nije dostupan (potreban HTTPS i dozvola)"); } catch (eMR1) {}
      return;
    }
    stopVoiceAudio();
    var mb = $("micBtn");
    _micDiscard = false;
    liveStatus(_uiLang() === "en" ? "requesting microphone…" : "tražim mikrofon…", {});
    _micStarting = true;
    navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } }).then(function (stream) {
      if (document.hidden) { stream.getTracks().forEach(function (t) { t.stop(); }); _micStarting = false; _micLive.starting = false; return; }
      _micStarting = false;
      if (_micRec && _micRec.state === "recording") { try { stream.getTracks().forEach(function (t) { t.stop(); }); } catch (eMRdup) {} return; }
      _micStream = stream; _micChunks = [];
      var mime = (window.MediaRecorder && MediaRecorder.isTypeSupported && MediaRecorder.isTypeSupported("audio/webm;codecs=opus")) ? "audio/webm;codecs=opus" : "";
      _micRec = mime ? new MediaRecorder(stream, { mimeType: mime }) : new MediaRecorder(stream);
      _micRec.ondataavailable = function (e) { if (e.data && e.data.size) _micChunks.push(e.data); };
      _micRec.onstop = function () {
        _clearMicVad();
        _stopMicTracks();
        _micRec = null;
        if (mb) mb.classList.remove("rec");
        try { _syncComposerMenuState(); } catch (eMRS2) {}
        if (_micDiscard) { _micDiscard = false; liveStatus("", {}); return; }
        var blob = new Blob(_micChunks, { type: "audio/webm" });
        if (!blob.size) { liveStatus("", {}); try { if (typeof showToast === "function") showToast(_uiLang() === "en" ? "Empty recording" : "Prazan snimak"); } catch (eMR3) {} return; }
        var fd = new FormData();
        fd.append("file", blob, "mic.webm");
        liveStatus(_uiLang() === "en" ? "transcribing voice…" : "prepisujem glas…", {});
        fetch("/stt", { method: "POST", headers: headers({}), body: fd })
          .then(function (r) { return r.json(); })
          .then(function (j) {
            liveStatus("", {});
            if (j && j.ok && j.text) {
              var ta = $("input") || document.querySelector("textarea");
              if (ta) { ta.value = (ta.value ? ta.value + " " : "") + j.text; ta.focus(); ta.dispatchEvent(new Event("input")); }
            } else if (typeof showToast === "function") { showToast((j && j.err && j.err.indexOf("8079") < 0) ? ("STT: " + String(j.err).slice(0, 80)) : (_uiLang() === "en" ? "Voice not recognized" : "Glas nije prepoznat")); }
          }).catch(function (eSTT) {
            liveStatus("", {});
            try { if (typeof showToast === "function") showToast((_uiLang() === "en" ? "Voice recognition unavailable" : "Prepoznavanje glasa nije dostupno") + (eSTT && eSTT.message ? ": " + eSTT.message : "")); } catch (eSTT2) {}
          });
      };
      _micRec.start();
      if (mb) mb.classList.add("rec");
      liveStatus(_uiLang() === "en" ? "Recording… click Stop recording to finish" : "Snimam… klikni Zaustavi snimanje za kraj", {});
      try { _syncComposerMenuState(); } catch (eMRS3) {}
      // VAD auto-stop: 1.2s silence after speech, max 60s; manual Stop chip/menu always works
      try {
        var AC = window.AudioContext || window.webkitAudioContext;
        if (AC) {
          var actx = new AC();
          _micVadActx = actx;
          try { if (actx.resume) actx.resume(); } catch (eMRr) {}
          var src = actx.createMediaStreamSource(stream);
          var an = actx.createAnalyser();
          an.fftSize = 1024;
          src.connect(an);
          var buf = new Uint8Array(an.fftSize);
          var spoke = false, quietMs = 0, t0 = Date.now();
          _micVadIv = setInterval(function () {
            if (!_micRec || _micRec.state !== "recording") { _clearMicVad(); return; }
            try {
              an.getByteTimeDomainData(buf);
              var sum = 0;
              for (var k = 0; k < buf.length; k++) { var v = (buf[k] - 128) / 128; sum += v * v; }
              var rms = Math.sqrt(sum / buf.length);
              if (rms > 0.035) { spoke = true; quietMs = 0; }
              else if (spoke) { quietMs += 100; }
              if ((spoke && quietMs >= 1200) || (Date.now() - t0 > 60000)) {
                micRecordStop();
              }
            } catch (eV) { _clearMicVad(); }
          }, 100);
        }
      } catch (eMRv) {}
    }).catch(function (eMRerr) {
      _micStarting = false;
      liveStatus("", {});
      try { if (typeof showToast === "function") showToast((_uiLang() === "en" ? "Microphone not allowed: " : "Mikrofon nije dozvoljen: ") + ((eMRerr && eMRerr.message) || "error")); } catch (eMRerr2) {}
      try { _syncComposerMenuState(); } catch (eMRerr3) {}
    });
  }
  function _ensureMicStateChip() {
    var chip = $("micStateChip");
    if (chip) return chip;
    var row = document.querySelector(".composer-row");
    if (!row) return null;
    chip = el("button", "chip voice-stop-chip", "");
    chip.id = "micStateChip"; chip.type = "button"; chip.hidden = true;
    chip.style.cssText = "display:none;background:var(--err,#e5484d);color:#fff;border-color:transparent;font-weight:600;";
    chip.addEventListener("click", function (ev) {
      if (ev) { ev.preventDefault(); ev.stopPropagation(); }
      try { if (_micRec && _micRec.state === "recording") micRecordStop(); else if (_micLive.on) micLiveStop(); } catch (eMSC) {}
    });
    var more = $("composerMoreBtn");
    if (more && more.parentNode === row) row.insertBefore(chip, more); else row.appendChild(chip);
    return chip;
  }
  function initVoiceButtons() {
    _ensureMicStateChip();
    var vb = $("voiceBtn");
    if (vb) {
      setVoiceOut(voiceOutOn());
      vb.addEventListener("click", function () {
        var on = !voiceOutOn();
        setVoiceOut(on);
        if (!on) stopVoiceAudio();
        try { showToast(on ? "Voice reply ON" : "Voice reply OFF"); } catch (eVT0) {}
      });
    }
    var lb = $("liveBtn");
    if (lb) { lb.addEventListener("click", liveStart); }
    var mb = $("micBtn");
    if (mb) {
      if (!navigator.mediaDevices || !window.MediaRecorder) { mb.hidden = true; }
      else { mb.addEventListener("click", micRecordStart); }
    }
    try { _syncComposerMenuState(); } catch (eIV0) {}
    /* Never leave microphone/live capture running when the app/tab is hidden or closed. */
    document.addEventListener("visibilitychange", function () {
      if (document.hidden) {
        try { if (_micRec && _micRec.state === "recording") micRecordStop(); } catch (eVC1) {}
        try { if (_micLive.on) micLiveStop(); } catch (eVC2) {}
      }
    });
    window.addEventListener("pagehide", function () {
      _pageUnloading = true;
      try { if (_micRec && _micRec.state === "recording") micRecordStop(true); } catch (ePH1) {}
      try { if (_micLive.on) micLiveStop(); } catch (ePH2) {}
    });
    window.addEventListener("beforeunload", function () {
      _pageUnloading = true;
      try { if (_micRec && _micRec.state === "recording") micRecordStop(true); } catch (eBU1) {}
      try { if (_micLive.on) micLiveStop(); } catch (eBU2) {}
    });
    window.addEventListener("pageshow", function () { _pageUnloading = false; });
  }

  var _cameraBound = false;
  function initCameraInput() {
    if (_cameraBound) return;
    var ci = $("cameraInput");
    if (!ci) return;
    _cameraBound = true;
    ci.addEventListener("change", function () {
      if (ci.files && ci.files.length) {
        Array.prototype.forEach.call(ci.files, function (f) { try { uploadFile(f); } catch (eUFc) {} });
        ci.value = "";
      }
    });
  }
  function _b64uToU8(s) {
    var pad = "=".repeat((4 - (s.length % 4)) % 4);
    var b = atob((s + pad).replace(/-/g, "+").replace(/_/g, "/"));
    var u = new Uint8Array(b.length);
    for (var i = 0; i < b.length; i++) u[i] = b.charCodeAt(i);
    return u;
  }
  function enableWebPush() {
    try {
      if (!("serviceWorker" in navigator) || !("PushManager" in window) || typeof Notification === "undefined") {
        if (typeof showToast === "function") showToast("Web Push is not supported in this browser");
        return;
      }
      if (!window.isSecureContext) {
        if (typeof showToast === "function") showToast("Web Push requires HTTPS (PWA installed over HTTPS)");
        return;
      }
      var _permP = (Notification.permission === "granted") ? Promise.resolve("granted") : Notification.requestPermission();
      Promise.resolve(_permP).then(function (perm) {
        if (perm !== "granted") throw new Error("notification permission denied");
        return fetchJSON("/push/vapid", { timeout: 10000 }).then(function (j) {
          if (!j || !j.ok || !j.key) throw new Error((j && j.err) || "VAPID key unavailable");
          return navigator.serviceWorker.ready.then(function (reg) {
            return reg.pushManager.getSubscription().then(function (sub) {
              if (sub) { try { return sub.unsubscribe().then(function () { return null; }); } catch (e) { return sub; } }
              return null;
            }).then(function () {
              return reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: _b64uToU8(j.key) });
            });
          });
        }).then(function (sub) {
          var sj = sub && sub.toJSON ? sub.toJSON() : { endpoint: sub && sub.endpoint, keys: {} };
          if (!sj.keys || !sj.keys.p256dh) sj.keys = { p256dh: (sub && sub.getKey ? "" : ""), auth: "" };
          return fetchJSON("/push/subscribe", { method: "POST", headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ subscription: sj }), timeout: 15000 });
        }).then(function (r) {
          if (r && r.ok) {
            if (typeof showToast === "function") showToast("Background notifications enabled (" + (r.count || 1) + " device)");
            try { appendMsg("bot", el("div", "bubble muted", "Background notifications enabled (Web Push / VAPID) — answers, background jobs, subagents and approvals arrive even when the app is closed.")); } catch (ePushM) {}
          } else {
            if (typeof showToast === "function") showToast("Push setup failed: " + ((r && r.err) || "error"));
          }
        });
      }).catch(function (e) {
        if (typeof showToast === "function") showToast("Push setup failed: " + ((e && e.message) || e));
      });
    } catch (e0) {
      if (typeof showToast === "function") showToast("Push setup failed: " + ((e0 && e0.message) || e0));
    }
  }
  var _sharedConsumed = false;
  function _consumeSharedTarget() {
    try {
      if (!("caches" in window)) return;
      caches.open("gamacode-share-v1").then(function (cache) {
        return cache.match("/__meta").then(function (resp) {
          if (!resp) return null;
          return resp.json().then(function (meta) { return { cache: cache, meta: meta || {} }; });
        });
      }).then(function (ctx) {
        if (!ctx) return;
        var meta = ctx.meta || {}, cache = ctx.cache;
        var txt = [meta.title, meta.text, meta.url].map(function (x) { return String(x || "").trim(); }).filter(Boolean).join("\n").trim();
        if (txt) {
          var inp = $("input");
          if (inp) {
            inp.value = (inp.value ? inp.value + "\n" : "") + txt;
            try { inp.dispatchEvent(new Event("input")); autoGrow(); } catch (eSI) {}
          }
        }
        var files = Array.isArray(meta.files) ? meta.files : [];
        var chain = Promise.resolve();
        files.forEach(function (fi, idx) {
          chain = chain.then(function () {
            return cache.match("/file/" + idx).then(function (fr) {
              if (!fr) return;
              return fr.blob().then(function (blob) {
                var nm = String((fi && fi.name) || "shared.bin");
                var fl;
                try { fl = new File([blob], nm, { type: (fi && fi.type) || blob.type || "application/octet-stream" }); }
                catch (eF1) { fl = new File([blob], nm); }
                try { uploadFile(fl); } catch (eUF2) {}
              });
            });
          });
        });
        chain.then(function () {
          try { cache.delete("/__meta"); files.forEach(function (_, i) { try { cache.delete("/file/" + i); } catch (eD) {} }); } catch (eC) {}
          try { var u = new URL(location.href); if (u.searchParams.get("shared") === "1") { u.searchParams.delete("shared"); history.replaceState(null, "", u.pathname + (u.search || "") + u.hash); } } catch (eU) {}
          if (txt && !files.length && typeof showToast === "function") showToast("Shared text added to composer");
          if (files.length && typeof showToast === "function") showToast("Shared " + files.length + " file(s) attached");
        });
      }).catch(function () {});
    } catch (eSC0) {}
  }
  function initAttachments() {
    try { initCameraInput(); } catch (eCam1) {}
    var btn = $("attachBtn");
    var inp = $("fileInput");
    if (btn && inp) {
      btn.addEventListener("click", function () { inp.click(); });
      inp.addEventListener("change", function () {
        if (inp.files && inp.files.length) {
          Array.prototype.forEach.call(inp.files, function (f) { try { uploadFile(f); } catch (eUF0) {} });
          inp.value = "";
        }
      });
    }
    var form = $("sendForm");
    if (form) {
      form.addEventListener("dragover", function (ev) {
        ev.preventDefault();
        form.classList.add("drag-hover");
      });
      form.addEventListener("dragleave", function () {
        form.classList.remove("drag-hover");
      });
      window.addEventListener("dragover", function (ev) {
        if (ev.dataTransfer && Array.prototype.indexOf.call(ev.dataTransfer.types || [], "Files") !== -1) ev.preventDefault();
      });
      window.addEventListener("drop", function (ev) {
        form.classList.remove("drag-hover");
        if (ev.dataTransfer && ev.dataTransfer.files && ev.dataTransfer.files.length) {
          ev.preventDefault();  /* DROP_FILES_ONLY_V1: allow text drop into textarea */
          Array.prototype.forEach.call(ev.dataTransfer.files, function (f) { try { uploadFile(f); } catch (eUF1) {} });
        }
      });
    }
    var ta = $("input");
    if (ta) {
      ta.addEventListener("paste", function (ev) {
        try {
          var items = (ev.clipboardData && ev.clipboardData.items) || [];
          var gotFile = false;
          for (var i = 0; i < items.length; i++) {
            if (items[i].kind === "file" && items[i].type && items[i].type.indexOf("image/") === 0) {
              var f = items[i].getAsFile();
              if (!f) continue;
              gotFile = true;
              var ext = (String(f.type).split("/")[1] || "png").replace(/\+.*$/, "").replace(/[^a-z0-9]/gi, "") || "png";
              try { f = new File([f], "paste-" + Date.now() + "." + ext, { type: f.type }); } catch (ePF) {}
              uploadFile(f);
            }
          }
          if (gotFile) ev.preventDefault();
        } catch (ePST) {}
      });
    }
  }

  /* ---- MODEL_PICKER_V2 (2026-11-15): search, recommended, recent, groups ---- */
  var MODEL_LAST_KEY = "gama_last_model";
  var EFFORT_KEY = "gama_reasoning_effort";
  function reasoningEffort() {
    try {
      var v = String(localStorage.getItem(EFFORT_KEY) || "auto").toLowerCase();
      return (v === "low" || v === "medium" || v === "high" || v === "xhigh" || v === "max") ? v : "auto";
    } catch (e) { return "auto"; }
  }
  function setReasoningEffort(v) {
    try {
      var e = String(v || "auto").toLowerCase();
      if (e !== "low" && e !== "medium" && e !== "high" && e !== "xhigh" && e !== "max") e = "auto";
      if (e === "auto") localStorage.removeItem(EFFORT_KEY); else localStorage.setItem(EFFORT_KEY, e);
    } catch (e2) {}
    syncModelPillLabel();
  }
  var MODEL_RECENT_KEY = "gama_recent_models";
  var MODEL_RECENT_MAX = 5;
  var MODEL_PINNED_LABELS = { "deepseek-chat": "DeepSeek V4.1 Chat", "deepseek-flash": "DeepSeek V4.1 Flash", "deepseek-v4-pro": "DeepSeek V4 Pro" };
  /* MODEL_PICKER_POLISH_V2: provider identity (label, color, short badge) for a refined model picker. */
  var MODEL_PROVIDER_META = {
    deepseek: { label: "DeepSeek", color: "#4d6bfe", short: "DS" },
    openai: { label: "OpenAI", color: "#10a37f", short: "OA" },
    anthropic: { label: "Anthropic", color: "#d97757", short: "AN" },
    claude: { label: "Anthropic", color: "#d97757", short: "AN" },
    google: { label: "Google Gemini", color: "#4285f4", short: "GG" },
    gemini: { label: "Google Gemini", color: "#4285f4", short: "GG" },
    openrouter: { label: "OpenRouter", color: "#8b5cf6", short: "OR" },
    groq: { label: "Groq", color: "#f55036", short: "GQ" },
    mistral: { label: "Mistral", color: "#ff7000", short: "MI" },
    xai: { label: "xAI", color: "#8b949e", short: "xA" },
    ollama: { label: "Ollama", color: "#94a3b8", short: "OL" },
    together: { label: "Together AI", color: "#0ea5e9", short: "TA" },
    deepinfra: { label: "DeepInfra", color: "#22c55e", short: "DI" },
    fireworks: { label: "Fireworks AI", color: "#f97316", short: "FW" },
    cerebras: { label: "Cerebras", color: "#eab308", short: "CB" },
    perplexity: { label: "Perplexity", color: "#14b8a6", short: "PX" },
    moonshot: { label: "Moonshot / Kimi", color: "#a855f7", short: "KM" },
    qwen: { label: "Qwen", color: "#6366f1", short: "QW" },
    zai: { label: "Z.AI", color: "#ec4899", short: "ZA" },
    opencode_zen: { label: "OpenCode Zen", color: "#64748b", short: "OC" },
    opencode: { label: "OpenCode", color: "#64748b", short: "OC" },
    vertex: { label: "Vertex AI", color: "#4285f4", short: "VX" },
    configured: { label: "Configured", color: "#64748b", short: "CF" },
    auto: { label: "Auto", color: "#64748b", short: "AU" },
    automatski: { label: "Auto", color: "#64748b", short: "AU" },
    other: { label: "Other", color: "#64748b", short: "•" }
  };
  var MODEL_PROVIDER_PALETTE = ["#4d6bfe", "#10a37f", "#d97757", "#4285f4", "#8b5cf6", "#f97316", "#ec4899", "#14b8a6", "#eab308", "#22c55e"];
  function modelProviderSlug(name) {
    var s = String(name || "").trim().toLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^_+|_+$/g, "");
    if (!s) return "other";
    if (s.indexOf("deepseek") >= 0) return "deepseek";
    if (s.indexOf("openrouter") >= 0) return "openrouter";
    if (s.indexOf("openai") >= 0) return "openai";
    if (s.indexOf("anthropic") >= 0 || s.indexOf("claude") >= 0) return "anthropic";
    if (s.indexOf("gemini") >= 0 || s.indexOf("google") >= 0) return "google";
    if (s.indexOf("ollama") >= 0) return "ollama";
    return s;
  }
  function modelProviderMeta(name) {
    var slug = modelProviderSlug(name);
    var m = MODEL_PROVIDER_META[slug];
    if (m) return { slug: slug, label: m.label, color: m.color, short: m.short };
    var raw = String(name || "Other").trim() || "Other";
    var h = 0;
    for (var i = 0; i < raw.length; i++) h = (h * 31 + raw.charCodeAt(i)) >>> 0;
    var label = raw.charAt(0).toUpperCase() + raw.slice(1);
    var parts = label.split(/[\s_-]+/).filter(Boolean);
    var short = parts.length > 1 ? (parts[0].charAt(0) + parts[1].charAt(0)).toUpperCase() : label.slice(0, 2).toUpperCase();
    return { slug: slug, label: label, color: MODEL_PROVIDER_PALETTE[h % MODEL_PROVIDER_PALETTE.length], short: short || "•" };
  }
  var _modelIdx = -1;
  var _modelShowAll = false;  // MODEL_MENU_PAGE_V1
  var _modelRowSeq = 0;

  function modelSelectedLabel() {
    var sel = $("model");
    if (!sel) return "auto";
    if (!sel.options || !sel.options.length) return _uiT("no models", "nema modela");
    var val = String(sel.value || "").trim();
    var override = MODEL_PINNED_LABELS[val];
    if (override) return override;
    if (!val || val === "auto") return "auto";
    var o = sel.options[sel.selectedIndex];
    var txt = o && o.textContent ? String(o.textContent).trim() : "";
    /* MODEL_PILL_SHORT_V1: strip metadata (ctx/reasoning) and the leading dot from the pill */
    if (txt) {
      txt = txt.split(" · ")[0].replace(/^[●○◌✦✔✖\s]+/, "").trim();
      if (txt) return txt;
    }
    return val.split("/").pop().slice(0, 28) || "auto";
  }
  function syncModelPillLabel() {
    var _l = modelSelectedLabel();
    var _ef = reasoningEffort();
    var _rec = modelById(modelValue());
    var _supports = !_rec || _rec.reasoning || _rec.reasoning_effort || _rec.supports_reasoning ||
                    (_rec.reasoningLevels && _rec.reasoningLevels.length);
    if (_ef !== "auto" && _supports) _l += " · " + _ef;
    var lab = $("modelPillLabel");
    if (lab) lab.textContent = _l;
    var _prov = "";
    try {
      var _sel = $("model");
      var _val = String((_sel && _sel.value) || "");
      if (_rec && _rec.provider) _prov = String(_rec.provider);
      else if (_val && _val !== "auto" && _sel && _sel.options && _sel.selectedIndex >= 0) {
        var _o = _sel.options[_sel.selectedIndex];
        var _p = _o && _o.parentNode;
        if (_p && _p.tagName && _p.tagName.toUpperCase() === "OPTGROUP" && _p.label) _prov = String(_p.label);
      }
    } catch (ePv0) {}
    var _pmeta = modelProviderMeta(_prov || "auto");
    var _provNice = (_prov && _prov !== "auto" && _prov !== "automatski") ? _pmeta.label : "";
    var pv = $("modelPillProv");
    if (pv) pv.textContent = _provNice;
    var pill = $("modelPill");
    if (pill) {
      try {
        pill.setAttribute("data-provider", _pmeta.slug);
        pill.style.setProperty("--prov-color", _pmeta.color);
        var _hst = _rec ? healthState(_rec) : undefined;
        if (_hst) pill.setAttribute("data-health", _hst); else pill.removeAttribute("data-health");
      } catch (ePvS) {}
      var _pd = $("modelPillDot");
      if (_pd) {
        try { _pd.style.background = _pmeta.color; } catch (ePvD) {}
        _pd.hidden = !_provNice;
      }
      var _tip = _uiT("Model: ", "Model: ") + _l + (_provNice ? " · " + _provNice : "");
      pill.setAttribute("aria-label", _tip);
      pill.setAttribute("title", _tip);
    }
  }
  function modelMenuOpen() {
    var m = $("modelMenu");
    return !!(m && !m.hidden);
  }
  function closeModelMenu(restoreFocus) {
    var m = $("modelMenu"), pill = $("modelPill"), filt = $("modelFilter");
    if (m) {
      m.hidden = true;
      try { m.style.top = ""; m.style.bottom = ""; } catch (eMC) {}  /* MODEL_MENU_COORDS_V1 */
    }
    if (pill) pill.setAttribute("aria-expanded", "false");
    if (filt) {
      try { filt.setAttribute("aria-expanded", "false"); filt.removeAttribute("aria-activedescendant"); } catch (eMF0) {}
    }
    _modelIdx = -1;
    if (restoreFocus && pill) { try { pill.focus(); } catch (eMF1) {} }
  }
  function modelReadJSON(key, fallback) {
    try {
      var raw = localStorage.getItem(key);
      if (!raw) return fallback;
      var v = JSON.parse(raw);
      return v === null || v === undefined ? fallback : v;
    } catch (e) { return fallback; }
  }
  function modelWriteJSON(key, val) {
    try { localStorage.setItem(key, JSON.stringify(val)); } catch (e) {}
  }
  function modelRemember(id) {
    id = String(id || "");
    if (!id) return;
    try { localStorage.setItem(MODEL_LAST_KEY, id); } catch (e) {}
    var arr = modelReadJSON(MODEL_RECENT_KEY, []);
    if (!Array.isArray(arr)) arr = [];
    arr = arr.filter(function (x) { return typeof x === "string" && x && x !== id; });
    arr.unshift(id);
    modelWriteJSON(MODEL_RECENT_KEY, arr.slice(0, MODEL_RECENT_MAX));
  }
  function modelMenuEntries() {
    var sel = $("model");
    if (!sel) return [];
    var out = [], seen = {};
    var all = sel.options || [];
    for (var i = 0; i < all.length; i++) {
      var o = all[i];
      var id = String(o.value || "");
      var txt = String(o.textContent || "").trim();
      // MODEL_LABEL_CLEAN_V1: label = clean name (without the ◌ prefix and metadata from <option>)
      var label = String(MODEL_PINNED_LABELS[id] || id || "auto").trim();
      if (!id) label = "auto (default)";
      var provider = "other";
      var p = o.parentNode;
      if (p && p.tagName && p.tagName.toUpperCase() === "OPTGROUP" && p.label) {
        provider = String(p.label);
      }
      var mm = null;
      try { for (var mi = 0; mi < _models.length; mi++) { if (_models[mi].id === id) { mm = _models[mi]; break; } } } catch (eM) {}
      if (mm && mm.provider) provider = String(mm.provider);
      if (!id) provider = _uiT("auto", "automatski");
      if (!label) continue;
      if (seen[id]) continue;
      seen[id] = 1;
      out.push({ id: id, label: label, provider: provider, disabled: !!o.disabled,
                 ctx: mm ? mm.context : null, reasoning: !!(mm && mm.reasoning),
                 healthy: mm ? healthState(mm) : undefined });
    }
    return out;
  }
  function modelPinnedIds(entries, byId) {
    var ids = [], seen = {};
    function add(id) {
      id = String(id || "");
      if (!id || seen[id] || !byId[id]) return;
      seen[id] = 1;
      ids.push(id);
    }
    add("deepseek-chat");
    entries.forEach(function (e) {
      var t = String(e.id).toLowerCase();
      if (t.indexOf("deepseek") >= 0 && (t.indexOf("v4") >= 0 || t.indexOf("4.1") >= 0)) add(e.id);
    });
    add("deepseek-flash");
    add("deepseek-v4-flash");
    var last = "";
    try { last = localStorage.getItem(MODEL_LAST_KEY) || ""; } catch (e) {}
    add(last);
    return ids;
  }
  function modelRow(e, cur, showProvider) {
    var sel = e.id === cur;
    var pmeta = modelProviderMeta(e.provider);
    var row = el("button", "model-item model-menu-item" + (sel ? " selected" : ""), "");
    row.type = "button";
    row.id = "mm-" + (_modelRowSeq++);
    if (e.disabled) { row.disabled = true; row.setAttribute("aria-disabled", "true"); }
    row.setAttribute("role", "option");
    row.setAttribute("aria-selected", sel ? "true" : "false");
    row.setAttribute("data-value", e.id);
    row.setAttribute("data-provider", pmeta.slug);
    try { row.style.setProperty("--prov-color", pmeta.color); } catch (ePRS) {}
    if (e.healthy === "down") row.classList.add("down");
    var _titleBits = [];
    if (e.label) _titleBits.push(e.label);
    if (e.id && e.id !== e.label) _titleBits.push(e.id);
    if (e.provider) _titleBits.push(e.provider);
    row.title = _titleBits.join(" · ") || e.id || e.label;
    var dot = el("span", "model-menu-dot", "");
    dot.setAttribute("aria-hidden", "true");
    row.appendChild(dot);
    var lab = el("span", "model-menu-label", e.label);
    row.appendChild(lab);
    if (sel) {
      var chk = el("span", "model-check", "✓");
      chk.setAttribute("aria-label", "selected");
      row.appendChild(chk);
    }
    if (e.id && e.label !== e.id && e.label.indexOf("auto") !== 0) {
      var code = el("code", "model-menu-id", e.id);
      row.appendChild(code);
    }
    if (showProvider && e.provider && e.label.toLowerCase().indexOf(e.provider.toLowerCase()) < 0) {
      var prov = el("span", "model-menu-prov", pmeta.label);
      prov.setAttribute("data-provider", pmeta.slug);
      row.appendChild(prov);
    } else if (!showProvider && (Number(e.ctx) > 0 || e.reasoning || e.healthy === "down")) {
      var bits = [];
      if (Number(e.ctx) > 0) bits.push(ctxLabel(e.ctx));
      if (e.reasoning) bits.push(_uiT("reasoning", "razmišljanje"));
      if (e.healthy === "down") bits.push(_uiT("offline", "nedostupan"));
      if (bits.length) {
        var meta = el("span", "model-menu-meta", bits.join(" · "));
        if (e.healthy === "down") meta.classList.add("down");
        row.appendChild(meta);
      }
    }
    row.addEventListener("click", function () { chooseModel(e.id); });
    return row;
  }
  function modelHead(text) {
    var h = el("div", "model-menu-head", text);
    h.setAttribute("role", "presentation");
    return h;
  }
  function modelSection(title, entries, cur, showProvider) {
    var sec = el("div", "model-menu-section");
    sec.appendChild(modelHead(title));
    entries.forEach(function (e) { sec.appendChild(modelRow(e, cur, showProvider)); });
    return sec;
  }
  function modelGroup(name, entries, cur) {
    var pmeta = modelProviderMeta(name);
    var d = el("div", "model-menu-group");
    d.setAttribute("role", "group");
    d.setAttribute("aria-label", pmeta.label + " (" + entries.length + ")");
    var h = el("div", "model-menu-head");
    h.setAttribute("role", "presentation");
    var badge = el("span", "model-menu-prov-badge", pmeta.short);
    badge.setAttribute("aria-hidden", "true");
    try { badge.style.setProperty("--prov-color", pmeta.color); } catch (eGB0) {}
    var hl = el("span", "model-menu-head-label", pmeta.label + " (" + entries.length + ")");
    h.appendChild(badge);
    h.appendChild(hl);
    d.appendChild(h);
    entries.forEach(function (e) { d.appendChild(modelRow(e, cur, false)); });
    return d;
  }
  function modelVisibleRows() {
    var list = $("modelMenuList");
    if (!list) return [];
    return Array.prototype.filter.call(list.querySelectorAll(".model-menu-item"), function (r) {
      return r.offsetParent !== null && !r.disabled;
    });
  }
  function modelSetActive(idx) {
    var rows = modelVisibleRows();
    if (!rows.length) { _modelIdx = -1; return; }
    if (idx < 0) idx = rows.length - 1;
    if (idx >= rows.length) idx = 0;
    _modelIdx = idx;
    for (var i = 0; i < rows.length; i++) {
      rows[i].classList.toggle("kbd", i === idx);
    }
    try { rows[idx].scrollIntoView({ block: "nearest" }); } catch (e) {}
    var filt = $("modelFilter");
    if (filt) { try { filt.setAttribute("aria-activedescendant", rows[idx].id || ""); } catch (eAD) {} }
  }
  function renderModelMenuList(q) {
    var list = $("modelMenuList"), sel = $("model"), count = $("modelMenuCount");
    if (!list || !sel) return;
    q = String(q || "").trim().toLowerCase();
    list.textContent = "";
    _modelIdx = -1;
    _modelRowSeq = 0;
    var entries = modelMenuEntries();
    var byId = {};
    entries.forEach(function (e) { byId[e.id] = e; });
    var cur = String(sel.value || "");
    /* MODEL_PICKER_POLISH_V2: current-model summary card (provider badge, model name, context/reasoning/health). */
    try {
      var curRecCard = modelById(cur);
      var curEntryCard = byId[cur] || null;
      var curLabelCard = modelSelectedLabel();
      var curProvRaw = (curRecCard && curRecCard.provider) ? String(curRecCard.provider) : (curEntryCard ? String(curEntryCard.provider) : "auto");
      var cpmeta = modelProviderMeta(curProvRaw);
      var ccard = el("div", "model-menu-current");
      ccard.setAttribute("aria-hidden", "true");
      try { ccard.style.setProperty("--prov-color", cpmeta.color); } catch (eCCS) {}
      var cav = el("span", "model-menu-avatar", cpmeta.short);
      cav.setAttribute("aria-hidden", "true");
      ccard.appendChild(cav);
      var cinfo = el("div", "model-menu-current-info");
      cinfo.appendChild(el("div", "model-menu-current-name", curLabelCard));
      var csub = el("div", "model-menu-current-sub");
      csub.appendChild(el("span", "model-menu-current-prov", cpmeta.label));
      if (cur && cur !== "auto") csub.appendChild(el("code", "model-menu-current-id", cur));
      cinfo.appendChild(csub);
      var cbadges = el("div", "model-menu-current-badges");
      if (curRecCard && Number(curRecCard.context) > 0) cbadges.appendChild(el("span", "model-badge", ctxLabel(curRecCard.context)));
      if (curRecCard && curRecCard.reasoning) cbadges.appendChild(el("span", "model-badge", _uiT("reasoning", "razmišljanje")));
      if (curRecCard) {
        var chst = healthState(curRecCard);
        if (chst === "up") cbadges.appendChild(el("span", "model-badge ok", _uiT("online", "dostupan")));
        else if (chst === "down") cbadges.appendChild(el("span", "model-badge down", _uiT("offline", "nedostupan")));
      }
      if (cbadges.childNodes.length) cinfo.appendChild(cbadges);
      ccard.appendChild(cinfo);
      list.appendChild(ccard);
    } catch (eCurCard) {}
    var _filtEl = $("modelFilter");
    if (_filtEl) { try { _filtEl.removeAttribute("aria-activedescendant"); } catch (eAD0) {} }
    try {
      var curE = reasoningEffort();
      var esec = el("div", "model-menu-section model-effort-sec");
      esec.appendChild(modelHead("Reasoning effort"));
      var erow = el("div", "model-effort-row");
      erow.setAttribute("role", "radiogroup");
      erow.setAttribute("aria-label", "Reasoning effort");
      var _curRec = modelById(modelValue());
      var _levels = (_curRec && Array.isArray(_curRec.reasoningLevels) && _curRec.reasoningLevels.length)
        ? _curRec.reasoningLevels.map(function (x) { return String(x).toLowerCase(); }) : null;
      var _effList = ["auto", "low", "medium", "high", "xhigh", "max"].filter(function (ef) {
        return ef === "auto" || !_levels || _levels.indexOf(ef) >= 0;
      });
      if (_effList.length < 2) _effList = ["auto", "low", "medium", "high", "xhigh", "max"];
      _effList.forEach(function (ef) {
        var b = el("button", "model-effort-item" + (curE === ef ? " active" : ""),
                   ef === "auto" ? "Auto" : (ef.charAt(0).toUpperCase() + ef.slice(1)));
        b.type = "button";
        b.setAttribute("role", "radio");
        b.setAttribute("data-effort", ef);
        b.setAttribute("aria-checked", curE === ef ? "true" : "false");
        b.onclick = function (ev) {
          if (ev) { ev.preventDefault(); ev.stopPropagation(); }
          setReasoningEffort(ef);
          var _f = $("modelFilter");
          renderModelMenuList(_f ? _f.value : "");
          try {
            var _nb = list.querySelector(".model-effort-item[aria-checked='true']");
            if (_nb) _nb.focus(); else if (_f) _f.focus();
          } catch (eEF0) {}
        };
        erow.appendChild(b);
      });
      esec.appendChild(erow);
      list.appendChild(esec);
    } catch (eEf) {}
    var _totalEntries = entries.length;
    if (!q && !_modelShowAll && entries.length > 80) {
      entries = entries.slice(0, 80);  // MODEL_MENU_PAGE_V1: prvih 80, ostatak na dugme
    }
    var matches = entries.filter(function (e) {
      if (!q) return true;
      return (e.id + " " + e.provider + " " + e.label).toLowerCase().indexOf(q) >= 0;
    });
    if (!matches.length) {
      var empty = el("div", "model-menu-empty", entries.length ? _uiT("no results", "nema rezultata") : _uiT("no models", "nema modela"));
      empty.setAttribute("role", "presentation");
      list.appendChild(empty);
      if (count) count.textContent = _uiT("0 models", "0 modela");
      return;
    }
    if (q) {
      var flat = el("div", "model-menu-section");
      matches.forEach(function (e) { flat.appendChild(modelRow(e, cur, true)); });
      list.appendChild(flat);
    } else {
      var pinned = modelPinnedIds(entries, byId).map(function (id) { return byId[id]; });
      var pinnedIds = {};
      pinned.forEach(function (e) { pinnedIds[e.id] = 1; });
      if (pinned.length) list.appendChild(modelSection("Recommended", pinned, cur, false));
      var recent = modelReadJSON(MODEL_RECENT_KEY, []);
      if (!Array.isArray(recent)) recent = [];
      var recentEntries = [], recentSeen = {};
      recent.slice(0, MODEL_RECENT_MAX).forEach(function (id) {
        id = String(id || "");
        if (!id || recentSeen[id] || !byId[id]) return;
        recentSeen[id] = 1;
        recentEntries.push(byId[id]);
      });
      if (recentEntries.length) list.appendChild(modelSection(_uiT("Recent", "Nedavni"), recentEntries, cur, false));
      var order = [], grouped = {};
      entries.forEach(function (e) {
        var key = e.provider || "other";
        if (!grouped[key]) { grouped[key] = []; order.push(key); }
        grouped[key].push(e);
      });
      order.sort(function (a, b) {
        function rank(n) {
          if (n === "deepseek") return 0;
          if (n === "automatski" || n === "auto") return 2;
          return 1;
        }
        var ra = rank(a), rb = rank(b);
        if (ra !== rb) return ra - rb;
        return String(a).localeCompare(String(b));
      });
      order.forEach(function (key) {
        list.appendChild(modelGroup(key, grouped[key], cur));
      });
    }
    if (!q && !_modelShowAll && _totalEntries > 80) {
      var more = el("button", "model-item model-menu-more", _uiT("Show all (", "Prikaži sve (") + _totalEntries + ")");
      more.type = "button";
      more.onclick = function (ev) { if (ev) { ev.preventDefault(); ev.stopPropagation(); } _modelShowAll = true; renderModelMenuList(""); };
      list.appendChild(more);
    }
    if (count) count.textContent = (_totalEntries > matches.length && !q
      ? _uiT(_totalEntries + " models (" + matches.length + " shown)", _totalEntries + " modela (" + matches.length + " prikazano)")
      : _uiT(matches.length + " models", matches.length + " modela"));
  }
  function openModelMenu() {
    var m = $("modelMenu"), pill = $("modelPill"), filt = $("modelFilter");
    if (!m) return;
    if (filt) filt.value = "";
    _modelShowAll = false;
    renderModelMenuList("");
    m.hidden = false;
    try {  // MODEL_MENU_CLAMP_V1: ne smije izaci iznad/ispod ekrana (landscape)
      var _r = m.getBoundingClientRect(), _vh = window.innerHeight || 0;
      if (_r.top < 8) { m.style.top = "8px"; m.style.bottom = "auto"; }
      else if (_r.bottom > _vh - 8 && _r.height < _vh - 16) {
        m.style.top = Math.max(8, _vh - _r.height - 8) + "px";
        m.style.bottom = "auto";
      }
      var _tb = document.querySelector(".topbar");
      var _comp = document.querySelector(".composer");
      var _tbB = _tb ? _tb.getBoundingClientRect().bottom : 0;
      var _compT = _comp ? _comp.getBoundingClientRect().top : _vh;
      var _avail = Math.max(140, _compT - _tbB - 18);
      m.style.maxHeight = Math.min(_vh - 16, _avail) + "px";
      var _lst = $("modelMenuList");
      if (_lst) _lst.style.maxHeight = Math.max(80, _avail - 96) + "px";
      m.style.overflowY = "auto";
    } catch (e) {}
    if (pill) pill.setAttribute("aria-expanded", "true");
    if (filt) {
      try { filt.setAttribute("aria-expanded", "true"); } catch (eFA) {}
      try { filt.focus(); } catch (e) {}
    }
  }
  function chooseModel(value, opts) {
    opts = opts || {};
    var sel = $("model");
    if (!sel) return;
    var _menuWasOpen = modelMenuOpen();
    var _optOk = !value || value === "auto" || Array.prototype.some.call(sel.options || [], function (o) { return o.value === value; });
    if (!_optOk) {
      try { if (typeof showToast === "function") showToast("Model is not available: " + String(value)); } catch (eCM0) {}
      return;
    }
    var _prevModel = String(sel.value || "auto");
    sel.value = value;
    try {
      sel.dispatchEvent(new Event("change", { bubbles: true }));
    } catch (e) {
      try {
        var ev = document.createEvent("HTMLEvents");
        ev.initEvent("change", true, false);
        sel.dispatchEvent(ev);
      } catch (e2) {}
    }
    if (value && value !== "auto") modelRemember(value);
    else {
      try { localStorage.removeItem(MODEL_LAST_KEY); } catch (eA) {}
    }
    try {  /* MIDTURN_MODEL_UI_V1: also switch an already-running turn */
      if (!opts.skipServer && typeof sendIsStop === "function" && sendIsStop()) {
        var _msid = getSid();
        var _revertModel = function () {
          try { sel.value = _prevModel; syncModelPillLabel(); } catch (eRM0) {}
          try { if (typeof showToast === "function") showToast((_uiLang() === "en" ? "Model switch failed — still: " : "Promjena modela nije uspjela — ostaje: ") + _prevModel); } catch (eRM1) {}
        };
        fetchJSON("/session/model", { method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ sid: _msid, model: value || "auto" }), timeout: 8000 }).then(function (r) {
          if (r && r.ok) {
            if (typeof showToast === "function") showToast((_uiLang() === "en" ? "Model switched mid-turn: " : "Model promijenjen tokom rada: ") + String(r.model || value));
          } else { _revertModel(); }
        }).catch(function () { _revertModel(); });
      }
    } catch (eMM) {}
    syncModelPillLabel();
    closeModelMenu(_menuWasOpen);
    var filt = $("modelFilter");
    if (filt) filt.value = "";
  }
  function initModelPicker() {
    syncModelPillLabel();
    var sel = $("model");
    if (sel) {
      sel.addEventListener("change", syncModelPillLabel);
      if (window.MutationObserver) {
        try {
          new MutationObserver(function () { syncModelPillLabel(); })
            .observe(sel, { childList: true, subtree: true });
        } catch (e) {}
      }
    }
    var pill = $("modelPill");
    if (pill) {
      pill.addEventListener("click", function (ev) {
        ev.preventDefault();
        ev.stopPropagation();
        if (modelMenuOpen()) closeModelMenu(false); else openModelMenu();
      });
    }
    var filt = $("modelFilter");
    if (filt) {
      filt.addEventListener("input", function () { renderModelMenuList(this.value); });
      filt.addEventListener("keydown", function (ev) {
        var k = ev.key;
        if (k === "ArrowDown") {
          ev.preventDefault();
          modelSetActive(_modelIdx < 0 ? 0 : _modelIdx + 1);
        } else if (k === "ArrowUp") {
          ev.preventDefault();
          modelSetActive(_modelIdx <= 0 ? modelVisibleRows().length - 1 : _modelIdx - 1);
        } else if (k === "Home") {
          ev.preventDefault();
          modelSetActive(0);
        } else if (k === "End") {
          ev.preventDefault();
          modelSetActive(modelVisibleRows().length - 1);
        } else if (k === "Enter") {
          var rows = modelVisibleRows();
          if (rows.length) {
            ev.preventDefault();
            var row = rows[_modelIdx >= 0 ? _modelIdx : 0];
            if (row) chooseModel(row.getAttribute("data-value"));
          }
        } else if (k === "Escape") {
          ev.preventDefault();
          closeModelMenu(true);
        }
      });
    }
    var cl = $("modelMenuClose");
    if (cl) cl.addEventListener("click", function (ev) { ev.preventDefault(); closeModelMenu(true); });
    document.addEventListener("click", function (ev) {
      if (!modelMenuOpen()) return;
      var t = ev.target, m = $("modelMenu"), p = $("modelPill");
      if ((m && m.contains(t)) || (p && p.contains(t))) return;
      closeModelMenu(false);
    });
    document.addEventListener("keydown", function (ev) {
      if (ev.key === "Escape" && modelMenuOpen()) closeModelMenu(true);
    });
  }

  /* ---- SIDEBAR_RESIZER_V1 (2026-11-14): vucenje sirine sidebara ---- */
  var SIDEBAR_W_KEY = "gama_sidebar_w", SIDEBAR_MIN = 200, SIDEBAR_MAX = 460;
  function clampSidebarW(w) {
    w = Math.round(Number(w) || 0);
    var max = SIDEBAR_MAX;
    try {
      var ctxW = document.body.classList.contains("ctx-closed") ? 0 : 300;
      var avail = window.innerWidth - ctxW - 420;  /* RESIZER_CLAMP_V1: uvijek ostavi min 420px za main */
      if (avail >= SIDEBAR_MIN) max = Math.min(max, avail);
      else max = SIDEBAR_MIN;
    } catch (e) {}
    if (w < SIDEBAR_MIN) w = SIDEBAR_MIN;
    if (w > max) w = max;
    return w;
  }
  function currentSidebarW() {
    var v = "";
    try { v = getComputedStyle(document.documentElement).getPropertyValue("--sidebar-w"); } catch (e) {}
    var n = parseInt(String(v).replace("px", ""), 10);
    return clampSidebarW(isNaN(n) ? 260 : n);
  }
  function applySidebarW(w) {
    w = clampSidebarW(w);
    try { document.documentElement.style.setProperty("--sidebar-w", w + "px"); } catch (e) {}
    return w;
  }
  function saveSidebarW() {
    try { localStorage.setItem(SIDEBAR_W_KEY, String(currentSidebarW())); } catch (e) {}
  }
  /* SPLIT_PANE_V1 (2026-12-04): chat left | active panel right (devPanel / termPanel / editor / fileViewer).
     Existing DOM is not rebuilt, only moved into the CSS grid right column. */
  var SPLIT_ON_KEY = "gama.split.on";
  var SPLIT_W_KEY = "gama.split.width";
  var SPLIT_MIN = 320;
  function splitHostFor(el) {
    var id = (el && el.id) || "";
    if (id === "devPanel" || id === "termPanel" || id === "editorModal" || id === "fileViewer") return id;
    return "";
  }
  function splitPanelShown(id) { var e = $(id); return !!(e && !e.hidden); }
  function splitActive() { try { return document.body.classList.contains("split-on"); } catch (e) { return false; } }
  function splitClampW(w) {
    var max = 4000;
    try { max = Math.max(SPLIT_MIN, window.innerWidth - 4 - SPLIT_MIN); } catch (e) {}
    w = Math.round(isNaN(w) ? 460 : w);
    return Math.max(SPLIT_MIN, Math.min(max, w));
  }
  function splitCurrentW() {
    var v = "";
    try { v = getComputedStyle(document.documentElement).getPropertyValue("--split-w") || ""; } catch (e) {}
    return splitClampW(parseInt(String(v).replace("px", ""), 10) || 460);
  }
  function splitApplyW(w) {
    w = splitClampW(w);
    try { document.documentElement.style.setProperty("--split-w", w + "px"); } catch (e) {}
    return w;
  }
  function splitSaveW() {
    try { localStorage.setItem(SPLIT_W_KEY, String(splitCurrentW())); } catch (e) {}
  }
  function splitCurrentPanel() {
    var ids = ["devPanel", "termPanel", "editorModal", "fileViewer"];
    for (var i = 0; i < ids.length; i++) {
      var e = $(ids[i]);
      if (e && !e.hidden && e.classList.contains("split-host")) return e.id;
    }
    for (var j = 0; j < ids.length; j++) {
      var f = $(ids[j]);
      if (f && !f.hidden) return f.id;
    }
    return "";
  }
  function splitShowFallback() {
    try { openDevPanel(_devTab || "files"); } catch (e) {}
    if (!$("devPanel") || $("devPanel").hidden) { try { termShow(true); } catch (e2) {} }
  }
  var SPLIT_PANEL_IDS = ["devPanel", "termPanel", "editorModal", "fileViewer"];
  var _splitOrig = {};                      // id -> {parent, next} za vracanje na staro mjesto
  function splitAdopt(cur) {
    var app = $("app");
    if (!app) return;
    SPLIT_PANEL_IDS.forEach(function (id) {
      var e = $(id);
      if (!e) return;
      if (id === cur) {
        if (!_splitOrig[id] && e.parentNode !== app) {
          _splitOrig[id] = { parent: e.parentNode, next: e.nextSibling };
          app.appendChild(e);
        }
      } else if (_splitOrig[id]) {
        var o = _splitOrig[id];
        try { if (o.next && o.next.parentNode === o.parent) o.parent.insertBefore(e, o.next); else o.parent.appendChild(e); } catch (e2) {}
        _splitOrig[id] = null;
      }
    });
  }
  function splitRestore() {
    Object.keys(_splitOrig).forEach(function (id) {
      var e = $(id), o = _splitOrig[id];
      if (e && o) {
        try { if (o.next && o.next.parentNode === o.parent) o.parent.insertBefore(e, o.next); else o.parent.appendChild(e); } catch (e2) {}
      }
      _splitOrig[id] = null;
    });
  }
  function splitSyncPanels() {
    if (!splitActive()) return;
    var ids = SPLIT_PANEL_IDS;
    var cur = splitCurrentPanel();
    if (!cur) return;                       // nista vidljivo -> ostaje praznina
    splitAdopt(cur);
    ids.forEach(function (id) {
      var e = $(id);
      if (!e) return;
      if (id === cur) {
        var was = e.hidden;
        e.classList.add("split-host", "split-pane", "split-pane-open");
        e.hidden = false;
        if (was && id === "termPanel") { try { termFitNow(); } catch (e1) {} }
      } else if (!e.hidden) {
        e.hidden = true;
        if (id === "termPanel") { try { termStopStream(); } catch (e3) {} }
      }
      if (id !== cur) e.classList.remove("split-host", "split-pane", "split-pane-open");
    });
    try { termFitNow(); } catch (e4) {}
  }
  function splitSet(on, persist) {
    var btn = $("splitBtn");
    var _ps = (persist !== false);
    try {
      if (on && window.innerWidth <= 1500) {
        on = false;
        if (_ps) { try { if (typeof showToast === "function") showToast("Split requires a screen wider than 1500px"); } catch (eSp) {} }
      }
      document.body.classList.toggle("split-on", !!on);
      if (_ps) localStorage.setItem(SPLIT_ON_KEY, on ? "1" : "0");  /* SPLIT_AUTO_NO_PERSIST_V1 */
    } catch (e) {}
    if (btn) { btn.classList.toggle("active", !!on); btn.setAttribute("aria-pressed", on ? "true" : "false"); }
    if (on) { if (!splitCurrentPanel()) splitShowFallback(); splitSyncPanels(); }
    else {
      SPLIT_PANEL_IDS.forEach(function (id) {
        var e = $(id);
        if (e) { e.hidden = true; e.classList.remove("split-host", "split-pane", "split-pane-open"); }
      });
      splitRestore();
      try { termStopStream(); } catch (e2) {}
    }
    try { window.dispatchEvent(new Event("resize")); } catch (e3) {}
  }
  function splitToggle() { splitSet(!splitActive()); }
  function initSplitPane() {
    var savedW = "";
    try { savedW = localStorage.getItem(SPLIT_W_KEY) || ""; } catch (e) {}
    if (savedW) splitApplyW(parseInt(savedW, 10) || 460);
    else splitApplyW(460);

    var rz = document.createElement("div");
    rz.id = "splitDivider";
    rz.className = "split-divider";
    rz.setAttribute("role", "separator");
    rz.setAttribute("aria-orientation", "vertical");
    rz.setAttribute("aria-label", "Povuci za sirinu desne kolone");
    rz.setAttribute("tabindex", "0");
    rz.title = "Povuci za sirinu (dvoklik: reset)";
    var m = document.querySelector(".main");
    if (m && m.parentNode) m.parentNode.insertBefore(rz, m.nextSibling);
    else document.body.appendChild(rz);

    var dragging = false, startX = 0, startW = 0;
    function onMove(ev) {
      if (!dragging) return;
      var x = ev.clientX;
      if (x === undefined && ev.touches && ev.touches[0]) x = ev.touches[0].clientX;
      splitApplyW(startW - (x - startX));   /* the right column grows when you drag left */
    }
    function onUp() {
      if (!dragging) return;
      dragging = false;
      rz.classList.remove("active");
      try { document.body.classList.remove("resizing-split"); } catch (e) {}
      splitSaveW();
      try { termFitNow(); } catch (e1) {}
      document.removeEventListener("pointermove", onMove);
      document.removeEventListener("pointerup", onUp);
      document.removeEventListener("pointercancel", onUp);
    }
    rz.addEventListener("pointerdown", function (ev) {
      if (ev.button !== undefined && ev.button !== 0) return;
      dragging = true;
      startX = ev.clientX;
      startW = splitCurrentW();
      rz.classList.add("active");
      try { document.body.classList.add("resizing-split"); } catch (e) {}
      try { document.body.classList.add("resizing"); } catch (e2) {}
      if (rz.setPointerCapture) { try { rz.setPointerCapture(ev.pointerId); } catch (e) {} }
      ev.preventDefault();
      document.addEventListener("pointermove", onMove);
      document.addEventListener("pointerup", onUp);
      document.addEventListener("pointercancel", onUp);
    });
    rz.addEventListener("dblclick", function () { splitApplyW(460); splitSaveW(); });
    rz.addEventListener("keydown", function (ev) {
      var w = splitCurrentW(), handled = true;
      if (ev.key === "ArrowLeft") w = w + 16;
      else if (ev.key === "ArrowRight") w = w - 16;
      else if (ev.key === "Home") w = SPLIT_MIN;
      else if (ev.key === "End") w = 1200;
      else handled = false;
      if (!handled) return;
      ev.preventDefault();
      splitApplyW(w); splitSaveW();
    });

    var sb = $("splitBtn");
    if (sb) sb.addEventListener("click", splitToggle);
    document.addEventListener("keydown", function (ev) {
      if (ev.ctrlKey && ev.shiftKey && (ev.key === "\\" || ev.code === "Backslash")) {
        ev.preventDefault(); splitToggle();
      }
    });

    /* re-sync when any panel opens/closes (existing toggles) */
    ["devFilesBtn", "termBtn", "devPanelClose", "termClose", "fileViewerClose", "editorClose"].forEach(function (id) {
      var b = $(id);
      if (b) b.addEventListener("click", function () { setTimeout(splitSyncPanels, 0); });
    });
    document.addEventListener("click", function (ev) {
      if (!splitActive()) return;
      var t = ev.target;
      if (t && t.closest && t.closest(".msg, .changes-list, .file-tree, .diff-card, #fileList, #termPanel, #devPanel")) {
        setTimeout(splitSyncPanels, 0);
      }
    }, true);

    var wasOn = false;
    try { wasOn = localStorage.getItem(SPLIT_ON_KEY) === "1"; } catch (e) {}
    splitSet(wasOn, false);
    window.addEventListener("resize", function () {
      if (window.innerWidth <= 1500 && splitActive()) splitSet(false, false);
      else if (splitActive()) splitSyncPanels();
    });
    try { window.__gamaSplit = { set: splitSet, toggle: splitToggle, sync: splitSyncPanels, width: splitCurrentW }; } catch (e) {}
  }

  function initSidebarResizer() {
    try {
      var saved = localStorage.getItem(SIDEBAR_W_KEY);
      if (saved) applySidebarW(saved);
    } catch (e) {}
    var rz = $("sidebarResizer");
    if (!rz) return;
    if (rz.getAttribute("tabindex") === null) rz.setAttribute("tabindex", "0");
    rz.setAttribute("role", "separator");
    rz.setAttribute("aria-orientation", "vertical");
    var dragging = false, startX = 0, startW = 0;
    function onMove(ev) {
      if (!dragging) return;
      var x = ev.clientX;
      if (x === undefined && ev.touches && ev.touches[0]) x = ev.touches[0].clientX;
      applySidebarW(startW + (x - startX));
    }
    function onUp() {
      if (!dragging) return;
      dragging = false;
      try { document.body.classList.remove("resizing"); } catch (e) {}
      saveSidebarW();
      document.removeEventListener("pointermove", onMove);
      document.removeEventListener("pointerup", onUp);
      document.removeEventListener("pointercancel", onUp);
    }
    rz.addEventListener("pointerdown", function (ev) {
      if (ev.button !== undefined && ev.button !== 0) return;
      dragging = true;
      startX = ev.clientX;
      startW = currentSidebarW();
      try { document.body.classList.add("resizing"); } catch (e) {}
      if (rz.setPointerCapture) { try { rz.setPointerCapture(ev.pointerId); } catch (e) {} }
      ev.preventDefault();
      document.addEventListener("pointermove", onMove);
      document.addEventListener("pointerup", onUp);
      document.addEventListener("pointercancel", onUp);
    });
    rz.addEventListener("keydown", function (ev) {
      var w = currentSidebarW(), handled = true;
      if (ev.key === "ArrowLeft") w = w - 16;
      else if (ev.key === "ArrowRight") w = w + 16;
      else if (ev.key === "Home") w = 260;
      else if (ev.key === "End") w = Math.min(420, clampSidebarW(420));
      else handled = false;
      if (!handled) return;
      ev.preventDefault();
      applySidebarW(w);
      saveSidebarW();
    });
  }

  /* ===== IDE_VIEWS_V1 (2026-11-30): diff/hunk viewer, file tree, changes list =====
     Backend: GET /changes?limit=N, GET /change/<id> (files[].diff), GET /files/search?q=&limit=N,
     GET /download?path=...  Note: the /diff route does NOT exist (404) — the diff is read from
     /change/<id> or from the diff field in the tool response. All user content goes through textContent. */
  var _diffFocus = null, _diffState = { title: "Change", files: [], idx: 0, info: "" };
  var _devFocus = null, _devTab = "files", _treeTimer = null;
  var _changesCache = [];

  function cleanDiffPath(p) {
    var s = String(p || "").trim();
    s = s.replace(/\t.*$/, "");
    if (/^[ab]\//.test(s)) s = s.slice(2);
    s = s.replace(/\s+\((prije|poslije|before|after)\)$/, "");
    return s;
  }

  function diffCounts(text) {
    var add = 0, del = 0;
    String(text || "").split("\n").forEach(function (l) {
      if (l.indexOf("+++ ") === 0 || l.indexOf("--- ") === 0) return;
      if (l.charAt(0) === "+") add++;
      else if (l.charAt(0) === "-") del++;
    });
    return { add: add, del: del };
  }

  /* diff can be: string (unified) or {before,after}/{old,new}/{text}. */
  function diffTextOf(diff) {
    if (diff === null || diff === undefined) return "";
    if (typeof diff === "string") return diff;
    if (typeof diff !== "object") return "";
    if (typeof diff.text === "string") return diff.text;
    var a = diff.before !== undefined ? diff.before : (diff.old !== undefined ? diff.old : "");
    var b = diff.after !== undefined ? diff.after : (diff.new !== undefined ? diff.new : "");
    if (typeof a !== "string" || typeof b !== "string") return "";
    if (!a && !b) return "";
    var al = a.split("\n"), bl = b.split("\n");
    var ops = diffLines(al, bl);
    return "--- before\n+++ after\n@@ -1," + al.length + " +1," + bl.length + " @@\n" + ops.join("\n");
  }

  /* Split a combined unified diff by file (diff --git or ---/+++ pairs). */
  function splitUnifiedDiff(text) {
    var lines = String(text || "").split("\n");
    var chunks = [], cur = null, prevDash = null, inHunk = false;
    function push(path) { cur = { path: cleanDiffPath(path), lines: [] }; chunks.push(cur); }
    for (var i = 0; i < lines.length; i++) {
      var l = lines[i];
      var g = /^diff --git a\/(.+?) b\/(.+)$/.exec(l);
      if (g) { push(g[2]); cur.lines.push(l); prevDash = null; inHunk = false; continue; }
      if (!inHunk && l.indexOf("--- ") === 0) { prevDash = l; continue; }
      if (!inHunk && prevDash !== null && l.indexOf("+++ ") === 0) {
        push(l.slice(4));
        cur.lines.push(prevDash); cur.lines.push(l);
        prevDash = null; continue;
      }
      if (!cur) push("");
      if (l.indexOf("@@") === 0) inHunk = true;
      cur.lines.push(l);
    }
    return chunks.filter(function (c) {
      return c.lines.some(function (x) {
        return x.indexOf("@@") === 0 || x.indexOf("+++ ") === 0 || x.indexOf("diff --git") === 0;
      });
    }).map(function (c) {
      var p = c.path;
      if (!p) {
        for (var j = 0; j < c.lines.length; j++) {
          if (c.lines[j].indexOf("+++ ") === 0) { p = cleanDiffPath(c.lines[j].slice(4)); break; }
        }
      }
      return { path: p || "(no path)", diff: c.lines.join("\n") };
    });
  }

  /* Unified diff with line numbers (old/new) and +/− colors. */
  function renderUnifiedDiff(text, maxRows, opts) {
    var lines = String(text || "").split("\n");
    var _selHunks = (opts && opts.selectable) ? [] : null;
    var wrap = el("div", "diff-view");
    wrap.setAttribute("role", "group");
    wrap.setAttribute("aria-label", "Unified diff");
    var oldNo = 0, newNo = 0, shown = 0, truncated = false;
    var cap = Math.max(0, Number(maxRows) || 0);
    for (var i = 0; i < lines.length; i++) {
      var line = lines[i];
      if (!line && i === lines.length - 1) continue;
      if (cap && shown >= cap) { truncated = true; break; }
      var cls = "meta", on = "", nn = "", sign = "", codeText = line;
      var hm = /^@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@/.exec(line);
      if (hm) {
        oldNo = parseInt(hm[1], 10); newNo = parseInt(hm[2], 10);
        cls = "hunk";
        if (_selHunks) {
          var _hi = _selHunks.length;
          var hrow = el("div", "dl-row hunk hunk-sel");
          var cb = document.createElement("input");
          cb.type = "checkbox"; cb.className = "hunk-check"; cb.checked = true;
          cb.setAttribute("aria-label", "Hunk " + (_hi + 1) + ": " + line.slice(0, 80));
          cb.dataset.hunk = String(_hi);
          cb.onchange = function (ev) {
            if (opts.onSelect) opts.onSelect(parseInt(ev.target.dataset.hunk, 10), !!ev.target.checked);
          };
          hrow.appendChild(cb);
          hrow.appendChild(el("span", "dl-code", line));
          wrap.appendChild(hrow);
          _selHunks.push(line);
          shown++;
          continue;
        }
      } else if (line.indexOf("diff --git") === 0 || line.indexOf("--- ") === 0 || line.indexOf("+++ ") === 0 ||
                 line.indexOf("index ") === 0 || line.indexOf("\\ No newline") === 0) {
        cls = "meta";
      } else if (line.charAt(0) === "+") { cls = "add"; sign = "+"; nn = String(newNo++); codeText = line.slice(1); }
      else if (line.charAt(0) === "-") { cls = "del"; sign = "−"; on = String(oldNo++); codeText = line.slice(1); }
      else if (line.charAt(0) === " ") { cls = "ctx"; sign = " "; on = String(oldNo++); nn = String(newNo++); codeText = line.slice(1); }
      var row = el("div", "dl-row " + cls);
      row.appendChild(el("span", "dl-num", on));
      row.appendChild(el("span", "dl-num", nn));
      row.appendChild(el("span", "dl-sign", sign));
      row.appendChild(el("span", "dl-code", codeText));
      wrap.appendChild(row);
      shown++;
    }
    if (truncated) wrap.appendChild(el("div", "dl-trunc", "Preview truncated — open in browser for all lines."));
    return wrap;
  }

  function _uFmtMoney(v) {
    var n = Number(v || 0);
    return "$" + (n >= 1 ? n.toFixed(2) : n.toFixed(4));
  }
  function _uFmtNum(v) {
    var n = Number(v || 0);
    return n >= 1000 ? (Math.round(n / 100) / 10) + "k" : String(n);
  }
  /* MCP_SETTINGS_PANEL_V1 (2026-12-19): MCP servers/tools + status/settings (read-only).
     Endpoints: GET /mcp/servers, /mcp/tools, /mcp, /health, /stats, /models/rich.
     All server content goes through textContent (el()), no HTML injection. */
  var _mcpTab = "providers", _mcpSeq = 0;
  function _mt(k) {
    try { if (window.GamaI18n && window.GamaI18n.t) return window.GamaI18n.t(k); } catch (e) {}
    return k;
  }
  function _mcpErrText(e) {
    if (!e) return _mt("loadErr");
    if (e.timeout) return _mt("loadErr") + ": timeout";
    if (e.status === 401 || e.status === 403) return _mt("noToken");
    return _mt("loadErr") + ": " + String(e.message || e).slice(0, 160);
  }
  function _mcpSoft(p) {  /* do not take down the whole panel if one endpoint fails */
    return p.then(function (v) { return { ok: true, v: v }; }, function (e) { return { ok: false, e: e }; });
  }
  function _mcpCards(rows) {
    var grid = el("div", "usage-grid");
    rows.forEach(function (kv) {
      var card = el("div", "usage-card");
      card.appendChild(el("div", "usage-k", kv[0]));
      card.appendChild(el("div", "usage-v", (kv[1] === undefined || kv[1] === null || kv[1] === "") ? "—" : kv[1]));
      grid.appendChild(card);
    });
    return grid;
  }
  function _mcpTable(heads, rows) {
    var tbl = el("table", "usage-table");
    var thead = el("thead"), hr = el("tr");
    heads.forEach(function (h) { hr.appendChild(el("th", null, h)); });
    thead.appendChild(hr); tbl.appendChild(thead);
    var tb = el("tbody");
    rows.forEach(function (r) {
      var tr = el("tr");
      r.forEach(function (c) { tr.appendChild(el("td", null, (c === undefined || c === null) ? "—" : c)); });
      tb.appendChild(tr);
    });
    tbl.appendChild(tb);
    return tbl;
  }
  function _mcpToolList(title, names) {
    var d = el("details");
    var list = Array.isArray(names) ? names.map(String) : [];
    d.appendChild(el("summary", null, title + " (" + list.length + ")"));
    if (!list.length) { d.appendChild(el("p", "diff-info", _mt("mcpNoTools"))); return d; }
    var box = el("div", "diff-info");
    box.style.whiteSpace = "normal";
    box.style.wordBreak = "break-word";
    list.slice(0, 500).forEach(function (n) {
      var c = el("code", null, n);
      c.style.marginRight = "6px";
      box.appendChild(c);
      box.appendChild(document.createTextNode(" "));
    });
    if (list.length > 500) box.appendChild(el("span", "muted", "… +" + (list.length - 500)));
    d.appendChild(box);
    return d;
  }
  function closeMcpSettings() { var m = $("mcpSettingsModal"); if (m) m.hidden = true; }
  function mcpSettingsOpen() { var m = $("mcpSettingsModal"); return !!(m && !m.hidden); }
  function setMcpTab(tab) {
    _mcpTab = (tab === "status" || tab === "servers" || tab === "permissions" || tab === "skills" || tab === "memory" || tab === "schedules" || tab === "plugins") ? tab : "providers";
    var tabs = {
      providers: ["mcpTabProviders", "mcpPaneProviders"],
      servers: ["mcpTabServers", "mcpPaneServers"],
      status: ["mcpTabStatus", "mcpPaneStatus"],
      permissions: ["mcpTabPermissions", "mcpPanePermissions"],
      skills: ["mcpTabSkills", "mcpPaneSkills"],
      memory: ["mcpTabMemory", "mcpPaneMemory"],
      schedules: ["mcpTabSchedules", "mcpPaneSchedules"],
      plugins: ["mcpTabPlugins", "mcpPanePlugins"]
    };
    Object.keys(tabs).forEach(function (k) {
      var on = _mcpTab === k;
      var tb = $(tabs[k][0]), pn = $(tabs[k][1]);
      if (tb) { tb.classList.toggle("active", on); tb.setAttribute("aria-selected", on ? "true" : "false"); }
      if (pn) pn.hidden = !on;
    });
    if (_mcpTab === "providers") loadProvidersPanel();
    else if (_mcpTab === "servers") loadMcpServersPanel();
    else if (_mcpTab === "permissions") loadPermissionsPanel();
    else if (_mcpTab === "skills") loadSkillsPanel();
    else if (_mcpTab === "memory") loadMemoryPanel();
    else if (_mcpTab === "schedules") loadSchedulesPanel();
    else if (_mcpTab === "plugins") loadPluginsPanel();
    else loadMcpStatusPanel();
  }
  function openMcpSettings(tab) {
    var m = $("mcpSettingsModal");
    if (!m) return;
    m.hidden = false;
        try { trapTab($("mcpSettingsModal")); } catch (eTTm) {}
    setMcpTab(tab || _mcpTab);
    try { var bx = m.querySelector(".modal-box"); if (bx) bx.focus(); } catch (e) {}
  }
  /* MCP_TOGGLE_UI_V1 (2026-12-30): per-server Enable/Disable toggles in Settings -> MCP servers.
     POST /mcp/servers/disable|enable {server}. Server names rendered via textContent (el()) only. */
  var _mcpToggleNotice = null;
  function _mcpToggleErrText(e) {
    if (e && e.status === 403) return "Admin/owner token required";
    if (e && e.body && e.body.err) return String(e.body.err).slice(0, 160);
    return _mcpErrText(e);
  }
  function _mcpToggleSetStatus(msg, isErr) {
    var st = $("mcpServerToggleMeta");
    if (st) {
      st.textContent = String(msg || "");
      st.classList.toggle("err", !!isErr);
      st.classList.toggle("ok", !isErr && !!msg);
    }
    var meta = $("mcpServersMeta");
    if (meta && isErr) meta.textContent = String(msg || "").slice(0, 160);
  }
  function _mcpTogglePost(action, name) {
    return fetchJSON("/mcp/servers/" + action, {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ server: name }), timeout: 15000
    });
  }
  /* MCP_REGISTRY_UI_V1: add/remove MCP servers in Settings -> MCP servers.
     Endpoints: POST /mcp/add {name,type,command|url,confirm:true}, POST /mcp/remove {name}.
     Server names/URLs rendered only via el()/textContent. */
  function _mcpAddSetStatus(msg, isErr) {
    var st = $("mcpAddStatus");
    if (st) {
      st.textContent = String(msg || "");
      st.classList.toggle("err", !!isErr);
      st.classList.toggle("ok", !isErr && !!msg);
    }
    var meta = $("mcpServersMeta");
    if (meta && isErr) meta.textContent = String(msg || "").slice(0, 160);
  }
  function _mcpParseCommand(raw) {
    var s = String(raw || "").trim();
    if (!s) return { ok: false, err: "Enter command args" };
    if (s.charAt(0) === "[") {
      try {
        var j = JSON.parse(s);
        if (!Array.isArray(j)) return { ok: false, err: "Command must be a JSON array" };
        var arr = j.map(function (x) { return String(x); });
        if (!arr.length) return { ok: false, err: "Command array is empty" };
        return { ok: true, value: arr };
      } catch (e) {
        return { ok: false, err: "Invalid command JSON: " + String(e.message || e) };
      }
    }
    var parts = s.split(/\s+/).filter(function (x) { return !!x; });
    if (!parts.length) return { ok: false, err: "Enter command args" };
    return { ok: true, value: parts };
  }
  function _mcpAddBox() {
    var det = el("details", "mcp-add-box");
    det.appendChild(el("summary", null, "Add MCP server"));
    var form = el("div", "mcp-add-form");
    function field(labelText, node) {
      var lab = el("label", null, labelText);
      if (node.id) lab.setAttribute("for", node.id);
      form.appendChild(lab);
      form.appendChild(node);
    }
    var inpName = el("input");
    inpName.id = "mcpAddName";
    inpName.type = "text";
    inpName.autocomplete = "off";
    inpName.spellcheck = false;
    inpName.placeholder = "server-name";
    field("Name", inpName);
    var selType = el("select");
    selType.id = "mcpAddType";
    [["local", "Local (stdio command)"], ["remote", "Remote (URL)"]].forEach(function (o) {
      var op = el("option", null, o[1]);
      op.value = o[0];
      selType.appendChild(op);
    });
    selType.value = "local";
    field("Type", selType);
    var taCmd = el("textarea");
    taCmd.id = "mcpAddCommand";
    taCmd.rows = 3;
    taCmd.spellcheck = false;
    taCmd.placeholder = '["python3","server.py"]';
    field("Command (JSON array of args)", taCmd);
    var inpUrl = el("input");
    inpUrl.id = "mcpAddUrl";
    inpUrl.type = "text";
    inpUrl.autocomplete = "off";
    inpUrl.spellcheck = false;
    inpUrl.placeholder = "http://127.0.0.1:9000/mcp";
    field("URL (remote only)", inpUrl);
    function syncType() {
      var remote = selType.value === "remote";
      taCmd.disabled = remote;
      inpUrl.disabled = !remote;
    }
    selType.addEventListener("change", syncType);
    syncType();
    var acts = el("div", "mcp-add-actions");
    var saveBtn = el("button", "btn primary mcp-add-save", "Add server");
    saveBtn.type = "button";
    saveBtn.id = "mcpAddSave";
    var statusEl = el("span", "mcp-add-status", "");
    statusEl.id = "mcpAddStatus";
    statusEl.setAttribute("role", "status");
    statusEl.setAttribute("aria-live", "polite");
    acts.appendChild(saveBtn);
    acts.appendChild(statusEl);
    form.appendChild(acts);
    saveBtn.addEventListener("click", function () {
      if (saveBtn.disabled) return;
      var name = String(inpName.value || "").trim();
      var type = selType.value === "remote" ? "remote" : "local";
      if (!name) {
        _mcpAddSetStatus("Enter a server name", true);
        try { inpName.focus(); } catch (eF) {}
        return;
      }
      var payload = { name: name, type: type, confirm: true };
      if (type === "remote") {
        var url = String(inpUrl.value || "").trim();
        if (!url) {
          _mcpAddSetStatus("Enter a remote URL", true);
          try { inpUrl.focus(); } catch (eU) {}
          return;
        }
        payload.url = url;
      } else {
        var parsed = _mcpParseCommand(taCmd.value);
        if (!parsed.ok) {
          _mcpAddSetStatus(parsed.err, true);
          try { taCmd.focus(); } catch (eC) {}
          return;
        }
        payload.command = parsed.value;
      }
      saveBtn.disabled = true;
      saveBtn.setAttribute("aria-busy", "true");
      _mcpAddSetStatus("Adding…", false);
      fetchJSON("/mcp/add", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload), timeout: 15000
      }).then(function (j) {
        if (!j || j.ok === false) {
          var er = new Error((j && j.err) || "failed");
          er.body = j || null;
          throw er;
        }
        var msg = "Added: " + String(j.name || name);
        _mcpToggleNotice = { msg: msg, err: false };
        try { showToast(msg, { ms: 1800 }); } catch (eT) {}
        loadMcpServersPanel();
      }).catch(function (e) {
        saveBtn.disabled = false;
        saveBtn.removeAttribute("aria-busy");
        _mcpAddSetStatus(_mcpToggleErrText(e), true);
      });
    });
    det.appendChild(form);
    return det;
  }
  function _mcpRemove(name, btn) {
    var q = "Remove MCP server " + name + " from registry?";
    if (!window.confirm(q)) return;
    if (btn) { btn.disabled = true; btn.setAttribute("aria-busy", "true"); }
    fetchJSON("/mcp/remove", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name: name, confirm: true }), timeout: 15000
    }).then(function (j) {
      if (!j || j.ok === false) {
        var er = new Error((j && j.err) || "failed");
        er.body = j || null;
        throw er;
      }
      var msg = "Removed: " + String(j.name || name);
      _mcpToggleNotice = { msg: msg, err: false };
      try { showToast(msg, { ms: 1800 }); } catch (eT) {}
      loadMcpServersPanel();
    }).catch(function (e) {
      if (btn) { btn.disabled = false; btn.removeAttribute("aria-busy"); }
      var _em = _mcpToggleErrText(e);
      if (/nepoznat|unknown|not found/i.test(_em)) _em = "Not in registry — cannot remove: " + name;
      _mcpToggleSetStatus(_em, true);
    });
  }
  function _mcpToggleSection(disList, allNames) {
    var sec = el("div", "mcp-toggle-section");
    sec.appendChild(el("h3", null, "Server toggles"));
    var st = el("div", "mcp-toggle-status", "");
    st.id = "mcpServerToggleMeta";
    st.setAttribute("role", "status");
    st.setAttribute("aria-live", "polite");
    if (_mcpToggleNotice) {
      st.textContent = String(_mcpToggleNotice.msg || "");
      st.classList.toggle("err", !!_mcpToggleNotice.err);
      st.classList.toggle("ok", !_mcpToggleNotice.err);
      _mcpToggleNotice = null;
    }
    sec.appendChild(st);
    var list = el("div", "mcp-toggle-list");
    list.id = "mcpServerToggles";
    if (!allNames.length) {
      list.appendChild(el("p", "diff-info", "No MCP servers configured."));
    } else {
      var disSet = {};
      disList.forEach(function (n) { disSet[String(n)] = true; });
      allNames.slice(0, 100).forEach(function (name) {
        var isDis = !!disSet[name];
        var row = el("div", "mcp-toggle-row");
        row.setAttribute("data-mcp-server", name);
        row.appendChild(el("code", "mcp-toggle-name", name));
        row.appendChild(el("span", "mcp-toggle-badge " + (isDis ? "is-off" : "is-on"), isDis ? "Disabled" : "Enabled"));
        var btn = el("button", "mcp-toggle-btn " + (isDis ? "is-enable" : "is-disable"), isDis ? "Enable" : "Disable");
        btn.type = "button";
        btn.setAttribute("data-mcp-toggle", name);
        btn.setAttribute("data-mcp-action", isDis ? "enable" : "disable");
        btn.setAttribute("aria-label", (isDis ? "Enable " : "Disable ") + name);
        btn.addEventListener("click", function () {
          if (btn.disabled) return;
          btn.disabled = true;
          btn.setAttribute("aria-busy", "true");
          var action = isDis ? "enable" : "disable";
          _mcpTogglePost(action, name).then(function (j) {
            if (!j || j.ok === false) {
              var er = new Error((j && j.err) || "failed");
              er.body = j || null;
              throw er;
            }
            var msg = (action === "disable" ? "Disabled: " : "Enabled: ") + name;
            _mcpToggleNotice = { msg: msg, err: false };
            try { showToast(msg, { ms: 1800 }); } catch (eT) {}
            loadMcpServersPanel();
          }).catch(function (e) {
            btn.disabled = false;
            btn.removeAttribute("aria-busy");
            _mcpToggleSetStatus(_mcpToggleErrText(e), true);
          });
        });
        row.appendChild(btn);
        var remBtn = el("button", "mcp-remove-btn", "Remove");
        remBtn.type = "button";
        remBtn.setAttribute("data-mcp-remove", name);
        remBtn.setAttribute("aria-label", "Remove " + name);
        remBtn.addEventListener("click", function () { _mcpRemove(name, remBtn); });
        row.appendChild(remBtn);
        list.appendChild(row);
      });
      if (allNames.length > 100) list.appendChild(el("p", "diff-info", "… +" + (allNames.length - 100)));
    }
    sec.appendChild(list);
    sec.appendChild(_mcpAddBox());
    return sec;
  }
  /* MCP_BROWSER_UI_V1: read-only browser for MCP resources/prompts/skills in Settings > MCP servers.
     Endpoints: GET /mcp/resources, /mcp/resource?uri=, /mcp/prompts, /mcp/prompt?name=,
     /mcp/skills, /mcp/skill?name=. All server content via el()/textContent. */
  var _mcpBrowseTab = "resources", _mcpBrowseSeq = 0, _mcpBrowseDetailSeq = 0;
  var _mcpBrowseData = { resources: [], prompts: [], skills: [] };
  function _mcpBrowseLabel(tab) {
    if (tab === "prompts") return "prompts";
    if (tab === "skills") return "skills";
    return "resources";
  }
  function _mcpBrowseEmpty(tab) {
    if (tab === "prompts") return "No prompts exposed.";
    if (tab === "skills") return "No skills exposed.";
    return "No resources exposed.";
  }
  function _mcpBrowseArgs(args) {
    if (!Array.isArray(args)) return "";
    var names = [];
    args.forEach(function (a) {
      if (a && a.name) names.push(String(a.name) + (a.required ? "*" : ""));
    });
    return names.length ? ("args: " + names.join(", ")) : "";
  }
  function _mcpBrowseSetMeta(txt, body) {
    if (body && $("mcpBrowseBody") !== body) return;
    var m = $("mcpBrowseMeta");
    if (m) m.textContent = txt || "";
  }
  function _mcpBrowseClearDetail(body) {
    if (!body || !body.querySelectorAll) return;
    var olds = body.querySelectorAll(".mcp-browse-detail");
    for (var i = 0; i < olds.length; i++) {
      if (olds[i] && olds[i].parentNode) olds[i].parentNode.removeChild(olds[i]);
    }
  }
  function _mcpBrowseShowDetail(text, isErr, body) {
    body = body || $("mcpBrowseBody");
    if (!body || body.isConnected === false) return;
    _mcpBrowseClearDetail(body);
    body.appendChild(el("pre", "mcp-browse-detail" + (isErr ? " err" : ""), String(text == null ? "" : text)));
  }
  function _mcpBrowseResourceText(j) {
    var r = j && j.result;
    var cs = (r && Array.isArray(r.contents)) ? r.contents : [];
    if (cs.length) {
      var parts = [];
      cs.forEach(function (c) {
        if (c && typeof c.text === "string") parts.push(c.text);
        else if (c && typeof c.blob === "string") parts.push("[binary " + String(c.mimeType || "blob") + " · " + c.blob.length + " chars]");
        else if (c !== undefined && c !== null) { try { parts.push(JSON.stringify(c)); } catch (e0) { parts.push(String(c)); } }
      });
      if (parts.length) return parts.join("\n\n").slice(0, 20000);
    }
    try { return JSON.stringify(r !== undefined ? r : j).slice(0, 20000); } catch (e) { return String(r); }
  }
  function _mcpBrowseContentText(c) {
    if (typeof c === "string") return c;
    if (c && typeof c === "object") {
      if (typeof c.text === "string") return c.text;
      if (Array.isArray(c)) {
        var parts = [];
        c.forEach(function (p) {
          if (typeof p === "string") parts.push(p);
          else if (p && typeof p.text === "string") parts.push(p.text);
          else { try { parts.push(JSON.stringify(p)); } catch (e) { parts.push(String(p)); } }
        });
        return parts.join("\n");
      }
      try { return JSON.stringify(c); } catch (e2) { return String(c); }
    }
    return c == null ? "" : String(c);
  }
  function _mcpBrowseMessagesText(j) {
    var r = j && j.result;
    var msgs = r && Array.isArray(r.messages) ? r.messages : [];
    if (!msgs.length) {
      try { return JSON.stringify(r !== undefined ? r : j).slice(0, 20000); } catch (e) { return String(r); }
    }
    var lines = [];
    msgs.forEach(function (m) {
      var role = (m && m.role) ? String(m.role) : "message";
      lines.push(role + ": " + _mcpBrowseContentText(m ? m.content : null));
    });
    return lines.join("\n\n").slice(0, 20000);
  }
  function _mcpBrowseRead(uri, server, btn) {
    var body = $("mcpBrowseBody");
    if (!body) { if (btn) btn.disabled = false; return; }
    var myBody = body;
    var seq = ++_mcpBrowseDetailSeq;
    if (btn) { btn.disabled = true; btn.setAttribute("aria-busy", "true"); }
    var url = "/mcp/resource?uri=" + encodeURIComponent(String(uri || "")) +
      "&server=" + encodeURIComponent(String(server || ""));
    _mcpSoft(fetchJSON(url, { timeout: 12000 })).then(function (res) {
      if (btn) { btn.disabled = false; btn.removeAttribute("aria-busy"); }
      if (seq !== _mcpBrowseDetailSeq) return;
      var b2 = $("mcpBrowseBody");
      if (!b2 || b2 !== myBody || b2.isConnected === false) return;
      if (!res.ok) {
        var em0 = _mcpErrText(res.e);
        _mcpBrowseShowDetail(em0, true, myBody);
        _mcpBrowseSetMeta(em0, myBody);
        try { showToast(em0, { ms: 2200 }); } catch (eT) {}
        return;
      }
      var j = res.v;
      if (!j || j.ok === false) {
        var msg = (j && j.err) ? String(j.err) : "failed";
        _mcpBrowseShowDetail(_uiT("Error: ", "Greška: ") + msg, true, myBody);
        _mcpBrowseSetMeta(msg, myBody);
        try { showToast(msg, { ms: 2200 }); } catch (eT2) {}
        return;
      }
      _mcpBrowseSetMeta(String(j.uri || uri) + (j.server ? " · " + String(j.server) : ""), myBody);
      _mcpBrowseShowDetail(_mcpBrowseResourceText(j), false, myBody);
    }).catch(function (e) {
      if (btn) { btn.disabled = false; btn.removeAttribute("aria-busy"); }
      if (seq !== _mcpBrowseDetailSeq) return;
      var b3 = $("mcpBrowseBody");
      if (!b3 || b3 !== myBody || b3.isConnected === false) return;
      var em = _mcpErrText(e);
      _mcpBrowseShowDetail(em, true, myBody);
      _mcpBrowseSetMeta(em, myBody);
    });
  }
  function _mcpBrowseGet(tab, item, btn, argsInput) {
    var body = $("mcpBrowseBody");
    if (!body || !item) { if (btn) btn.disabled = false; return; }
    var myBody = body;
    var name = String(item.name || item.prompt || "");
    var srv = String(item.server || "");
    var qargs = "";
    if (argsInput) {
      var rawArgs = String(argsInput.value || "").trim();
      if (rawArgs) {
        var parsedArgs = null;
        try { parsedArgs = JSON.parse(rawArgs); } catch (ePA) { parsedArgs = null; }
        if (!parsedArgs || typeof parsedArgs !== "object" || Array.isArray(parsedArgs)) {
          _mcpBrowseSetMeta(_uiT("Invalid args JSON (object required)", "Neispravan args JSON (mora biti objekat)"), myBody);
          try { showToast("Invalid args JSON", { ms: 1800 }); } catch (ePT) {}
          return;
        }
        var reqMissing = [];
        (Array.isArray(item.arguments) ? item.arguments : []).forEach(function (a) {
          if (a && a.required && a.name && !Object.prototype.hasOwnProperty.call(parsedArgs, String(a.name))) reqMissing.push(String(a.name));
        });
        if (reqMissing.length) {
          _mcpBrowseSetMeta(_uiT("Missing required args: ", "Nedostaju obavezni args: ") + reqMissing.join(", "), myBody);
          return;
        }
        qargs = "&args=" + encodeURIComponent(JSON.stringify(parsedArgs));
      } else if (Array.isArray(item.arguments) && item.arguments.some(function (a) { return a && a.required; })) {
        _mcpBrowseSetMeta(_uiT("Required args: ", "Obavezni args: ") + item.arguments.filter(function (a) { return a && a.required; }).map(function (a) { return String(a.name || ""); }).join(", "), myBody);
        return;
      }
    }
    var seq = ++_mcpBrowseDetailSeq;
    if (btn) { btn.disabled = true; btn.setAttribute("aria-busy", "true"); }
    var url = tab === "skills"
      ? ("/mcp/skill?name=" + encodeURIComponent(String(item.name || item.prompt || "")) + qargs)
      : ("/mcp/prompt?name=" + encodeURIComponent(name) + "&server=" + encodeURIComponent(srv) + qargs);
    _mcpSoft(fetchJSON(url, { timeout: 12000 })).then(function (res) {
      if (btn) { btn.disabled = false; btn.removeAttribute("aria-busy"); }
      if (seq !== _mcpBrowseDetailSeq) return;
      var b2 = $("mcpBrowseBody");
      if (!b2 || b2 !== myBody || b2.isConnected === false) return;
      if (!res.ok) {
        var em0 = _mcpErrText(res.e);
        _mcpBrowseShowDetail(em0, true, myBody);
        _mcpBrowseSetMeta(em0, myBody);
        try { showToast(em0, { ms: 2200 }); } catch (eT) {}
        return;
      }
      var j = res.v;
      if (!j || j.ok === false) {
        var msg = (j && j.err) ? String(j.err) : "failed";
        _mcpBrowseShowDetail(_uiT("Error: ", "Greška: ") + msg, true, myBody);
        _mcpBrowseSetMeta(msg, myBody);
        try { showToast(msg, { ms: 2200 }); } catch (eT2) {}
        return;
      }
      _mcpBrowseSetMeta(name + (srv ? " · " + srv : ""), myBody);
      _mcpBrowseShowDetail(_mcpBrowseMessagesText(j), false, myBody);
    }).catch(function (e) {
      if (btn) { btn.disabled = false; btn.removeAttribute("aria-busy"); }
      if (seq !== _mcpBrowseDetailSeq) return;
      var b3 = $("mcpBrowseBody");
      if (!b3 || b3 !== myBody || b3.isConnected === false) return;
      var em = _mcpErrText(e);
      _mcpBrowseShowDetail(em, true, myBody);
      _mcpBrowseSetMeta(em, myBody);
    });
  }
  function _mcpBrowseLoad() {
    var body = $("mcpBrowseBody");
    if (!body) return;
    var myBody = body;
    var seq = ++_mcpBrowseSeq;
    _mcpBrowseDetailSeq++;
    var tab = _mcpBrowseTab || "resources";
    var label = _mcpBrowseLabel(tab);
    body.textContent = "";
    _mcpBrowseSetMeta(_uiT("Loading…", "Učitavam…"), myBody);
    var url = tab === "prompts" ? "/mcp/prompts?timeout=8" : (tab === "skills" ? "/mcp/skills?timeout=8" : "/mcp/resources?timeout=8");
    _mcpSoft(fetchJSON(url, { timeout: 12000 })).then(function (res) {
      if (seq !== _mcpBrowseSeq) return;
      var b2 = $("mcpBrowseBody");
      if (!b2 || b2 !== myBody || b2.isConnected === false) return;
      b2.textContent = "";
      if (!res.ok) {
        var em0 = _mcpErrText(res.e);
        b2.appendChild(el("p", "diff-info mcp-browse-err", em0));
        _mcpBrowseSetMeta(em0, myBody);
        try { showToast(em0, { ms: 2200 }); } catch (eT) {}
        return;
      }
      var j = res.v;
      var items = (j && Array.isArray(j[label])) ? j[label] : [];
      _mcpBrowseData[label] = items;
      var errs = (j && Array.isArray(j.errors)) ? j.errors : [];
      var skipped = (j && Array.isArray(j.skipped)) ? j.skipped : [];
      if (!j || j.ok === false) {
        var em = (j && j.err) ? String(j.err) : _uiT("Failed to load.", "Greška pri učitavanju.");
        b2.appendChild(el("p", "diff-info mcp-browse-err", em));
      }
      if (errs.length) {
        errs.slice(0, 5).forEach(function (er) {
          var line = String((er && er.server) || "?") + " (" + String((er && er.kind) || "error") + "): " +
            String((er && er.message) || "");
          b2.appendChild(el("p", "diff-info muted mcp-browse-error-line", line));
        });
        if (errs.length > 5) b2.appendChild(el("p", "diff-info muted", "… +" + (errs.length - 5)));
      }
      if (skipped.length) {
        b2.appendChild(el("p", "diff-info muted mcp-browse-skipped",
          _uiT("Skipped: ", "Preskočeno: ") + skipped.map(String).join(", ")));
      }
      if (!items.length) {
        b2.appendChild(el("p", "diff-info mcp-browse-empty", _mcpBrowseEmpty(tab)));
      } else {
        var rows = el("div", "mcp-browse-list");
        items.slice(0, 100).forEach(function (it) {
          if (!it || typeof it !== "object") return;
          var isRes = tab === "resources";
          var row = el("div", "mcp-browse-row");
          var head = el("div", "mcp-browse-head");
          var nm = isRes ? String(it.title || it.name || it.uri || "")
            : String(it.title || it.name || it.prompt || "");
          head.appendChild(el("span", "mcp-browse-name", nm));
          var srvName = String(it.server || "");
          if (srvName) head.appendChild(el("code", "mcp-browse-server", srvName));
          row.appendChild(head);
          var desc = isRes ? String(it.description || it.uri || "") : String(it.description || "");
          if (desc) row.appendChild(el("div", "mcp-browse-desc", desc));
          var argsTxt = _mcpBrowseArgs(it.arguments);
          if (argsTxt) row.appendChild(el("div", "mcp-browse-args", argsTxt));
          var argsInp = null;
          if (!isRes && Array.isArray(it.arguments) && it.arguments.length) {
            argsInp = el("input", "mcp-browse-args-input");
            argsInp.type = "text";
            argsInp.placeholder = '{"arg":"value"}';
            argsInp.setAttribute("aria-label", "Prompt arguments (JSON)");
            argsInp.autocomplete = "off";
            row.appendChild(argsInp);
          }
          var btn = el("button", isRes ? "mcp-browse-read" : "mcp-browse-get", isRes ? "Read" : "Get");
          btn.type = "button";
          btn.setAttribute("aria-label", (isRes ? "Read " : "Get ") + nm);
          if (isRes) {
            (function (uri, server, b) {
              b.addEventListener("click", function () { if (!b.disabled) _mcpBrowseRead(uri, server, b); });
            })(String(it.uri || ""), String(it.server || ""), btn);
          } else {
            (function (item, b, ai) {
              b.addEventListener("click", function () {
                if (!b.disabled) _mcpBrowseGet(tab, item, b, ai);
              });
            })(it, btn, argsInp);
          }
          row.appendChild(btn);
          rows.appendChild(row);
        });
        b2.appendChild(rows);
        if (items.length > 100) b2.appendChild(el("p", "diff-info", "… +" + (items.length - 100)));
      }
      var metaTxt = String(items.length) + " " + (items.length === 1 ? label.replace(/s$/, "") : label);
      if (errs.length) {
        metaTxt += " · " + String(errs.length) + " " +
          (errs.length === 1 ? _uiT("error", "greška") : _uiT("errors", "greške"));
      }
      _mcpBrowseSetMeta(metaTxt, myBody);
    }).catch(function (e) {
      if (seq !== _mcpBrowseSeq) return;
      var b3 = $("mcpBrowseBody");
      if (!b3 || b3 !== myBody || b3.isConnected === false) return;
      b3.textContent = "";
      var em = _mcpErrText(e);
      b3.appendChild(el("p", "diff-info mcp-browse-err", em));
      _mcpBrowseSetMeta(em, myBody);
    });
  }
  function _mcpBrowserSection() {
    var sec = el("div", "mcp-browser");
    sec.appendChild(el("h3", null, "MCP resources & prompts"));
    var acts = el("div", "mcp-browse-tabs");
    function _tabBtn(id, label, tab) {
      var b = el("button", "mcp-browse-tab" + (_mcpBrowseTab === tab ? " active" : ""), label);
      b.type = "button";
      b.id = id;
      b.setAttribute("aria-pressed", _mcpBrowseTab === tab ? "true" : "false");
      b.addEventListener("click", function () {
        _mcpBrowseTab = tab;
        ["mcpBrowseResources", "mcpBrowsePrompts", "mcpBrowseSkills"].forEach(function (bid) {
          var bb = $(bid);
          if (!bb) return;
          var on = bid === id;
          bb.classList.toggle("active", on);
          bb.setAttribute("aria-pressed", on ? "true" : "false");
        });
        _mcpBrowseLoad();
      });
      return b;
    }
    acts.appendChild(_tabBtn("mcpBrowseResources", "Resources", "resources"));
    acts.appendChild(_tabBtn("mcpBrowsePrompts", "Prompts", "prompts"));
    acts.appendChild(_tabBtn("mcpBrowseSkills", "Skills", "skills"));
    var ref = el("button", "mcp-browse-refresh", "Refresh");
    ref.type = "button";
    ref.id = "mcpBrowseRefresh";
    ref.addEventListener("click", function () { _mcpBrowseLoad(); });
    acts.appendChild(ref);
    sec.appendChild(acts);
    var meta = el("span", "mcp-browse-meta", "");
    meta.id = "mcpBrowseMeta";
    meta.setAttribute("role", "status");
    meta.setAttribute("aria-live", "polite");
    sec.appendChild(meta);
    var body = el("div", "mcp-browse-body");
    body.id = "mcpBrowseBody";
    sec.appendChild(body);
    setTimeout(function () {
      var b = $("mcpBrowseBody");
      if (b && b === body && b.isConnected) _mcpBrowseLoad();
    }, 0);
    return sec;
  }
  function loadMcpServersPanel() {
    var body = $("mcpServersBody"), meta = $("mcpServersMeta");
    if (!body) return;
    var seq = ++_mcpSeq;
    body.textContent = "";
    if (!token()) { body.appendChild(el("p", "diff-info", _mt("noToken"))); if (meta) meta.textContent = ""; return; }
    body.appendChild(el("p", "diff-info", _mt("loading")));
    if (meta) meta.textContent = "";
    Promise.all([
      _mcpSoft(fetchJSON("/mcp/servers", { timeout: 15000 })),
      _mcpSoft(fetchJSON("/mcp/tools", { timeout: 15000 })),
      _mcpSoft(fetchJSON("/mcp", { timeout: 15000 }))
    ]).then(function (res) {
      if (seq !== _mcpSeq) return;
      var rs = res[0], rt = res[1], rm = res[2];
      var srv = (rs.ok && rs.v && rs.v.ok !== false) ? rs.v : null;
      var tl = (rt.ok && rt.v && rt.v.ok !== false) ? rt.v : null;
      var cfg = (rm.ok && rm.v && rm.v.ok !== false) ? rm.v : null;
      body.textContent = "";
      if (!srv && !tl && !cfg) {
        var e0 = (!rs.ok && rs.e) || (!rt.ok && rt.e) || (!rm.ok && rm.e) || null;
        var msg = e0 ? _mcpErrText(e0) : _mt("mcpGatewayErr");
        if (!e0 && rs.ok && rs.v && rs.v.err) msg += ": " + String(rs.v.err).slice(0, 160);
        body.appendChild(el("p", "diff-info", msg));
        body.appendChild(_mcpBrowserSection());  /* MCP_BROWSER_UI_V1: still expose browser even if gateway overview fails */
        return;
      }
      var stdio = (srv && srv.stdio && srv.stdio.servers) || {};
      var names = Object.keys(stdio).sort();
      body.appendChild(_mcpCards([
        [_mt("mcpBackends"), srv ? String(srv.backends_total != null ? srv.backends_total : "—") : "—"],
        ["stdio " + _mt("mcpAlive"), srv ? (String((srv.stdio && srv.stdio.alive) || 0) + "/" + String((srv.stdio && srv.stdio.count) || 0)) : "—"],
        [_mt("mcpTotalTools"), tl ? String(tl.count != null ? tl.count : "—") : "—"],
        [_mt("mcpConfigured"), cfg ? String(cfg.count != null ? cfg.count : "—") : "—"]
      ]));
      /* table: server | status | tool count */
      var rows = [];
      if (srv && srv.remote1) rows.push(["external", srv.remote1.url ? _mt("mcpAlive") : "—", String(srv.remote1.tools || 0)]);
      if (srv && srv.native) rows.push(["native", "—", String(srv.native.tools || 0)]);
      names.forEach(function (n) {
        var v = stdio[n] || {};
        rows.push([n, v.alive ? "● " + _mt("mcpAlive") : "○ " + _mt("mcpDown"), String(v.tools || 0)]);
      });
      if (rows.length) body.appendChild(_mcpTable([_mt("mcpServer"), _mt("mcpStatus"), _mt("mcpTools")], rows));
      else body.appendChild(el("p", "diff-info", _mt("mcpNoServers")));
      if (!srv && !rs.ok) body.appendChild(el("p", "diff-info", "/mcp/servers: " + _mcpErrText(rs.e)));
      /* MCP_TOGGLE_UI_V1: per-server Enable/Disable toggles */
      var disList = (srv && Array.isArray(srv.disabled)) ? srv.disabled.map(String)
        : ((cfg && Array.isArray(cfg.disabled)) ? cfg.disabled.map(String) : []);
      var allSet = {};
      Object.keys(stdio).forEach(function (n) { if (n) allSet[n] = 1; });
      if (cfg && Array.isArray(cfg.servers)) cfg.servers.forEach(function (n) { if (n) allSet[String(n)] = 1; });
      if (cfg && Array.isArray(cfg.enabled)) cfg.enabled.forEach(function (n) { if (n) allSet[String(n)] = 1; });
      if (cfg && Array.isArray(cfg.disabled)) cfg.disabled.forEach(function (n) { if (n) allSet[String(n)] = 1; });
      disList.forEach(function (n) { if (n) allSet[n] = 1; });
      var toggleNames = Object.keys(allSet).sort();
      body.appendChild(_mcpToggleSection(disList, toggleNames));
      /* konfigurisani (gama_introspect): ukljuceni/iskljuceni */
      if (cfg) {
        var en = Array.isArray(cfg.enabled) ? cfg.enabled : [], dis = Array.isArray(cfg.disabled) ? cfg.disabled : [];
        if (en.length) body.appendChild(_mcpToolList(_mt("mcpEnabled"), en));
        if (dis.length) body.appendChild(_mcpToolList(_mt("mcpDisabled"), dis));
      }
      /* tools per backend */
      if (tl) {
        body.appendChild(el("h3", null, _mt("mcpToolsBy")));
        if (Array.isArray(tl.remote1)) body.appendChild(_mcpToolList("external", tl.remote1));
        if (Array.isArray(tl.native)) body.appendChild(_mcpToolList("native", tl.native));
        var sd = tl.stdio || {};
        Object.keys(sd).sort().forEach(function (k) { body.appendChild(_mcpToolList(k, sd[k])); });
      } else if (!rt.ok) {
        body.appendChild(el("p", "diff-info", "/mcp/tools: " + _mcpErrText(rt.e)));
      } else if (rt.v && rt.v.err) {
        body.appendChild(el("p", "diff-info", "/mcp/tools: " + String(rt.v.err).slice(0, 160)));
      }
      /* MCP_BROWSER_UI_V1: read-only resources/prompts/skills browser */
      body.appendChild(_mcpBrowserSection());
      if (meta) meta.textContent = fmtTime(Date.now());
    });
  }
  function _fmtUptime(s) {
    var n = Number(s);
    if (!isFinite(n) || n < 0 || s === null || s === undefined) return "—";
    var d = Math.floor(n / 86400), h = Math.floor((n % 86400) / 3600), m = Math.floor((n % 3600) / 60);
    return (d ? d + "d " : "") + (h ? h + "h " : "") + m + "m";
  }
  function _fmtBudget(b) {
    if (!b || typeof b !== "object") return "—";
    if (!b.enabled) return _mt("off") + " (" + _mt("unlimited") + ")";
    var p = [];
    if (Number(b.max_cost_usd) > 0) p.push("$" + Number(b.max_cost_usd));
    if (Number(b.max_tokens) > 0) p.push(String(b.max_tokens) + " tok");
    return p.join(" / ") || _mt("on");
  }
  function loadMcpStatusPanel() {
    var body = $("mcpStatusBody"), meta = $("mcpStatusMeta");
    if (!body) return;
    var seq = ++_mcpSeq;
    body.textContent = "";
    body.appendChild(el("p", "diff-info", _mt("loading")));
    if (meta) meta.textContent = "";
    var hasTok = !!token();
    Promise.all([
      _mcpSoft(fetchJSON("/health", { timeout: 10000 }).then(function (h0) {
        if (h0 && (h0.ver || h0.version || h0.service === "gama-harness")) return h0;
        return fetchJSON("/harness/health", { timeout: 8000 }).catch(function () { return h0; });  /* HEALTH_HARNESS_FALLBACK_V1 */
      })),
      _mcpSoft(fetchJSON("/stats", { timeout: 10000 })),
      hasTok ? _mcpSoft(fetchJSON("/models/rich", { timeout: 15000 })) : Promise.resolve({ ok: false, e: null })
    ]).then(function (res) {
      if (seq !== _mcpSeq) return;
      var h = (res[0].ok && res[0].v) || {}, s = (res[1].ok && res[1].v) || {}, mr = res[2];
      body.textContent = "";
      if (!res[0].ok && !res[1].ok) {
        body.appendChild(el("p", "diff-info", _mcpErrText(res[0].e || res[1].e)));
      } else {
        body.appendChild(el("h3", null, _mt("stServer")));
        var model = h.model || s.model || "";
        if (h.model_alias && h.model_actual) model += " → " + h.model_actual;
        var mcpTxt = (h.mcp_alive != null || h.mcp_servers != null)
          ? String(h.mcp_alive != null ? h.mcp_alive : "?") + "/" + String(h.mcp_servers != null ? h.mcp_servers : "?")
          : (s.mcp_servers != null ? "?/" + String(s.mcp_servers) : "—");
        if (h.mcp_probe_timed_out) mcpTxt += " (timeout)";
        var nModels = "—";
        try { if (mr && mr.ok && mr.v) nModels = String(modelList(mr.v).length); } catch (eM) {}
        body.appendChild(_mcpCards([
          [_mt("stVersion"), String(h.version || h.ver || s.ver || "—") + (h.build || s.build ? " · " + String(h.build || s.build) : "")],
          [_mt("stModel"), model || "—"],
          [_mt("stProfile"), String(h.profile || s.profile || "—")],
          [_mt("stTools"), String(h.tools != null ? h.tools : (s.tools != null ? s.tools : "—"))],
          [_mt("stMcp"), mcpTxt],
          [_mt("stBudget"), _fmtBudget(h.budget)],
          [_mt("stBusy"), h.busy === undefined ? "—" : (h.busy ? _mt("yes") : _mt("no"))],
          [_mt("stUptime"), _fmtUptime(s.uptime_s)],
          [_mt("stEngines"), s.engines != null ? String(s.engines) : "—"],
          [_mt("stModelsRich"), nModels]
        ]));
        var deg = Array.isArray(h.degraded) ? h.degraded : [];
        var rows = [[_mt("stService"), String(h.service || s.service || "gama-harness")]];
        if (deg.length) rows.push([_mt("stDegraded"), deg.map(String).join(", ")]);
        if (h.stale || s.stale) rows.push([_mt("stStale"), _mt("yes") + (h.file_ver ? " (file " + String(h.file_ver) + ")" : "")]);
        if (h.stop) rows.push(["stop", _mt("yes")]);
        body.appendChild(_mcpTable(["", ""], rows));
        if (!hasTok) body.appendChild(el("p", "diff-info", _mt("noToken")));
      }
      /* local (browser) settings — read-only, WITHOUT token values */
      body.appendChild(el("h3", null, _mt("stLocal")));
      var ls = function (k) { try { return localStorage.getItem(k) || ""; } catch (e) { return ""; } };
      var lang = "";
      try { lang = (window.GamaI18n && window.GamaI18n.lang) || ""; } catch (eL) {}
      var notif = ls(NOTIFY_KEY) === "off" ? _mt("off") : _mt("on");
      body.appendChild(_mcpTable(["", ""], [
        [_mt("stToken"), hasTok ? _mt("stTokenSet") : _mt("stTokenMissing")],
        [_mt("stLang"), lang || "bs"],
        [_mt("stTheme"), ls(THEME_KEY) || THEME_DEFAULT],
        [_mt("stMode"), ls("gama.mode") === "plan" ? "plan" : "build"],
        [_mt("stProfile") + " (override)", currentProfile() || "—"],
        [_mt("stNotify"), notif]
      ]));
      body.appendChild(el("p", "diff-info", _mt("stNoSettingsApi")));
      if (meta) meta.textContent = fmtTime(Date.now());
    });
  }
  /* BYOK_PROVIDER_SETTINGS_V1: user-provided AI provider & API key (stored server-side in providers.json). */
  var _provPresets = [];
  function _provSetStatus(txt, isErr) {
    var n = $("provStatus"); if (!n) return;
    n.textContent = txt || "";
    n.style.color = isErr ? "var(--c-err, #d9534f)" : "";
  }
  function _provFindPreset(id) {
    for (var i = 0; i < _provPresets.length; i++) if (_provPresets[i].id === id) return _provPresets[i];
    return null;
  }
  function _provPopulatePresets(presets) {
    var sel = $("provPreset"); if (!sel) return;
    if (Array.isArray(presets) && presets.length) _provPresets = presets;
    if (sel.options.length && _provPresets.length) return;
    sel.textContent = "";
    _provPresets.forEach(function (p) {
      var o = el("option", null, p.label || p.id);
      o.value = p.id;
      sel.appendChild(o);
    });
    if (_provPresets.length) { sel.value = _provPresets[0].id; _provOnPreset(); }
  }
  function _provFillModels(p) {
    var dl = $("provModelList");
    if (!dl) return;
    dl.textContent = "";
    var arr = (p && Array.isArray(p.models)) ? p.models.slice() : [];
    if (p && p.model && arr.indexOf(p.model) < 0) arr.unshift(p.model);
    arr.forEach(function (m) { var o = document.createElement("option"); o.value = m; dl.appendChild(o); });
  }
  function _provOnPreset() {
    var sel = $("provPreset"); if (!sel) return;
    var p = _provFindPreset(sel.value); if (!p) return;
    if ($("provName")) $("provName").value = p.id === "custom" ? "" : p.id;
    if ($("provBase")) $("provBase").value = p.base || "";
    if ($("provModel")) $("provModel").value = p.model || "";
    if ($("provApi")) $("provApi").value = (p.api === "anthropic" || p.api === "gemini" || p.api === "openai") ? p.api : "openai";
    _provFillModels(p);
    if ($("provKey")) {
      $("provKey").value = "";
      $("provKey").placeholder = p.id === "ollama" ? "Leave blank for local Ollama (no key required)" : "Paste your API key";
    }
    _provSetStatus("");
  }
  function _provEdit(p) {
    if (!p) return;
    if ($("provName")) $("provName").value = p.name || "";
    if ($("provBase")) $("provBase").value = p.base || "";
    if ($("provModel")) $("provModel").value = p.model || "";
    if ($("provApi")) $("provApi").value = (p.api === "anthropic" || p.api === "gemini" || p.api === "openai") ? p.api : "openai";
    if ($("provKey")) {
      $("provKey").value = "";
      $("provKey").placeholder = p.key_set ? "Leave blank to keep the stored API key" : "Paste your API key";
    }
    var sel = $("provPreset");
    if (sel) {
      var found = "";
      for (var i = 0; i < _provPresets.length; i++) {
        if ((_provPresets[i].base || "").replace(/\/+$/, "") === String(p.base || "").replace(/\/+$/, "")) { found = _provPresets[i].id; break; }
      }
      if (!found || found === p.name) found = "custom";
      var has = Array.prototype.some.call(sel.options, function (o) { return o.value === found; });
      if (has) sel.value = found;
    }
    _provSetStatus("Editing " + p.name + " — key is hidden; leave blank to keep it.");
  }
  var _provTestBusy = false;
  var _provRenderGen = 0;
  var _provSeq = 0;
  function _provSetTestButtonsDisabled(on) {
    try {
      var bs = document.querySelectorAll(".prov-test-btn");
      for (var i = 0; i < bs.length; i++) bs[i].disabled = !!on;
    } catch (ePTB) {}
  }
  function _provRenderState(st) {
    var cur = $("provCurrent"), saved = $("provSaved");
    if (!cur || !saved) return;
    _provRenderGen++;
    cur.textContent = ""; saved.textContent = "";
    var env = st.env || {}, act = st.active;
    var rows = [["Status", st.configured ? "Ready to chat" : "Not configured — add an API key below"]];
    if (act) {
      rows.push(["Active provider", act.name + " · " + act.model]);  /* PROVIDER_CARD_CLEAN_V1 */
      /* PROVIDER_TEST_UI_V1: active provider details (never the key itself) */
      rows.push(["Base URL", act.base || "—"]);
      rows.push(["Model", act.model || "—"]);
      rows.push(["API format", act.api || "openai"]);
      rows.push(["API key", act.key_set ? "Stored" : "Missing"]);
      rows.push(["Tier", act.tier || "main"]);
    }
    else if (env.key_set) rows.push(["Environment config", (env.model || "env model") + (env.base ? " · " + env.base : "") + " (" + (env.key_env || "env") + ")"]);
    cur.appendChild(_mcpCards(rows));
    if (!act && env.key_set) cur.appendChild(el("p", "diff-info", "Chat can use the key from config.env. Saving a provider below stores it in providers.json and makes it active."));
    var list = Array.isArray(st.providers) ? st.providers : [];
    if (!list.length) { saved.appendChild(el("p", "diff-info", "No saved providers yet.")); return; }
    var tbl = el("table", "usage-table prov-table");
    var thead = el("thead"), hr = el("tr");
    ["Provider", "Base URL", "Model", "API", "Tier", "API key", "Status", ""].forEach(function (h) { hr.appendChild(el("th", null, h)); });
    thead.appendChild(hr); tbl.appendChild(thead);
    var tb = el("tbody");
    list.forEach(function (p) {
      var tr = el("tr");
      tr.appendChild(el("td", p.active ? "prov-row-active" : null, p.name + (p.active ? " (active)" : "")));
      var bd = el("td", null, p.base); bd.style.maxWidth = "260px"; bd.style.wordBreak = "break-all"; tr.appendChild(bd);
      tr.appendChild(el("td", null, p.model));
      tr.appendChild(el("td", null, p.api || "openai"));
      tr.appendChild(el("td", null, p.tier || "main"));
      tr.appendChild(el("td", null, p.key_set ? "Stored" : "Missing"));
      var sdt = el("td");
      var stEl = el("span", "prov-test-state", "—");
      sdt.appendChild(stEl);
      tr.appendChild(sdt);
      var td = el("td");
      var testBtn = el("button", "prov-test-btn", "Test"); testBtn.type = "button";
      testBtn.addEventListener("click", function () {
        if (testBtn.disabled || _provTestBusy) return;
        _provTestBusy = true;
        _provSetTestButtonsDisabled(true);
        testBtn.disabled = true;
        stEl.textContent = "Testing…";
        stEl.className = "prov-test-state";
        stEl.title = "";
        _provTestRow(p, testBtn, stEl);
      });
      td.appendChild(testBtn);
      var ed = el("button", null, "Edit"); ed.type = "button";
      ed.addEventListener("click", function () { _provEdit(p); });
      td.appendChild(ed);
      if (!p.active) {
        var use = el("button", null, "Use"); use.type = "button"; use.style.marginLeft = "4px";
        use.addEventListener("click", function () { _provAction({ action: "activate", name: p.name }); });
        td.appendChild(use);
      }
      var del = el("button", null, "Delete"); del.type = "button"; del.style.marginLeft = "4px";
      del.addEventListener("click", function () {
        if (window.confirm("Delete provider '" + p.name + "'?")) _provAction({ action: "delete", name: p.name });
      });
      td.appendChild(del);
      tr.appendChild(td); tb.appendChild(tr);
    });
    tbl.appendChild(tb); saved.appendChild(tbl);
  }
  /* PROVIDER_TEST_UI_V1: per-provider connection test row */
  function _provTestRow(p, btn, stEl) {
    if (!p || !btn || !stEl) { _provTestBusy = false; _provSetTestButtonsDisabled(false); return; }
    var myGen = _provRenderGen;
    var t0 = Date.now();
    function finish() {
      _provTestBusy = false;
      _provSetTestButtonsDisabled(false);
    }
    fetchJSON("/settings/providers", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ action: "test", name: p.name, base: p.base, model: p.model, api: p.api || "", key: "" }),
      timeout: 25000
    }).then(function (j) {
      if (!j || j.ok === false) {
        var er = new Error((j && j.err) || "Connection failed");
        er.body = j || null;
        throw er;
      }
      finish();
      if (myGen !== _provRenderGen || !btn.isConnected) return;
      var ms = Date.now() - t0;
      var models = Array.isArray(j.models) ? j.models : [];
      var mTxt = models.length ? "models: " + models.slice(0, 6).join(", ") : "";
      stEl.textContent = "● OK";
      stEl.className = "prov-test-state ok";
      stEl.title = "HTTP " + (j.status || 200) + " · " + ms + "ms" + (mTxt ? " · " + mTxt : "");
      _provSetStatus("Test " + p.name + ": OK · " + ms + " ms" + (mTxt ? " · " + mTxt : ""));
      btn.textContent = "Test";
      btn.disabled = false;
    }).catch(function (e) {
      finish();
      if (myGen !== _provRenderGen || !btn.isConnected) return;
      var msg = (e && e.body && e.body.err) || (e && e.message) || String(e);
      if (e && e.timeout) msg = "Timed out after 25s";
      stEl.textContent = "✕ Error";
      stEl.className = "prov-test-state err";
      stEl.title = String(msg);
      _provSetStatus("Test " + p.name + ": " + String(msg).slice(0, 220), true);
      btn.textContent = "Test";
      btn.disabled = false;
    });
  }
  function _provFormPayload(action) {
    return {
      action: action,
      name: ($("provName") && $("provName").value || "").trim(),
      base: ($("provBase") && $("provBase").value || "").trim(),
      model: ($("provModel") && $("provModel").value || "").trim(),
      api: ($("provApi") && $("provApi").value || "openai"),
      key: ($("provKey") && $("provKey").value || "").trim()
    };
  }
  function _provAction(payload) {
    var act = payload.action || "save";
    _provSetStatus(act === "test" ? "Testing connection…" : "Saving…");
    fetchJSON("/settings/providers", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
      timeout: act === "test" ? 25000 : 15000
    }).then(function (j) {
      if (act === "detect_local") {
        var ms = Array.isArray(j.models) ? j.models : [];
        if (j && j.ok && ms.length) {
          if (j.base && $("provBase") && !($("provBase").value || "").trim()) $("provBase").value = j.base;
          else if (j.base && $("provBase")) $("provBase").value = j.base;
          if ($("provName") && !($("provName").value || "").trim()) $("provName").value = j.provider === "ollama" ? "ollama" : "local";
          _provFillModels({ models: ms });
          var pick = ms[0];
          for (var mi = 0; mi < ms.length; mi++) { if (String(ms[mi]).toLowerCase().indexOf("local-model") >= 0) { pick = ms[mi]; break; } }
          if ($("provModel")) {
            var curM = ($("provModel").value || "").trim();
            if (!curM || ms.indexOf(curM) < 0) $("provModel").value = pick;
          }
          _provSetStatus("Local server: " + (j.provider || "local") + " · " + ms.length + " model(s): " + ms.slice(0, 6).join(", "));
        } else {
          _provSetStatus((j && j.err) || "No local models found", true);
        }
        return;
      }
      if (act === "test") {
        var ms = Array.isArray(j.models) ? j.models : [];
        _provSetStatus("Connection OK" + (ms.length ? " · models: " + ms.slice(0, 6).join(", ") : ""));
        return;
      }
      if (j && j.providers) {
        _provRenderState(j);
        _provPopulatePresets(j.presets);
        if ($("provKey")) $("provKey").value = "";
        if (act === "delete") _provSetStatus("Deleted.");
        else if (act === "activate") _provSetStatus("Active provider: " + (j.active && j.active.name || payload.name || ""));
        else _provSetStatus("Saved and active: " + (j.active && j.active.name || payload.name || ""));
        try { var _pb = $("providerBanner"); if (_pb && (j.configured || j.active)) _pb.hidden = true; refreshProviderBanner(); } catch (eB) {}
        try { loadModels(); } catch (eM) {}
      }
      if ($("provMeta")) $("provMeta").textContent = fmtTime(Date.now());
    }).catch(function (e) {
      var msg = (e && e.body && e.body.err) || (e && e.message) || String(e);
      _provSetStatus(String(msg).slice(0, 220), true);
    });
  }
  /* PERMISSIONS_UI_V2: Settings > Permissions (mode, patterns, allow-list, policy rules) */
  var _permNotice = "";
  function _permErrText(e) {
    if (!e) return _uiT("Request failed", "Zahtjev nije uspio");
    if (e.body && e.body.err) return String(e.body.err);
    if (e.timeout) return _uiT("Request timed out", "Zahtjev je istekao");
    return String(e.message || e);
  }
  function _permPost(url, payload) {
    return fetchJSON(url, {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload), timeout: 10000
    });
  }
  function _permModeLabels() {
    return {
      yolo: _uiT("Yolo — allow all", "Yolo — dozvoli sve"),
      acceptEdits: _uiT("Accept edits", "Prihvati izmjene"),
      ask: _uiT("Ask before changes", "Pitaj prije izmjena"),
      plan: _uiT("Plan only", "Samo plan"),
      "default": _uiT("Rules only", "Samo pravila")
    };
  }
  function _permModeDescs() {
    return {
      yolo: _uiT("All tool calls run without asking.", "Svi pozivi alata prolaze bez pitanja."),
      acceptEdits: _uiT("File edits are accepted automatically; other tools still ask.", "Izmjene fajlova se prihvataju automatski; ostali alati pitaju."),
      ask: _uiT("Ask before any change or command.", "Pitaj prije svake izmjene ili komande."),
      plan: _uiT("Read-only planning; no changes are made.", "Samo plan (read-only); izmjene se ne prave."),
      "default": _uiT("Only allow-listed patterns and policy rules are allowed.", "Dozvoljeni su samo obrasci sa liste i pravila politike.")
    };
  }
  function _permSetStatus(msg, isErr) {
    var st = $("permStatus");
    if (st) {
      st.textContent = String(msg || "");
      st.classList.toggle("err", !!isErr);
    }
    var meta = $("permMeta");
    if (meta && isErr) meta.textContent = String(msg || "").slice(0, 160);
  }
  function loadPermissionsPanel() {
    var body = $("permBody"), meta = $("permMeta");
    if (!body) return;
    var seq = ++_mcpSeq;
    body.textContent = "";
    if (meta) meta.textContent = "";
    if (!token()) { body.appendChild(el("p", "diff-info", _mt("noToken"))); return; }
    body.appendChild(el("p", "diff-info", _mt("loading")));
    fetchJSON("/permissions?sid=" + encodeURIComponent(getSid() || ""), { timeout: 10000 }).then(function (d) {
      if (seq !== _mcpSeq) return;
      if (!d || d.ok === false) {
        var er = new Error((d && d.err) || "failed");
        er.body = d || null;
        throw er;
      }
      _renderPermissionsPanel(d, body);
    }).catch(function (e) {
      if (seq !== _mcpSeq) return;
      body.textContent = "";
      var msg = (e && e.body && e.body.err) ? String(e.body.err) : _mcpErrText(e);
      body.appendChild(el("p", "diff-info perm-status err", msg));
      if (meta) meta.textContent = _uiT("Load failed", "Greška pri učitavanju");
    });
  }
  function _permPatternSection(title, list, scope, emptyText) {
    var sec = el("div", "perm-section");
    sec.appendChild(el("h3", null, title));
    var wrap = el("div", "perm-patterns");
    var arr = Array.isArray(list) ? list : [];
    var count = 0;
    arr.forEach(function (it) {
      var pat = (typeof it === "string") ? it : ((it && it.pattern) || "");
      if (!pat) return;
      count++;
      var row = el("div", "perm-pattern-row");
      row.appendChild(el("code", "perm-pattern-code", pat));
      if (scope === "session" && it && it.expires) {
        try {
          var mins = Math.max(0, Math.round((Number(it.expires) * 1000 - Date.now()) / 60000));
          row.appendChild(el("span", "perm-exp", _uiT(mins + " min left", "još " + mins + " min")));
        } catch (eEx) {}
      }
      var btn = el("button", "perm-remove-btn", _uiT("Remove", "Ukloni"));
      btn.type = "button";
      btn.addEventListener("click", function () {
        btn.disabled = true;
        _permPost("/permissions/remove", { sid: getSid(), pattern: pat, scope: scope }).then(function (j) {
          if (!j || j.ok === false) {
            var er = new Error((j && j.err) || "failed");
            er.body = j || null;
            throw er;
          }
          _permNotice = _uiT("Removed: ", "Uklonjeno: ") + pat;
          loadPermissionsPanel();
        }).catch(function (e) {
          btn.disabled = false;
          _permSetStatus(_uiT("Remove error: ", "Greška brisanja: ") + _permErrText(e), true);
        });
      });
      row.appendChild(btn);
      wrap.appendChild(row);
    });
    if (!count) wrap.appendChild(el("p", "diff-info", emptyText));
    sec.appendChild(wrap);
    return sec;
  }
  function _renderPermissionsPanel(d, body) {
    body.textContent = "";
    var panel = el("div", "perm-panel");
    var labels = _permModeLabels(), descs = _permModeDescs();
    var mode = String(d.mode || "default");
    var mrow = el("div", "perm-mode-row");
    var mlab = el("label", null, _uiT("Permission mode", "Režim dozvola"));
    mlab.setAttribute("for", "permPanelMode");
    mrow.appendChild(mlab);
    var sel = el("select", "perm-mode-select");
    sel.id = "permPanelMode";
    sel.setAttribute("aria-label", _uiT("Permission mode", "Režim dozvola"));
    var order = ["yolo", "acceptEdits", "ask", "plan", "default"];
    (Array.isArray(d.modes) ? d.modes : []).forEach(function (m) {
      if (m && order.indexOf(m) < 0) order.push(m);
    });
    order.forEach(function (m) {
      var op = el("option", null, labels[m] || m);
      op.value = m;
      sel.appendChild(op);
    });
    sel.value = mode;
    mrow.appendChild(sel);
    panel.appendChild(mrow);
    var mdesc = el("div", "perm-mode-desc", descs[mode] || "");
    panel.appendChild(mdesc);
    var statusEl = el("div", "perm-status", "");
    statusEl.id = "permStatus";
    statusEl.setAttribute("role", "status");
    statusEl.setAttribute("aria-live", "polite");
    panel.appendChild(statusEl);
    sel.addEventListener("change", function () {
      var next = sel.value, prev = mode;
      sel.disabled = true;
      _permSetStatus(_uiT("Saving mode…", "Čuvam režim…"), false);
      _permPost("/permissions/mode", { sid: getSid(), mode: next }).then(function (j) {
        if (!j || j.ok === false) {
          var er = new Error((j && j.err) || "failed");
          er.body = j || null;
          throw er;
        }
        mode = j.mode || next;
        if (sel.value !== mode) sel.value = mode;
        mdesc.textContent = descs[mode] || "";
        try { _permApplyUI(mode); } catch (eM1) {}
        sel.disabled = false;
        _permSetStatus(_uiT("Mode saved: ", "Režim sačuvan: ") + (labels[mode] || mode), false);
        if ($("permMeta")) $("permMeta").textContent = fmtTime(Date.now());
      }).catch(function (e) {
        sel.disabled = false;
        sel.value = prev;
        _permSetStatus(_uiT("Mode error: ", "Greška režima: ") + _permErrText(e), true);
      });
    });
    var proj = d.project || {};
    panel.appendChild(_permPatternSection(
      _uiT("Project patterns", "Projektni obrasci"),
      proj.patterns, "project",
      _uiT("No project patterns", "Nema projektnih obrazaca")
    ));
    panel.appendChild(_permPatternSection(
      _uiT("Session patterns", "Obrasci sesije"),
      d.session, "session",
      _uiT("No session patterns", "Nema obrazaca sesije")
    ));
    var addSec = el("div", "perm-section");
    addSec.appendChild(el("h3", null, _uiT("Add allow-list pattern", "Dodaj obrazac dozvole")));
    var addRow = el("div", "perm-add-row");
    var inp = el("input");
    inp.id = "permNewPattern";
    inp.type = "text";
    inp.autocomplete = "off";
    inp.spellcheck = false;
    inp.placeholder = _uiT("shell:git * or fs_read:/path", "shell:git * ili fs_read:/path");
    inp.setAttribute("aria-label", _uiT("New permission pattern", "Novi obrazac dozvole"));
    var scopeSel = el("select");
    scopeSel.id = "permNewScope";
    scopeSel.setAttribute("aria-label", _uiT("Pattern scope", "Obim obrasca"));
    [["session", _uiT("Session (24 h)", "Sesija (24 h)")], ["project", _uiT("Project (persistent)", "Projekat (trajno)")]].forEach(function (o) {
      var op = el("option", null, o[1]);
      op.value = o[0];
      scopeSel.appendChild(op);
    });
    var addBtn = el("button", "btn primary perm-add-btn", _uiT("Add", "Dodaj"));
    addBtn.type = "button";
    addBtn.id = "permAddBtn";
    function doAdd() {
      var pat = String(inp.value || "").trim();
      if (!pat) {
        _permSetStatus(_uiT("Enter a pattern (tool:glob)", "Unesi obrazac (tool:glob)"), true);
        try { inp.focus(); } catch (eF) {}
        return;
      }
      addBtn.disabled = true;
      inp.disabled = true;
      scopeSel.disabled = true;
      _permSetStatus(_uiT("Adding…", "Dodajem…"), false);
      _permPost("/permissions/add", { sid: getSid(), pattern: pat, scope: scopeSel.value }).then(function (j) {
        if (!j || j.ok === false) {
          var er = new Error((j && j.err) || "failed");
          er.body = j || null;
          throw er;
        }
        inp.value = "";
        _permNotice = _uiT("Added: ", "Dodano: ") + (j.pattern || pat);
        loadPermissionsPanel();
      }).catch(function (e) {
        addBtn.disabled = false;
        inp.disabled = false;
        scopeSel.disabled = false;
        _permSetStatus(_uiT("Add error: ", "Greška dodavanja: ") + _permErrText(e), true);
      });
    }
    addBtn.addEventListener("click", doAdd);
    inp.addEventListener("keydown", function (ev) {
      if (ev.key === "Enter") { ev.preventDefault(); doAdd(); }
    });
    addRow.appendChild(inp);
    addRow.appendChild(scopeSel);
    addRow.appendChild(addBtn);
    addSec.appendChild(addRow);
    panel.appendChild(addSec);
    var rules = Array.isArray(d.policy_rules) ? d.policy_rules : [];
    var rulesSec = el("div", "perm-section");
    rulesSec.appendChild(el("h3", null, _uiT("Policy rules", "Pravila politike")));
    if (rules.length) {
      var rows = rules.slice(0, 200).map(function (r) {
        r = r || {};
        return [r.tool, r.pattern, r.decision];
      });
      var tblWrap = el("div", "perm-rules-wrap");
      tblWrap.appendChild(_mcpTable([_uiT("Tool", "Alat"), _uiT("Pattern", "Obrazac"), _uiT("Decision", "Odluka")], rows));
      rulesSec.appendChild(tblWrap);
    } else {
      rulesSec.appendChild(el("p", "diff-info", _uiT("No policy rules", "Nema pravila politike")));
    }
    panel.appendChild(rulesSec);
    var permRulesEd = _permRulesEditor();
    panel.appendChild(permRulesEd);
    var info = _uiT("Project root: ", "Korijen projekta: ") + String(proj.root || "—")
      + " · " + _uiT("File: ", "Fajl: ") + String(d.file || "—");
    if (d.ttl_s) info += " · " + _uiT("Session TTL: ", "TTL sesije: ") + Math.round(Number(d.ttl_s) / 3600) + " h";
    panel.appendChild(el("div", "diff-info perm-info", info));
    body.appendChild(panel);
    try { _permRulesLoad(permRulesEd); } catch (eRLE) {}
    if (_permNotice) {
      _permSetStatus(_permNotice, false);
      if ($("permMeta")) $("permMeta").textContent = fmtTime(Date.now());
      _permNotice = "";
    } else if ($("permMeta")) {
      $("permMeta").textContent = fmtTime(Date.now());
    }
  }
  /* PERM_RULES_UI_V1: edit permissions.json rules via POST /permissions/rules (admin token only). */
  var _permRuleSeq = 0;
  function _permRuleErrText(e) {
    if (!e) return _uiT("Request failed", "Zahtjev nije uspio");
    var bodyErr = (e.body && e.body.err) ? String(e.body.err) : "";
    if (Number(e.status || 0) === 403) {
      var base = _uiT("Admin token required", "Potreban je admin token");
      return bodyErr ? base + ": " + bodyErr : base;
    }
    return _permErrText(e);
  }
  function _permRuleSetStatus(msg, isErr) {
    var st = $("permRuleStatus");
    if (!st) return;
    st.textContent = String(msg || "");
    st.classList.toggle("err", !!isErr);
    st.classList.toggle("ok", !isErr && !!msg);
  }
  function _permRulesRender(sec, j, notice) {
    var list = sec && sec.querySelector ? sec.querySelector("#permRulesList") : null;
    if (!list) return;
    list.textContent = "";
    var files = (j && Array.isArray(j.files)) ? j.files : [];
    if (files.length) {
      var fwrap = el("div", "perm-rule-files");
      files.forEach(function (p) {
        fwrap.appendChild(el("small", "perm-rule-file", String(p || "")));
      });
      list.appendChild(fwrap);
    }
    var rules = (j && Array.isArray(j.rules)) ? j.rules : [];
    if (!rules.length) {
      list.appendChild(el("p", "diff-info perm-rules-empty", _uiT("No permission rules yet.", "Još nema pravila dozvola.")));
    } else {
      rules.forEach(function (r) {
        r = r || {};
        var act = String(r.action || "*");
        var res = String(r.resource || "*");
        var eff = String(r.effect || "ask").toLowerCase();
        if (eff !== "allow" && eff !== "ask" && eff !== "deny") eff = "ask";
        var row = el("div", "perm-rule-row");
        row.appendChild(el("code", "perm-rule-action", act));
        row.appendChild(el("code", "perm-rule-resource", res));
        /* PERM_RULE_SCOPE_UI_V1: show scope badge and remove from its own scope. */
        if (r.scope === "project" || r.scope === "global") {
          row.appendChild(el("span", "perm-rule-scope", r.scope));
        }
        row.appendChild(el("span", "perm-rule-effect " + eff, eff));
        if (r.parse_error) {
          row.appendChild(el("span", "perm-rule-parse-err", "parse error: " + String(r.parse_error)));
        } else {
          var btn = el("button", "perm-rule-remove", _uiT("Remove", "Ukloni"));
          btn.type = "button";
          btn.addEventListener("click", function () {
            if (!window.confirm("Remove rule " + act + " " + res + "?")) return;
            btn.disabled = true;
            _permRuleSetStatus(_uiT("Removing…", "Uklanjam…"), false);
            _permPost("/permissions/rules", { action: "remove", perm_action: act, resource: res, scope: (r.scope === "global" || r.scope === "project") ? r.scope : "all" }).then(function (rj) {
              if (!rj || rj.ok === false) {
                var er = new Error((rj && rj.err) || "failed");
                er.body = rj || null;
                throw er;
              }
              if (Number(rj.removed || 0) <= 0) {
                var e0 = new Error(_uiT("Rule not removed (edit the file manually)", "Pravilo nije uklonjeno (uredi fajl ručno)"));
                e0.body = rj || null;
                throw e0;
              }
              _permRulesLoad(sec, _uiT("Removed rule: ", "Uklonjeno pravilo: ") + act + " " + res);
            }).catch(function (e) {
              btn.disabled = false;
              _permRuleSetStatus(_permRuleErrText(e), true);
            });
          });
          row.appendChild(btn);
        }
        list.appendChild(row);
      });
    }
    if (notice) _permRuleSetStatus(notice, false);
    else _permRuleSetStatus("", false);
  }
  function _permRulesLoad(sec, notice) {
    if (!sec || !sec.isConnected) return;
    var mySeq = ++_permRuleSeq;
    var list = sec.querySelector ? sec.querySelector("#permRulesList") : null;
    if (!list) return;
    _permRuleSetStatus(_uiT("Loading rules…", "Učitavam pravila…"), false);
    _permPost("/permissions/rules", { action: "list" }).then(function (j) {
      if (mySeq !== _permRuleSeq || !sec.isConnected) return;
      if (!j || j.ok === false) {
        var er = new Error((j && j.err) || "failed");
        er.body = j || null;
        throw er;
      }
      _permRulesRender(sec, j, notice);
    }).catch(function (e) {
      if (mySeq !== _permRuleSeq || !sec.isConnected) return;
      if (list) {
        list.textContent = "";
        list.appendChild(el("p", "diff-info perm-rules-empty err", _permRuleErrText(e)));
      }
      _permRuleSetStatus(_permRuleErrText(e), true);
    });
  }
  function _permRulesEditor() {
    var sec = el("div", "perm-section perm-rules-editor");
    sec.appendChild(el("h3", null, _uiT("Permission rules (rules.json)", "Pravila dozvola (rules.json)")));
    var st = el("div", "perm-status perm-rule-status", "");
    st.id = "permRuleStatus";
    st.setAttribute("role", "status");
    st.setAttribute("aria-live", "polite");
    sec.appendChild(st);
    var list = el("div", "perm-rules-list");
    list.id = "permRulesList";
    sec.appendChild(list);
    var form = el("div", "perm-rules-form");
    var aInp = el("select", "perm-rule-input");
    aInp.id = "permRuleAction";
    aInp.setAttribute("aria-label", _uiT("Rule action", "Akcija pravila"));
    ["*", "tool", "shell", "edit", "read", "webfetch", "websearch", "subagent", "skill", "mcp"].forEach(function (a) {
      var aop = el("option", null, a);
      aop.value = a;
      aInp.appendChild(aop);
    });
    aInp.value = "*";
    var rInp = el("input", "perm-rule-input");
    rInp.id = "permRuleResource";
    rInp.type = "text";
    rInp.autocomplete = "off";
    rInp.spellcheck = false;
    rInp.placeholder = "* or pattern e.g. git *";
    rInp.setAttribute("aria-label", _uiT("Rule resource pattern", "Obrazac resursa pravila"));
    var eSel = el("select", "perm-rule-select");
    eSel.id = "permRuleEffect";
    eSel.setAttribute("aria-label", _uiT("Rule effect", "Efekat pravila"));
    [["allow", "allow"], ["ask", "ask"], ["deny", "deny"]].forEach(function (o) {
      var op = el("option", null, o[1]);
      op.value = o[0];
      eSel.appendChild(op);
    });
    eSel.value = "ask";
    var sSel = el("select", "perm-rule-select");
    sSel.id = "permRuleScope";
    sSel.setAttribute("aria-label", _uiT("Rule scope", "Obim pravila"));
    [["project", _uiT("project", "projekat")], ["global", _uiT("global", "globalno")]].forEach(function (o) {
      var op = el("option", null, o[1]);
      op.value = o[0];
      sSel.appendChild(op);
    });
    sSel.value = "project";
    var addBtn = el("button", "btn primary perm-rule-add-btn", _uiT("Add rule", "Dodaj pravilo"));
    addBtn.type = "button";
    addBtn.id = "permRuleAddBtn";
    function doAdd() {
      var act = String(aInp.value || "").trim() || "*";
      var res = String(rInp.value || "").trim() || "*";
      var eff = eSel.value || "ask";
      var sc = sSel.value || "project";
      addBtn.disabled = true;
      aInp.disabled = true;
      rInp.disabled = true;
      eSel.disabled = true;
      sSel.disabled = true;
      _permRuleSetStatus(_uiT("Adding rule…", "Dodajem pravilo…"), false);
      _permPost("/permissions/rules", { action: "add", perm_action: act, resource: res, effect: eff, scope: sc }).then(function (j) {
        if (!j || j.ok === false) {
          var er = new Error((j && j.err) || "failed");
          er.body = j || null;
          throw er;
        }
        aInp.value = "*";
        rInp.value = "";
        addBtn.disabled = false;
        aInp.disabled = false;
        rInp.disabled = false;
        eSel.disabled = false;
        sSel.disabled = false;
        _permRulesLoad(sec, _uiT("Rule added: ", "Pravilo dodano: ") + act + " " + res + " (" + eff + ")");
      }).catch(function (e) {
        addBtn.disabled = false;
        aInp.disabled = false;
        rInp.disabled = false;
        eSel.disabled = false;
        sSel.disabled = false;
        _permRuleSetStatus(_permRuleErrText(e), true);
      });
    }
    addBtn.addEventListener("click", doAdd);
    aInp.addEventListener("keydown", function (ev) {
      if (ev.key === "Enter") { ev.preventDefault(); doAdd(); }
    });
    rInp.addEventListener("keydown", function (ev) {
      if (ev.key === "Enter") { ev.preventDefault(); doAdd(); }
    });
    form.appendChild(aInp);
    form.appendChild(rInp);
    form.appendChild(eSel);
    form.appendChild(sSel);
    form.appendChild(addBtn);
    sec.appendChild(form);
    return sec;
  }
  /* SKILLS_UI_V1: Settings > Skills (list, view, create, delete).
     Endpoints: GET /skills/list, GET /skills/get, POST /skills/create, POST /skills/delete.
     Server data is rendered only via el()/textContent; nothing here executes a skill body. */
  var _skillsNotice = "";
  function _skillsErrText(e) {
    if (!e) return "Request failed";
    if (e.body && e.body.err) return String(e.body.err);
    if (e.timeout) return "Request timed out";
    return String(e.message || e);
  }
  function _skillsPost(url, payload) {
    return fetchJSON(url, {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload), timeout: 10000
    });
  }
  function _skillsCwd() {
    try { return localStorage.getItem("gama.term.cwd") || ""; } catch (e) { return ""; }
  }
  function _skillsSetStatus(msg, isErr) {
    var st = $("skillsStatus");
    if (st) {
      st.textContent = String(msg || "");
      st.classList.toggle("err", !!isErr);
      st.classList.toggle("ok", !isErr);
    }
    var meta = $("skillsMeta");
    if (meta && isErr) meta.textContent = String(msg || "").slice(0, 160);
  }
  function _skillsMetaText(d) {
    var skills = Array.isArray(d && d.skills) ? d.skills : [];
    var count = (d && d.count != null) ? Number(d.count) : skills.length;
    var dirs = Array.isArray(d && d.dirs) ? d.dirs : [];
    var parts = dirs.map(function (x) {
      x = x || {};
      return String(x.source || "?") + ": " + String(x.path || "");
    });
    var txt = count + (count === 1 ? " skill" : " skills");
    if (parts.length) txt += " · " + parts.join(" · ");
    return txt.slice(0, 400);
  }
  function loadSkillsPanel() {
    var body = $("skillsBody"), meta = $("skillsMeta");
    if (!body) return;
    var seq = ++_mcpSeq;
    body.textContent = "";
    if (meta) meta.textContent = "";
    if (!token()) { body.appendChild(el("p", "diff-info", _mt("noToken"))); return; }
    body.appendChild(el("p", "diff-info", _mt("loading")));
    fetchJSON("/skills/list?cwd=" + encodeURIComponent(_skillsCwd()), { timeout: 10000 }).then(function (d) {
      if (seq !== _mcpSeq) return;
      if (!d || d.ok === false) {
        var er = new Error((d && d.err) || "failed");
        er.body = d || null;
        throw er;
      }
      _renderSkillsPanel(d, body, meta);
    }).catch(function (e) {
      if (seq !== _mcpSeq) return;
      body.textContent = "";
      var msg = (e && e.body && e.body.err) ? String(e.body.err) : _mcpErrText(e);
      body.appendChild(el("p", "diff-info skills-status err", msg));
      if (meta) meta.textContent = "Load failed";
    });
  }
  function _skillsView(name, detail) {
    if (!detail) return;
    detail.hidden = false;
    detail.textContent = "";
    detail.appendChild(el("p", "diff-info", _mt("loading")));
    fetchJSON("/skills/get?name=" + encodeURIComponent(name) + "&cwd=" + encodeURIComponent(_skillsCwd()), { timeout: 10000 }).then(function (j) {
      if (!j || j.ok === false) {
        var er = new Error((j && j.err) || "failed");
        er.body = j || null;
        throw er;
      }
      detail.textContent = "";
      var head = el("div", "skills-detail-head");
      head.appendChild(el("h3", "skills-detail-title", String(j.name || name)));
      var closeBtn = el("button", "skills-detail-close", "Close");
      closeBtn.type = "button";
      closeBtn.setAttribute("aria-label", "Close skill preview");
      closeBtn.addEventListener("click", function () {
        detail.textContent = "";
        detail.hidden = true;
      });
      head.appendChild(closeBtn);
      detail.appendChild(head);
      if (j.description) detail.appendChild(el("p", "skills-detail-desc", String(j.description)));
      var metaLines = [];
      if (j.source) metaLines.push("source: " + String(j.source));
      if (j.model) metaLines.push("model: " + String(j.model));
      if (Array.isArray(j.tools) && j.tools.length) metaLines.push("tools: " + j.tools.map(String).join(", "));
      if (j.path) metaLines.push("path: " + String(j.path));
      if (metaLines.length) detail.appendChild(el("div", "diff-info skills-detail-meta", metaLines.join(" · ")));
      if (Array.isArray(j.injection_warnings) && j.injection_warnings.length) {
        detail.appendChild(el("p", "diff-info skills-injection-warn err", "Injection warning: " + j.injection_warnings.slice(0, 4).join("; ")));
      }
      detail.appendChild(el("pre", "skills-detail-body", String(j.body == null ? "" : j.body)));
    }).catch(function (e) {
      detail.textContent = "";
      var msg = (e && e.body && e.body.err) ? String(e.body.err) : _skillsErrText(e);
      detail.appendChild(el("p", "skills-status err", msg));
    });
  }
  function _skillsDelete(sk, btn) {
    var name = String(sk.name || "");
    if (sk.source !== "user" && sk.source !== "project") return;
    var q = "Delete skill " + name + "?";
    if (!window.confirm(q)) return;
    btn.disabled = true;
    _skillsSetStatus("Deleting: " + name, false);
    _skillsPost("/skills/delete", { name: name, scope: sk.source, cwd: _skillsCwd() }).then(function (j) {
      if (!j || j.ok === false) {
        var er = new Error((j && j.err) || "failed");
        er.body = j || null;
        throw er;
      }
      _skillsNotice = "Deleted: " + String(j.name || name);
      loadSkillsPanel();
    }).catch(function (e) {
      btn.disabled = false;
      _skillsSetStatus("Delete error: " + _skillsErrText(e), true);
    });
  }
  function _skillsNewForm() {
    var det = el("details", "skills-new");
    det.appendChild(el("summary", null, "New skill"));
    var form = el("div", "skills-new-form");
    function field(labelText, node) {
      var lab = el("label", null, labelText);
      if (node.id) lab.setAttribute("for", node.id);
      form.appendChild(lab);
      form.appendChild(node);
    }
    var inpName = el("input");
    inpName.id = "skillNewName";
    inpName.type = "text";
    inpName.autocomplete = "off";
    inpName.spellcheck = false;
    inpName.placeholder = "my-skill";
    field("Name", inpName);
    var inpDesc = el("input");
    inpDesc.id = "skillNewDesc";
    inpDesc.type = "text";
    inpDesc.autocomplete = "off";
    inpDesc.spellcheck = false;
    inpDesc.placeholder = "Short description";
    field("Description", inpDesc);
    var selScope = el("select");
    selScope.id = "skillNewScope";
    [["user", "User (~/.gamacode/skills)"], ["project", "Project (.gama/skills)"]].forEach(function (o) {
      var op = el("option", null, o[1]);
      op.value = o[0];
      selScope.appendChild(op);
    });
    selScope.value = "user";
    field("Scope", selScope);
    var txtBody = el("textarea");
    txtBody.id = "skillNewBody";
    txtBody.rows = 8;
    txtBody.spellcheck = false;
    txtBody.placeholder = "Skill instructions (markdown)";
    field("Body", txtBody);
    var actions = el("div", "skills-new-actions");
    var createBtn = el("button", "btn primary skills-create-btn", "Create skill");
    createBtn.type = "button";
    createBtn.id = "skillNewCreate";
    var statusEl = el("span", "skills-status", "");
    statusEl.id = "skillsStatus";
    statusEl.setAttribute("role", "status");
    statusEl.setAttribute("aria-live", "polite");
    actions.appendChild(createBtn);
    actions.appendChild(statusEl);
    form.appendChild(actions);
    createBtn.addEventListener("click", function () {
      var name = String(inpName.value || "").trim();
      var desc = String(inpDesc.value || "").trim();
      var body = String(txtBody.value || "");
      var scope = selScope.value === "project" ? "project" : "user";
      if (!name) {
        _skillsSetStatus("Enter a skill name", true);
        try { inpName.focus(); } catch (eF) {}
        return;
      }
      createBtn.disabled = true;
      _skillsSetStatus("Creating…", false);
      _skillsPost("/skills/create", {
        name: name, description: desc, body: body, scope: scope, cwd: _skillsCwd()
      }).then(function (j) {
        if (!j || j.ok === false) {
          var er = new Error((j && j.err) || "failed");
          er.body = j || null;
          throw er;
        }
        inpName.value = "";
        inpDesc.value = "";
        txtBody.value = "";
        selScope.value = "user";
        _skillsNotice = "Created: " + String(j.name || name) + " (" + String(j.scope || scope) + ")";
        loadSkillsPanel();
      }).catch(function (e) {
        createBtn.disabled = false;
        _skillsSetStatus("Create error: " + _skillsErrText(e), true);
      });
    });
    det.appendChild(form);
    return det;
  }
  function _renderSkillsPanel(d, body, meta) {
    body.textContent = "";
    var skills = Array.isArray(d.skills) ? d.skills : [];
    var dirs = Array.isArray(d.dirs) ? d.dirs : [];
    var panel = el("div", "skills-panel");
    panel.appendChild(_skillsNewForm());
    var detail = el("div", "skills-detail");
    detail.id = "skillsDetail";
    detail.hidden = true;
    panel.appendChild(detail);
    var list = el("div", "skills-list");
    if (!skills.length) {
      list.appendChild(el("p", "diff-info", "No skills found"));
    }
    skills.forEach(function (sk) {
      sk = sk || {};
      var src = String(sk.source || "");
      var name = String(sk.name || "");
      var row = el("div", "skills-row");
      var main = el("div", "skills-main");
      var top = el("div", "skills-row-top");
      top.appendChild(el("span", "skills-name", name));
      top.appendChild(el("span", "skills-badge skills-badge-" + (src || "other"), src || "?"));
      main.appendChild(top);
      if (sk.description) main.appendChild(el("div", "skills-desc", String(sk.description)));
      var sub = [];
      if (sk.path) sub.push(String(sk.path));
      if (sk.bytes != null) sub.push(String(sk.bytes) + " B");
      if (sub.length) main.appendChild(el("div", "skills-row-meta", sub.join(" · ")));
      row.appendChild(main);
      var acts = el("div", "skills-actions");
      var viewBtn = el("button", "skills-view-btn", "View");
      viewBtn.type = "button";
      viewBtn.addEventListener("click", function () { _skillsView(name, detail); });
      acts.appendChild(viewBtn);
      var delBtn = el("button", "skills-del-btn", "Delete");
      delBtn.type = "button";
      if (src === "user" || src === "project") {
        delBtn.addEventListener("click", function () { _skillsDelete(sk, delBtn); });
      } else {
        delBtn.disabled = true;
        delBtn.title = "Read-only (" + (src || "env") + ") skill cannot be deleted here";
      }
      acts.appendChild(delBtn);
      row.appendChild(acts);
      list.appendChild(row);
    });
    panel.appendChild(list);
    if (dirs.length) {
      var dirsBox = el("div", "skills-dirs");
      dirsBox.appendChild(el("h3", null, "Skill directories"));
      dirs.forEach(function (x) {
        x = x || {};
        dirsBox.appendChild(el("div", "skills-dir-row",
          String(x.source || "?") + ": " + String(x.path || "")));
      });
      panel.appendChild(dirsBox);
    }
    body.appendChild(panel);
    if (meta) meta.textContent = _skillsMetaText(d);
    if (_skillsNotice) {
      _skillsSetStatus(_skillsNotice, false);
      _skillsNotice = "";
    }
  }
  /* MEMORY_UI_V1: Settings > Memory (list/search/view/edit/new/delete).
     Endpoints: GET /memory/list, GET /memory/search, GET /memory/get,
     POST /memory/save, POST /memory/delete. Server content rendered via el()/textContent only. */
  var _memNotice = null;
  var _memSearchTimer = null;
  var _memSeq = 0;
  var _memOpenSeq = 0;
  function _memErrText(e) {
    if (e && e.body && e.body.err) return String(e.body.err).slice(0, 240);
    if (e && e.status === 403) return "Admin/owner token required";
    return _mcpErrText(e);
  }
  function _memPost(url, payload) {
    return fetchJSON(url, {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload), timeout: 15000
    });
  }
  function _memKb(bytes) {
    return (Math.max(0, Number(bytes) || 0) / 1024).toFixed(1) + " KB";
  }
  function _memSetStatus(id, msg, isErr) {
    var st = $(id);
    if (!st) return;
    st.textContent = String(msg || "");
    st.classList.toggle("err", !!isErr);
    st.classList.toggle("ok", !isErr && !!msg);
  }
  function _memDelete(name, btn) {
    var q = "Delete memory topic " + name + "? (moves to trash)";
    if (!window.confirm(q)) return;
    if (btn) { btn.disabled = true; btn.setAttribute("aria-busy", "true"); }
    _memPost("/memory/delete", { topic: name, confirm: true }).then(function (j) {
      if (!j || j.ok === false) {
        var er = new Error((j && j.err) || "failed");
        er.body = j || null;
        throw er;
      }
      _memNotice = { msg: "Deleted: " + String(j.name || name) + " (moved to trash)", err: false };
      try { showToast("Deleted: " + name, { ms: 1800 }); } catch (eT) {}
      loadMemoryPanel();
    }).catch(function (e) {
      if (btn) { btn.disabled = false; btn.removeAttribute("aria-busy"); }
      _memSetStatus("memStatus", _memErrText(e), true);
      var meta = $("memMeta");
      if (meta) meta.textContent = _memErrText(e).slice(0, 160);
    });
  }
  function _memOpen(name, body) {
    var _myMemOpen = ++_memOpenSeq;
    var ed = $("memEditor");
    if (!ed) {
      ed = el("div", "mem-editor");
      ed.id = "memEditor";
      if (body) body.appendChild(ed);
    }
    ed.hidden = false;
    ed.textContent = "";
    ed.appendChild(el("p", "diff-info", _mt("loading")));
    fetchJSON("/memory/get?topic=" + encodeURIComponent(name), { timeout: 10000 }).then(function (j) {
      if (_myMemOpen !== _memOpenSeq) return;
      if (!j || j.ok === false) {
        var er = new Error((j && j.err) || "failed");
        er.body = j || null;
        throw er;
      }
      ed.textContent = "";
      var head = el("div", "mem-editor-head");
      head.appendChild(el("h3", "mem-editor-title", String(j.name || name)));
      var closeBtn = el("button", "mem-editor-close", "Close");
      closeBtn.type = "button";
      closeBtn.setAttribute("aria-label", "Close memory editor");
      head.appendChild(closeBtn);
      ed.appendChild(head);
      var metaBits = [_memKb(j.bytes)];
      if (j.mtime) metaBits.push("updated " + relTime(j.mtime) + " ago");
      ed.appendChild(el("div", "diff-info mem-editor-meta", metaBits.join(" · ")));
      if (Array.isArray(j.injection_warnings) && j.injection_warnings.length) {
        ed.appendChild(el("p", "diff-info mem-injection-warn err", "Injection warning: " + j.injection_warnings.slice(0, 4).join("; ")));
      }
      var ta = el("textarea", "mem-editor-textarea");
      ta.id = "memEditContent";
      ta.rows = 14;
      ta.spellcheck = false;
      ta.setAttribute("aria-label", "Memory content for " + name);
      var origContent = String(j.content == null ? "" : j.content);
      ta.value = String(origContent);
      ed.appendChild(ta);
      var acts = el("div", "mem-editor-actions");
      var modeSel = el("select", "mem-mode-select");
      modeSel.id = "memEditMode";
      modeSel.setAttribute("aria-label", "Save mode");
      [["replace", "Replace"], ["append", "Append"]].forEach(function (o) {
        var op = el("option", null, o[1]);
        op.value = o[0];
        modeSel.appendChild(op);
      });
      modeSel.value = "replace";
      modeSel.addEventListener("change", function () {
        /* MEMORY_UI_APPEND_V1: append mode edits only the NEW text, never the full file */
        if (modeSel.value === "append") {
          ta.value = "";
          ta.placeholder = "Text to append";
        } else {
          ta.value = String(origContent);
          ta.placeholder = "";
        }
      });
      var saveBtn = el("button", "btn primary mem-editor-save", "Save");
      saveBtn.type = "button";
      saveBtn.id = "memEditSave";
      var statusEl = el("span", "mem-status", "");
      statusEl.id = "memEditStatus";
      statusEl.setAttribute("role", "status");
      statusEl.setAttribute("aria-live", "polite");
      acts.appendChild(modeSel);
      acts.appendChild(saveBtn);
      acts.appendChild(statusEl);
      ed.appendChild(acts);
      closeBtn.addEventListener("click", function () {
        _memOpenSeq++;
        ed.textContent = "";
        ed.hidden = true;
      });
      saveBtn.addEventListener("click", function () {
        if (saveBtn.disabled) return;
        saveBtn.disabled = true;
        saveBtn.setAttribute("aria-busy", "true");
        _memSetStatus("memEditStatus", "Saving…", false);
        var mode = (modeSel.value === "append") ? "append" : "replace";
        _memPost("/memory/save", {
          topic: name, content: String(ta.value || ""), mode: mode, backup: true
        }).then(function (j2) {
          if (!j2 || j2.ok === false) {
            var er = new Error((j2 && j2.err) || "failed");
            er.body = j2 || null;
            throw er;
          }
          _memNotice = { msg: "Saved: " + String(j2.name || name), err: false };
          try { showToast("Saved: " + String(j2.name || name), { ms: 1800 }); } catch (eT2) {}
          loadMemoryPanel();
        }).catch(function (e) {
          saveBtn.disabled = false;
          saveBtn.removeAttribute("aria-busy");
          _memSetStatus("memEditStatus", _memErrText(e), true);
          var mm = $("memMeta");
          if (mm) mm.textContent = _memErrText(e).slice(0, 160);
        });
      });
    }).catch(function (e) {
      if (_myMemOpen !== _memOpenSeq) return;
      ed.textContent = "";
      ed.hidden = false;
      ed.appendChild(el("p", "mem-status err", _memErrText(e)));
    });
  }
  function _memNewForm() {
    var det = el("details", "mem-new");
    det.appendChild(el("summary", null, "New memory topic"));
    var form = el("div", "mem-new-form");
    var labName = el("label", null, "Topic");
    labName.setAttribute("for", "memNewName");
    form.appendChild(labName);
    var inpName = el("input");
    inpName.id = "memNewName";
    inpName.type = "text";
    inpName.autocomplete = "off";
    inpName.spellcheck = false;
    inpName.placeholder = "topic-name";
    form.appendChild(inpName);
    var labContent = el("label", null, "Content");
    labContent.setAttribute("for", "memNewContent");
    form.appendChild(labContent);
    var ta = el("textarea");
    ta.id = "memNewContent";
    ta.rows = 8;
    ta.spellcheck = false;
    ta.placeholder = "Memory content (markdown)";
    form.appendChild(ta);
    var acts = el("div", "mem-new-actions");
    var saveBtn = el("button", "btn primary mem-new-save", "Save topic");
    saveBtn.type = "button";
    saveBtn.id = "memNewSave";
    var statusEl = el("span", "mem-status", "");
    statusEl.id = "memNewStatus";
    statusEl.setAttribute("role", "status");
    statusEl.setAttribute("aria-live", "polite");
    acts.appendChild(saveBtn);
    acts.appendChild(statusEl);
    form.appendChild(acts);
    saveBtn.addEventListener("click", function () {
      var name = String(inpName.value || "").trim();
      var content = String(ta.value || "");
      if (!name) {
        _memSetStatus("memNewStatus", "Enter a topic name", true);
        try { inpName.focus(); } catch (eF) {}
        return;
      }
      if (!content.trim()) {
        _memSetStatus("memNewStatus", "Enter memory content", true);
        try { ta.focus(); } catch (eF2) {}
        return;
      }
      saveBtn.disabled = true;
      saveBtn.setAttribute("aria-busy", "true");
      _memSetStatus("memNewStatus", "Saving…", false);
      _memPost("/memory/save", { topic: name, content: content, mode: "replace", backup: true }).then(function (j) {
        if (!j || j.ok === false) {
          var er = new Error((j && j.err) || "failed");
          er.body = j || null;
          throw er;
        }
        inpName.value = "";
        ta.value = "";
        _memNotice = { msg: "Saved: " + String(j.name || name), err: false };
        try { showToast("Saved: " + String(j.name || name), { ms: 1800 }); } catch (eT3) {}
        loadMemoryPanel();
      }).catch(function (e) {
        saveBtn.disabled = false;
        saveBtn.removeAttribute("aria-busy");
        _memSetStatus("memNewStatus", _memErrText(e), true);
        var mm = $("memMeta");
        if (mm) mm.textContent = _memErrText(e).slice(0, 160);
      });
    });
    det.appendChild(form);
    return det;
  }
  function _memRenderTopics(topics, body) {
    var list = el("div", "mem-list");
    if (!topics.length) {
      list.appendChild(el("p", "diff-info", "No memory topics yet."));
      return list;
    }
    topics.forEach(function (t) {
      t = t || {};
      var name = String(t.name || "");
      if (!name) return;
      var row = el("div", "mem-row");
      row.setAttribute("data-mem-topic", name);
      var main = el("div", "mem-main");
      main.appendChild(el("span", "mem-name", name));
      var bits = [_memKb(t.bytes)];
      if (t.mtime) bits.push(relTime(t.mtime));
      main.appendChild(el("div", "mem-row-meta", bits.join(" · ")));
      main.addEventListener("click", function () { _memOpen(name, body); });
      row.appendChild(main);
      var acts = el("div", "mem-actions");
      var editBtn = el("button", "mem-edit-btn", "Edit");
      editBtn.type = "button";
      editBtn.setAttribute("aria-label", "Edit " + name);
      editBtn.addEventListener("click", function (ev) {
        if (ev) ev.stopPropagation();
        _memOpen(name, body);
      });
      acts.appendChild(editBtn);
      var delBtn = el("button", "mem-del-btn", "Delete");
      delBtn.type = "button";
      delBtn.setAttribute("aria-label", "Delete " + name);
      delBtn.addEventListener("click", function (ev) {
        if (ev) ev.stopPropagation();
        _memDelete(name, delBtn);
      });
      acts.appendChild(delBtn);
      row.appendChild(acts);
      list.appendChild(row);
    });
    return list;
  }
  function _memRenderHits(hits, body) {
    var list = el("div", "mem-list");
    if (!hits.length) {
      list.appendChild(el("p", "diff-info", "No matching memory topics."));
      return list;
    }
    hits.forEach(function (h) {
      h = h || {};
      var name = String(h.name || "");
      var row = el("div", "mem-row mem-hit");
      var main = el("div", "mem-main");
      var top = el("div", "mem-hit-top");
      top.appendChild(el("span", "mem-name", name));
      if (h.line != null) top.appendChild(el("span", "mem-badge", "line " + String(h.line)));
      main.appendChild(top);
      if (h.excerpt) main.appendChild(el("div", "mem-excerpt", String(h.excerpt)));
      row.appendChild(main);
      var acts = el("div", "mem-actions");
      var viewBtn = el("button", "mem-edit-btn", "View");
      viewBtn.type = "button";
      viewBtn.setAttribute("aria-label", "View " + name);
      viewBtn.addEventListener("click", function () { _memOpen(name, body); });
      acts.appendChild(viewBtn);
      row.appendChild(acts);
      list.appendChild(row);
    });
    return list;
  }
  function loadMemoryPanel() {
    var body = $("memBody"), meta = $("memMeta");
    if (!body) return;
    var seq = ++_memSeq;
    if (!token()) {
      body.textContent = "";
      if (meta) meta.textContent = "";
      body.appendChild(el("p", "diff-info", _mt("noToken")));
      return;
    }
    if (meta) meta.textContent = "";
    var statusEl = $("memStatus");
    /* MEMORY_UI_SEARCH_KEEP_V1: stable skeleton — list refresh must not wipe editor/new form */
    if (!statusEl || !$("memListWrap") || !$("memNewName") || !$("memEditor")) {
      body.textContent = "";
      statusEl = el("div", "mem-status", "");
      statusEl.id = "memStatus";
      statusEl.setAttribute("role", "status");
      statusEl.setAttribute("aria-live", "polite");
      body.appendChild(statusEl);
      body.appendChild(_memNewForm());
      var ed0 = el("div", "mem-editor");
      ed0.id = "memEditor";
      ed0.hidden = true;
      body.appendChild(ed0);
      var lw0 = el("div", "mem-list-wrap");
      lw0.id = "memListWrap";
      body.appendChild(lw0);
    }
    if (_memNotice) {
      statusEl.textContent = String(_memNotice.msg || "");
      statusEl.classList.toggle("err", !!_memNotice.err);
      statusEl.classList.toggle("ok", !_memNotice.err && !!_memNotice.msg);
      _memNotice = null;
    } else if (statusEl) {
      statusEl.textContent = "";
      statusEl.classList.remove("err", "ok");
    }
    var lw = $("memListWrap");
    if (lw) { lw.textContent = ""; lw.appendChild(el("p", "diff-info", _mt("loading"))); }
    var q = "";
    try { q = String(($("memSearchInput") && $("memSearchInput").value) || "").trim(); } catch (eQ) {}
    var req = q
      ? fetchJSON("/memory/search?q=" + encodeURIComponent(q) + "&limit=20", { timeout: 10000 })
      : fetchJSON("/memory/list", { timeout: 10000 });
    req.then(function (d) {
      if (seq !== _memSeq) return;
      if (!d || d.ok === false) {
        var er = new Error((d && d.err) || "failed");
        er.body = d || null;
        throw er;
      }
      var lw2 = $("memListWrap");
      if (!lw2) return;
      lw2.textContent = "";
      if (q) {
        var hits = Array.isArray(d.hits) ? d.hits : [];
        lw2.appendChild(_memRenderHits(hits, body));
        var hc = (d.count != null) ? Number(d.count) : hits.length;
        if (meta) meta.textContent = hc + (hc === 1 ? " result" : " results") + " for \"" + q + "\"";
      } else {
        var topics = Array.isArray(d.topics) ? d.topics : [];
        lw2.appendChild(_memRenderTopics(topics, body));
        var tc = (d.count != null) ? Number(d.count) : topics.length;
        if (meta) meta.textContent = tc + (tc === 1 ? " topic" : " topics") + " · " + fmtTime(Date.now());
      }
    }).catch(function (e) {
      if (seq !== _memSeq) return;
      var lw3 = $("memListWrap");
      if (lw3) {
        lw3.textContent = "";
        lw3.appendChild(el("p", "diff-info mem-status err", _memErrText(e)));
      }
      if (meta) meta.textContent = "Load failed";
    });
  }
  /* SCHEDULE_UI_V1 (2026-12-30): Settings > Automation — scheduled jobs via GAMACODE /schedule.
     GET /schedule list, POST /schedule {action:add|pause|resume|remove|run_now}.
     All server/user content rendered via el()/textContent only. */
  /* SCHED_EDIT_UI_V1: edit existing scheduled jobs via action:"edit". */
  var _schedSeq = 0;
  var _schedNotice = null;
  var _schedPending = false;
  var _schedEditing = "";
  function _schedResetForm() {
    _schedEditing = "";
    try {
      ["schedNewName", "schedNewText", "schedNewEvery", "schedNewCron", "schedNewAt"].forEach(function (id) {
        var elx = $(id); if (elx) elx.value = "";
      });
    } catch (eClr) {}
    var btn = $("schedNewCreate");
    if (btn) { btn.textContent = "Create job"; btn.disabled = false; btn.removeAttribute("aria-busy"); }
    var cx = $("schedEditCancel");
    if (cx) cx.hidden = true;
    _schedSetStatus("", false);
  }
  function _schedErrText(e) {
    if (e && e.body && e.body.err) return String(e.body.err).slice(0, 240);
    if (e && e.status === 403) return "Admin/owner token required";
    return _mcpErrText(e);
  }
  function _schedPost(payload) {
    return fetchJSON("/schedule", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload), timeout: 15000
    });
  }
  function _schedSetStatus(msg, isErr) {
    var st = $("schedStatus");
    if (!st) return;
    st.textContent = String(msg || "");
    st.classList.toggle("err", !!isErr);
    st.classList.toggle("ok", !isErr && !!msg);
  }
  function _schedTrunc(s, n) {
    s = String(s == null ? "" : s);
    return s.length > n ? s.slice(0, n) + "…" : s;
  }
  function _schedDur(sec) {
    var s = Math.max(0, Math.round(Number(sec) || 0));
    if (s < 60) return s + "s";
    if (s < 3600) return Math.round(s / 60) + "m";
    if (s < 86400) {
      var h = Math.floor(s / 3600), m = Math.round((s % 3600) / 60);
      return h + "h" + (m ? " " + m + "m" : "");
    }
    var d = Math.floor(s / 86400), hh = Math.round((s % 86400) / 3600);
    return d + "d" + (hh ? " " + hh + "h" : "");
  }
  function _schedWhen(job) {
    if (job.cron) return "cron: " + String(job.cron);
    if (job.at) return "at " + String(job.at);
    if (job.every_s !== undefined && job.every_s !== null && job.every_s !== "") return "every: " + String(job.every_s) + "s";
    if (job.event) return "event: " + String(job.event);
    return "—";
  }
  function _schedNext(job) {
    var inS = job.in_s;
    if ((inS === undefined || inS === null) && job.next_ts) inS = Number(job.next_ts) - (Date.now() / 1000);
    var bits = [];
    if (inS !== undefined && inS !== null && isFinite(Number(inS))) {
      var n = Number(inS);
      if (n <= 0) bits.push(job.enabled === false ? "paused" : "overdue");
      else bits.push("next in " + _schedDur(n));
    }
    if (job.next_ts) {
      try { bits.push(new Date(Number(job.next_ts) * 1000).toLocaleString()); } catch (eNd) {}
    }
    return bits.join(" · ");
  }
  function _schedNewForm() {
    var d = el("details", "sched-new");
    d.appendChild(el("summary", null, "New scheduled job"));
    var form = el("div", "sched-new-form");
    function addField(labelTxt, node) {
      var lb = el("label", null, labelTxt);
      lb.setAttribute("for", node.id);
      form.appendChild(lb);
      form.appendChild(node);
    }
    var nameIn = el("input", null);
    nameIn.id = "schedNewName"; nameIn.type = "text";
    nameIn.placeholder = "daily-report"; nameIn.autocomplete = "off"; nameIn.spellcheck = false;
    addField("Name", nameIn);
    var textIn = el("textarea", null);
    textIn.id = "schedNewText"; textIn.rows = 3; textIn.spellcheck = false;
    textIn.placeholder = "Task text (agent) — no destructive actions";
    addField("Task text", textIn);
    var everyIn = el("input", null);
    everyIn.id = "schedNewEvery"; everyIn.type = "text";
    everyIn.placeholder = "every seconds (min 60), e.g. 3600"; everyIn.autocomplete = "off"; everyIn.spellcheck = false;
    addField("Every (seconds)", everyIn);
    var cronIn = el("input", null);
    cronIn.id = "schedNewCron"; cronIn.type = "text";
    cronIn.placeholder = "or cron: 0 9 * * 1"; cronIn.autocomplete = "off"; cronIn.spellcheck = false;
    addField("Cron", cronIn);
    var atIn = el("input", null);
    atIn.id = "schedNewAt"; atIn.type = "text";
    atIn.placeholder = "or at ISO: 2026-12-31T09:00"; atIn.autocomplete = "off"; atIn.spellcheck = false;
    addField("At (ISO)", atIn);
    var acts = el("div", "sched-new-actions");
    var createBtn = el("button", "btn primary sched-create", "Create job");
    createBtn.id = "schedNewCreate"; createBtn.type = "button";
    acts.appendChild(createBtn);
    var cancelBtn = el("button", "btn sched-cancel", "Cancel edit");
    cancelBtn.id = "schedEditCancel"; cancelBtn.type = "button"; cancelBtn.hidden = true;
    acts.appendChild(cancelBtn);
    form.appendChild(acts);
    d.appendChild(form);
    createBtn.addEventListener("click", function () { _schedCreate(); });
    cancelBtn.addEventListener("click", function () { _schedResetForm(); });
    return d;
  }
  function _schedEnsure(body) {
    if ($("schedList") && $("schedNewName") && $("schedStatus")) return;
    body.textContent = "";
    var cards = el("div", "sched-cards");
    cards.id = "schedCards";
    body.appendChild(cards);
    var st = el("div", "sched-status", "");
    st.id = "schedStatus";
    st.setAttribute("role", "status");
    st.setAttribute("aria-live", "polite");
    body.appendChild(st);
    body.appendChild(_schedNewForm());
    var list = el("div", "sched-list");
    list.id = "schedList";
    body.appendChild(list);
  }
  function _schedCreate() {
    var nameIn = $("schedNewName"), textIn = $("schedNewText"), btn = $("schedNewCreate");
    var editing = _schedEditing || "";
    var name = editing || String((nameIn && nameIn.value) || "").trim();
    var text = String((textIn && textIn.value) || "").trim();
    if (!name || !text) {
      _schedSetStatus(editing ? "Task text is required." : "Name and task text are required.", true);
      return;
    }
    if (btn && btn.disabled) return;
    var payload = editing ? {action:"edit", name: name, text: text}
      : {action:"add", name: name, text: text};
    var ev = String((($("schedNewEvery") || {}).value) || "").trim();
    var cr = String((($("schedNewCron") || {}).value) || "").trim();
    var at = String((($("schedNewAt") || {}).value) || "").trim();
    var modeCount = (ev ? 1 : 0) + (cr ? 1 : 0) + (at ? 1 : 0);
    if (modeCount > 1) {
      _schedSetStatus("Use only one schedule mode: every_s, cron, or at.", true);
      return;
    }
    if (ev) {
      var n = parseInt(ev, 10);
      if (!isFinite(n) || String(n) !== ev || n < 60) {
        _schedSetStatus("every_s must be an integer >= 60 seconds.", true);
        return;
      }
      payload.every_s = n;
    }
    if (cr) {
      if (cr.split(/\s+/).length !== 5) {
        _schedSetStatus("cron must have 5 fields (min hour dom mon dow).", true);
        return;
      }
      payload.cron = cr;
    }
    if (at) {
      if (isNaN(Date.parse(at))) {
        _schedSetStatus("at must be an ISO date-time (e.g. 2026-12-31T09:00).", true);
        return;
      }
      payload.at = at;
    }
    if (btn) { btn.disabled = true; btn.setAttribute("aria-busy", "true"); }
    _schedPending = true;
    _schedSetStatus(editing ? "Saving…" : "Creating…", false);
    _schedPost(payload).then(function (j) {
      _schedPending = false;
      if (btn) { btn.disabled = false; btn.removeAttribute("aria-busy"); }
      if (!j || j.ok === false) {
        var er = new Error((j && j.err) || "failed");
        er.body = j || null;
        throw er;
      }
      var label = editing
        ? "Updated: " + String(j.name || name)
        : (j.dedup ? "Already exists: " : "Created: ") + String(j.name || j.id || name);
      _schedNotice = { msg: label, err: false };
      try { showToast(label, { ms: 1800 }); } catch (eT) {}
      _schedResetForm();
      loadSchedulesPanel();
    }).catch(function (e) {
      _schedPending = false;
      if (btn) { btn.disabled = false; btn.removeAttribute("aria-busy"); }
      var msg = _schedErrText(e);
      _schedSetStatus(msg, true);
      var meta = $("schedMeta");
      if (meta) meta.textContent = msg.slice(0, 160);
    });
  }
  function _schedDo(action, name, row) {
    if (_schedPending) return;
    var btns = row ? row.querySelectorAll("button") : [];
    for (var i = 0; i < btns.length; i++) { btns[i].disabled = true; }
    var payload = action === "pause" ? {action:"pause", name: name}
      : action === "resume" ? {action:"resume", name: name}
      : action === "run_now" ? {action:"run_now", name: name}
      : {action:"remove", name: name};
    _schedPending = true;
    _schedPost(payload).then(function (j) {
      _schedPending = false;
      if (!j || j.ok === false) {
        var er = new Error((j && j.err) || "failed");
        er.body = j || null;
        throw er;
      }
      var verb = action === "pause" ? "Paused: " : action === "resume" ? "Resumed: " : action === "run_now" ? "Started: " : "Removed: ";
      var label = verb + String(j.name || name);
      _schedNotice = { msg: label, err: false };
      try { showToast(label, { ms: 1800 }); } catch (eT2) {}
      loadSchedulesPanel();
    }).catch(function (e) {
      _schedPending = false;
      for (var k = 0; k < btns.length; k++) { btns[k].disabled = false; }
      var msg = _schedErrText(e);
      _schedSetStatus(msg, true);
      var meta = $("schedMeta");
      if (meta) meta.textContent = msg.slice(0, 160);
    });
  }
  function _schedRow(job) {
    var row = el("div", "sched-row");
    var nm = String(job.name || job.id || "(unnamed)");
    var hasName = !!(job.name || job.id);
    var isDone = String(job.status || "").toLowerCase() === "done";
    var active = job.enabled !== false && !isDone;
    var stTxt = isDone ? "done" : ((job.status === "running") ? "running" : (active ? "active" : "paused"));
    var head = el("div", "sched-row-head");
    head.appendChild(el("span", "sched-name", nm));
    head.appendChild(el("span", "sched-badge " + stTxt, stTxt));
    row.appendChild(head);
    var when = _schedWhen(job);
    var nextTxt = _schedNext(job);
    if (nextTxt) when += " · " + nextTxt;
    row.appendChild(el("div", "sched-when", when));
    if (job.text) row.appendChild(el("div", "sched-text", _schedTrunc(job.text, 160)));
    var metaBits = [];
    if (job.run_count !== undefined && job.run_count !== null) metaBits.push("runs: " + String(job.run_count));
    if (job.last_run) metaBits.push("last: " + fmtTime(Number(job.last_run) < 1e12 ? Number(job.last_run) * 1000 : Number(job.last_run)));
    if (job.last_run) metaBits.push(job.last_ok === false ? "last: failed" : "last: ok");
    if (job.tool) metaBits.push("tool: " + String(job.tool));
    if (metaBits.length) row.appendChild(el("div", "sched-row-meta", metaBits.join(" · ")));
    if (job.last_out) row.appendChild(el("div", "sched-last-out muted", _schedTrunc(job.last_out, 160)));
    var acts = el("div", "sched-actions");
    function mkBtn(label, cls, action, confirmQ) {
      var b = el("button", "sched-btn " + cls, label);
      b.type = "button";
      b.setAttribute("aria-label", label + " " + nm);
      b.addEventListener("click", function () {
        if (b.disabled) return;
        if (confirmQ && !window.confirm("Remove scheduled job " + nm + "?")) return;
        _schedDo(action, nm, row);
      });
      acts.appendChild(b);
      return b;
    }
    if (hasName) {
      var editBtn = el("button", "sched-btn sched-edit-btn", "Edit");
      editBtn.type = "button";
      editBtn.setAttribute("aria-label", "Edit " + nm);
      editBtn.addEventListener("click", function () {
        if (editBtn.disabled) return;
        _schedEditing = nm;
        var eName = $("schedNewName"), eText = $("schedNewText"), eEvery = $("schedNewEvery");
        var eCron = $("schedNewCron"), eAt = $("schedNewAt"), eBtn = $("schedNewCreate");
        if (eName) eName.value = nm;
        if (eText) eText.value = String(job.text || "");
        var evs = Number(job.every_s || 0);
        if (eEvery) eEvery.value = evs > 0 ? String(job.every_s) : "";
        if (eCron) eCron.value = String(job.cron || "");
        if (eAt) eAt.value = String(job.at || "");
        if (eBtn) eBtn.textContent = "Save changes";
        var cx = $("schedEditCancel");
        if (cx) cx.hidden = false;
        var det = eName && eName.closest ? eName.closest("details.sched-new") : null;
        if (!det) det = document.querySelector("details.sched-new");
        if (det) {
          det.open = true;
          try { det.scrollIntoView({ block: "nearest" }); } catch (eSv) {}
        }
        _schedSetStatus("Editing " + nm, false);
        if (eText && eText.focus) { try { eText.focus(); } catch (eFc) {} }
      });
      acts.appendChild(editBtn);
      if (active) mkBtn("Pause", "sched-pause", "pause", false);
      else if (!isDone) mkBtn("Resume", "sched-resume", "resume", false);
      mkBtn("Run now", "sched-run", "run_now", false);
      mkBtn("Remove", "sched-remove", "remove", true);
    }
    row.appendChild(acts);
    return row;
  }
  function loadSchedulesPanel() {
    var body = $("schedBody"), meta = $("schedMeta");
    if (!body) return;
    var seq = ++_schedSeq;
    if (!token()) {
      if ($("schedRefresh")) $("schedRefresh").removeAttribute("aria-busy");
      body.textContent = "";
      if (meta) meta.textContent = "";
      body.appendChild(el("p", "diff-info", _mt("noToken")));
      return;
    }
    _schedEnsure(body);
    if ($("schedRefresh")) $("schedRefresh").setAttribute("aria-busy", "true");
    if (meta) meta.textContent = _mt("loading");
    if (_schedNotice) {
      _schedSetStatus(_schedNotice.msg, _schedNotice.err);
      _schedNotice = null;
    } else {
      _schedSetStatus("", false);
    }
    var list = $("schedList");
    if (list) { list.textContent = ""; list.appendChild(el("p", "diff-info", _mt("loading"))); }
    fetchJSON("/schedule", { timeout: 12000 }).then(function (j) {
      if (seq !== _schedSeq) return;
      if ($("schedRefresh")) $("schedRefresh").removeAttribute("aria-busy");
      if (!j || j.ok === false) {
        var er = new Error((j && j.err) || "failed");
        er.body = j || null;
        throw er;
      }
      var jobs = Array.isArray(j.jobs) ? j.jobs : [];
      var activeCount = 0;
      jobs.forEach(function (jb) { if (jb && jb.enabled !== false) activeCount++; });
      var cards = $("schedCards");
      if (cards) {
        cards.textContent = "";
        cards.appendChild(_mcpCards([
          ["Jobs", (j.count != null) ? Number(j.count) : jobs.length],
          ["Running", j.running ? "yes" : "no"],
          ["Active", activeCount],
          ["Paused", jobs.length - activeCount]
        ]));
      }
      var lw = $("schedList");
      if (!lw) return;
      lw.textContent = "";
      if (!jobs.length) {
        lw.appendChild(el("p", "diff-info", "No scheduled jobs."));
      } else {
        jobs.forEach(function (jb) {
          if (jb && typeof jb === "object") lw.appendChild(_schedRow(jb));
        });
      }
      if (meta) meta.textContent = jobs.length + (jobs.length === 1 ? " job" : " jobs") + " · " + fmtTime(Date.now());
    }).catch(function (e) {
      if (seq !== _schedSeq) return;
      if ($("schedRefresh")) $("schedRefresh").removeAttribute("aria-busy");
      var lw3 = $("schedList");
      if (lw3) {
        lw3.textContent = "";
        lw3.appendChild(el("p", "diff-info sched-status err", _schedErrText(e)));
      }
      if (meta) meta.textContent = "Load failed";
    });
  }
  /* PLUGINS_UI_V1 (2026-12-30): Settings > Plugins — list/manage installed plugins via POST /plugins.
     Actions: list|reload|enable|disable|info (token auth, admin/sigil guarded).
     All server content rendered via el()/textContent only. */
  var _pluginsSeq = 0;
  var _pluginsNotice = null;
  var _pluginsPending = false;
  var _pluginsInfoSeq = 0;
  function _pluginsSetBusy(on) {
    _pluginsPending = !!on;
    try {
      var sel = [".plugin-toggle-btn", ".plugin-info-btn"];
      for (var si = 0; si < sel.length; si++) {
        var bs = document.querySelectorAll(sel[si]);
        for (var bi = 0; bi < bs.length; bi++) {
          bs[bi].disabled = !!on;
          if (!on) bs[bi].removeAttribute("aria-busy");
        }
      }
      var rb = $("pluginsReload");
      if (rb) { rb.disabled = !!on; if (!on) rb.removeAttribute("aria-busy"); }
      var fb = $("pluginsRefresh");
      if (fb) { fb.disabled = !!on; if (!on) fb.removeAttribute("aria-busy"); }
    } catch (ePLB) {}
  }
  function _pluginsErrText(e) {
    if (e && e.body && e.body.err) return String(e.body.err).slice(0, 240);
    if (e && e.status === 403) return "Admin/owner token required";
    return _mcpErrText(e);
  }
  function _pluginsPost(payload) {
    return fetchJSON("/plugins", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload), timeout: 12000
    });
  }
  function _pluginsSetStatus(msg, isErr) {
    var st = $("pluginsStatus");
    if (!st) return;
    st.textContent = String(msg || "");
    st.classList.toggle("err", !!isErr);
    st.classList.toggle("ok", !isErr && !!msg);
  }
  function _pluginsTrunc(s, n) {
    s = String(s == null ? "" : s);
    return s.length > n ? s.slice(0, n) + "…" : s;
  }
  function _pluginsEnsure(body) {
    if ($("pluginsCards") && $("pluginsStatus") && $("pluginsList") && $("pluginsDetail")) return;
    body.textContent = "";
    var cards = el("div", "plugin-cards");
    cards.id = "pluginsCards";
    body.appendChild(cards);
    var st = el("div", "plugin-status", "");
    st.id = "pluginsStatus";
    st.setAttribute("role", "status");
    st.setAttribute("aria-live", "polite");
    body.appendChild(st);
    var sk = el("div", "plugin-skipped");
    sk.id = "pluginsSkipped";
    body.appendChild(sk);
    var list = el("div", "plugin-list");
    list.id = "pluginsList";
    body.appendChild(list);
    var detail = el("div", "plugin-detail-wrap");
    detail.id = "pluginsDetail";
    body.appendChild(detail);
  }
  function _pluginsShowInfo(j, name) {
    var body = $("pluginsBody");
    if (!body) return;
    _pluginsEnsure(body);
    var wrap = $("pluginsDetail");
    if (!wrap) return;
    wrap.textContent = "";
    var head = el("div", "plugin-detail-head");
    head.appendChild(el("span", "plugin-detail-title", "Plugin info: " + String(j.name || name || "")));
    var cb = el("button", "plugin-detail-close", "Close");
    cb.type = "button";
    cb.addEventListener("click", function () { wrap.textContent = ""; });
    head.appendChild(cb);
    wrap.appendChild(head);
    var tools = (j.tools && typeof j.tools === "object" && !Array.isArray(j.tools)) ? j.tools : null;
    if (tools) {
      var names = Object.keys(tools);
      if (names.length) {
        var rows = names.map(function (tn) {
          var t = tools[tn] || {};
          return [tn,
            (t.side_effect === undefined || t.side_effect === null) ? "—" : String(t.side_effect),
            (t.timeout_s === undefined || t.timeout_s === null) ? "—" : String(t.timeout_s),
            (t.command === undefined || t.command === null) ? "—" : String(t.command)];
        });
        wrap.appendChild(_mcpTable(["Tool", "Side effect", "Timeout (s)", "Command"], rows));
      }
    }
    var txt = "";
    try { txt = JSON.stringify(j.manifest || j, null, 2) || ""; } catch (eJ) { txt = String(j.manifest || j); }
    if (txt.length > 20000) txt = txt.slice(0, 20000) + "\n…";
    wrap.appendChild(el("pre", "plugin-detail", txt));
    try { wrap.scrollIntoView({ block: "nearest" }); } catch (eSV) {}
  }
  function _pluginsRow(p) {
    var row = el("div", "plugin-row");
    var name = String(p.name || "(unnamed)");
    var enabled = p.enabled !== false;
    var head = el("div", "plugin-row-head");
    head.appendChild(el("span", "plugin-name", name));
    if (p.version) head.appendChild(el("span", "plugin-version", "v" + String(p.version)));
    head.appendChild(el("span", "plugin-badge " + (enabled ? "on" : "off"), enabled ? "enabled" : "disabled"));
    row.appendChild(head);
    if (p.description) row.appendChild(el("div", "plugin-desc", _pluginsTrunc(p.description, 200)));
    var tools = Array.isArray(p.tools) ? p.tools.map(String) : [];
    row.appendChild(el("div", "plugin-tools" + (tools.length ? "" : " muted"), tools.length ? tools.join(", ") : "no tools"));
    var se = Array.isArray(p.side_effects) ? p.side_effects.map(String).filter(function (x) { return !!x; }) : [];
    if (se.length) row.appendChild(el("div", "plugin-effects", "effects: " + se.join(", ")));
    if (p.dir) row.appendChild(el("div", "plugin-dir muted", String(p.dir)));
    var acts = el("div", "plugin-actions");
    var tb = el("button", "plugin-toggle-btn", enabled ? "Disable" : "Enable");
    tb.type = "button";
    tb.setAttribute("aria-label", (enabled ? "Disable " : "Enable ") + name);
    tb.addEventListener("click", function () {
      if (tb.disabled || _pluginsPending) return;
      _pluginsSetBusy(true);
      tb.setAttribute("aria-busy", "true");
      var payload = enabled ? {action:"disable", name: name} : {action:"enable", name: name};
      _pluginsPost(payload).then(function (j) {
        _pluginsSetBusy(false);
        tb.disabled = false;
        tb.removeAttribute("aria-busy");
        if (!j || j.ok === false) {
          var er = new Error((j && j.err) || "failed");
          er.body = j || null;
          throw er;
        }
        var label = (enabled ? "Disabled: " : "Enabled: ") + String(j.name || name);
        _pluginsNotice = { msg: label, err: false };
        _pluginsSetStatus(label, false);
        try { showToast(label, { ms: 1800 }); } catch (eT) {}
        loadPluginsPanel();
      }).catch(function (e) {
        _pluginsSetBusy(false);
        tb.disabled = false;
        tb.removeAttribute("aria-busy");
        var msg = _pluginsErrText(e);
        _pluginsSetStatus(msg, true);
        var meta = $("pluginsMeta");
        if (meta) meta.textContent = msg.slice(0, 160);
      });
    });
    acts.appendChild(tb);
    var ib = el("button", "plugin-info-btn", "Info");
    ib.type = "button";
    ib.setAttribute("aria-label", "Info " + name);
    ib.addEventListener("click", function () {
      if (ib.disabled || _pluginsPending) return;
      var myInfo = ++_pluginsInfoSeq;
      _pluginsSetBusy(true);
      ib.setAttribute("aria-busy", "true");
      _pluginsPost({action:"info", name: name}).then(function (j) {
        if (myInfo !== _pluginsInfoSeq) return;
        _pluginsSetBusy(false);
        ib.disabled = false;
        ib.removeAttribute("aria-busy");
        if (!j || j.ok === false) {
          var er2 = new Error((j && (j.err || j.reason)) || "failed");
          er2.body = j || null;
          throw er2;
        }
        _pluginsShowInfo(j, name);
      }).catch(function (e) {
        if (myInfo !== _pluginsInfoSeq) return;
        _pluginsSetBusy(false);
        ib.disabled = false;
        ib.removeAttribute("aria-busy");
        var msg = _pluginsErrText(e);
        _pluginsSetStatus(msg, true);
        var meta = $("pluginsMeta");
        if (meta) meta.textContent = msg.slice(0, 160);
      });
    });
    acts.appendChild(ib);
    row.appendChild(acts);
    return row;
  }
  function _pluginsReload() {
    var btn = $("pluginsReload"), meta = $("pluginsMeta");
    if (btn && btn.disabled) return;
    if (_pluginsPending) return;
    _pluginsInfoSeq++;
    _pluginsSetBusy(true);
    if (btn) btn.setAttribute("aria-busy", "true");
    _pluginsPost({action:"reload"}).then(function (j) {
      _pluginsSetBusy(false);
      if (btn) { btn.disabled = false; btn.removeAttribute("aria-busy"); }
      if (!j || j.ok === false) {
        var er = new Error((j && (j.err || j.reason)) || "failed");
        er.body = j || null;
        throw er;
      }
      var parts = [];
      if (j.found != null) parts.push("found: " + String(j.found));
      if (j.plugins != null) parts.push("plugins: " + String(j.plugins));
      if (j.enabled != null) parts.push("enabled: " + String(j.enabled));
      if (j.tools != null) parts.push("tools: " + (Array.isArray(j.tools) ? j.tools.length : String(j.tools)));
      if (j.skipped != null) parts.push("skipped: " + (Array.isArray(j.skipped) ? j.skipped.length : String(j.skipped)));
      var label = "Reloaded plugins" + (parts.length ? " (" + parts.join(", ") + ")" : "");
      _pluginsNotice = { msg: label, err: false };
      _pluginsSetStatus(label, false);
      try { showToast("Reloaded plugins", { ms: 1800 }); } catch (eT2) {}
      loadPluginsPanel();
    }).catch(function (e) {
      _pluginsSetBusy(false);
      if (btn) { btn.disabled = false; btn.removeAttribute("aria-busy"); }
      var msg = _pluginsErrText(e);
      _pluginsSetStatus(msg, true);
      if (meta) meta.textContent = msg.slice(0, 160);
    });
  }
  function loadPluginsPanel() {
    var body = $("pluginsBody"), meta = $("pluginsMeta");
    if (!body) return;
    var seq = ++_pluginsSeq;
    if (!token()) {
      if ($("pluginsRefresh")) $("pluginsRefresh").removeAttribute("aria-busy");
      body.textContent = "";
      if (meta) meta.textContent = "";
      body.appendChild(el("p", "diff-info", _mt("noToken")));
      return;
    }
    _pluginsInfoSeq++;
    _pluginsPending = false;
    _pluginsEnsure(body);
    var _pd = $("pluginsDetail");
    if (_pd) _pd.textContent = "";
    if ($("pluginsRefresh")) $("pluginsRefresh").setAttribute("aria-busy", "true");
    if (meta) meta.textContent = _mt("loading");
    if (_pluginsNotice) {
      _pluginsSetStatus(_pluginsNotice.msg, _pluginsNotice.err);
      _pluginsNotice = null;
    } else {
      _pluginsSetStatus("", false);
    }
    var lw = $("pluginsList");
    if (lw) { lw.textContent = ""; lw.appendChild(el("p", "diff-info", _mt("loading"))); }
    _pluginsPost({action:"list"}).then(function (j) {
      if (seq !== _pluginsSeq) return;
      if ($("pluginsRefresh")) $("pluginsRefresh").removeAttribute("aria-busy");
      if (!j || j.ok === false) {
        var er = new Error((j && j.err) || "failed");
        er.body = j || null;
        throw er;
      }
      var plugins = Array.isArray(j.plugins) ? j.plugins : [];
      var allTools = Array.isArray(j.tools) ? j.tools : [];
      var skipped = Array.isArray(j.skipped) ? j.skipped : [];
      var enCount = 0;
      plugins.forEach(function (p) { if (p && p.enabled !== false) enCount++; });
      var cards = $("pluginsCards");
      if (cards) {
        cards.textContent = "";
        cards.appendChild(_mcpCards([
          ["Plugins", (j.count != null) ? Number(j.count) : plugins.length],
          ["Enabled", enCount],
          ["Tools", allTools.length],
          ["Skipped", skipped.length]
        ]));
      }
      var skw = $("pluginsSkipped");
      if (skw) {
        skw.textContent = "";
        if (skipped.length) {
          skw.appendChild(el("div", "plugin-skipped-title muted", "Skipped plugins (" + skipped.length + ")"));
          skipped.forEach(function (s) {
            if (!s || typeof s !== "object") return;
            skw.appendChild(el("div", "plugin-skipped-row muted", String(s.name || "?") + " — " + String(s.reason || "skipped")));
          });
        }
      }
      var lw2 = $("pluginsList");
      if (!lw2) return;
      lw2.textContent = "";
      if (!plugins.length) {
        lw2.appendChild(el("p", "diff-info", "No plugins installed."));
      } else {
        plugins.forEach(function (p) { if (p && typeof p === "object") lw2.appendChild(_pluginsRow(p)); });
      }
      var dw = $("pluginsDetail");
      if (dw) dw.textContent = "";
      if (meta) meta.textContent = plugins.length + (plugins.length === 1 ? " plugin" : " plugins") + " · " + fmtTime(Date.now());
    }).catch(function (e) {
      if (seq !== _pluginsSeq) return;
      if ($("pluginsRefresh")) $("pluginsRefresh").removeAttribute("aria-busy");
      var lw3 = $("pluginsList");
      if (lw3) {
        lw3.textContent = "";
        lw3.appendChild(el("p", "diff-info plugin-status err", _pluginsErrText(e)));
      }
      if (meta) meta.textContent = "Load failed";
    });
  }
  function loadProvidersPanel() {
    var cur = $("provCurrent"), saved = $("provSaved");
    if (!cur || !saved) return;
    var seq = ++_provSeq;
    if (!token()) { cur.textContent = ""; saved.textContent = ""; cur.appendChild(el("p", "diff-info", _mt("noToken"))); return; }
    if (!cur.childNodes.length) cur.appendChild(el("p", "diff-info", _mt("loading")));
    fetchJSON("/settings/providers", { timeout: 12000 }).then(function (j) {
      if (seq !== _provSeq) return;
      if (!j || j.ok === false) throw new Error((j && j.err) || "providers error");
      _provPopulatePresets(j.presets);
      _provRenderState(j);
      if ($("provMeta")) $("provMeta").textContent = fmtTime(Date.now());
    }).catch(function (e) {
      if (seq !== _provSeq) return;
      cur.textContent = ""; saved.textContent = "";
      cur.appendChild(el("p", "diff-info", _mcpErrText(e)));
    });
  }
  function refreshProviderBanner() {
    var b = $("providerBanner"); if (!b) return;
    if (!token()) return;
    fetchJSON("/settings/providers", { timeout: 10000 }).then(function (j) {
      if (j && j.configured) b.hidden = true; else b.hidden = false;
    }).catch(function () { /* leave banner unchanged if server is offline */ });
  }
  /* UPDATE_CHECK_V1: checks https://gamai.io/update.json (GitHub fallback via backend /update/check). */
  var _updateInfo = null;
  function _updT(en, bs) { return (_uiLang() === "en") ? en : bs; }
  function _setUpdateButton(j) {
    var btn = $("updateBtn"), lab = $("updateLabel"), badge = $("updateBadge");
    if (!btn) return;
    if (j && j.ok && j.update_available) {
      btn.classList.add("has-update");
      if (lab) lab.textContent = _updT("Update", "Ažuriraj");
      if (badge) { badge.hidden = false; badge.textContent = " " + (j.latest || ""); }
    } else if (j && j.ok) {
      btn.classList.remove("has-update");
      if (lab) lab.textContent = _updT("Update", "Ažuriraj");
      if (badge) { badge.hidden = true; badge.textContent = ""; }
    }
  }
  var _updAutoRunning = false;
  function openUpdateModal() {
    var m = $("updateModal");
    if (!m) return;
    if (_updAutoRunning) { m.hidden = false; return; }  /* UPDATE_ONE_CLICK_V1: already updating */
    m.hidden = false;
        try { trapTab($("updateModal")); } catch (eTTm) {}
    try { var _pg = $("updateProgress"); if (_pg) _pg.hidden = true; var _pi = $("updateInstall"); if (_pi) { _pi.hidden = true; _pi.disabled = false; } } catch (eP) {}
    try { var b = $("updateBody"); if (b) { b.textContent = ""; b.appendChild(el("p", "diff-info", _updT("Checking for updates…", "Provjeravam ažuriranja…"))); } } catch (e0) {}
    try { var t = $("updateTitle"); if (t) t.textContent = _updT("Update GAMACODE", "Ažuriraj GAMACODE"); } catch (e1) {}
    /* UPDATE_ONE_CLICK_V1: clicking Update checks and immediately starts download/verify/restart
       when a self-updatable release is available (no second click needed). */
    checkForUpdates(true, true).then(function (j) {
      if (!j || j.ok === false) { _renderUpdateInfo(j); return; }
      if (j.update_available) {
        var _canSelf = (j.platform === "windows" || j.platform === "linux") && j.self_update !== false;
        _renderUpdateInfo(j);
        if (_canSelf && !_updAutoRunning) {
          _updAutoRunning = true;
          try { startUpdateInstall(); } catch (eAU) { _updAutoRunning = false; _updInstallFailed(String(eAU)); }
        }
      } else {
        _renderUpdateInfo(j);
      }
    });
  }
  function closeUpdateModal() {
    var m = $("updateModal"); if (m) m.hidden = true;
    var b = $("updateBtn"); if (b) b.removeAttribute("aria-busy");
  }
  function _renderUpdateInfo(j) {
    var body = $("updateBody"), title = $("updateTitle"), dl = $("updateDownload"), rel = $("updateRelease"), inst = $("updateInstall");
    if (!body) return;
    body.textContent = "";
    if (inst) { inst.hidden = true; inst.disabled = false; }
    if (!j || j.ok === false) {
      if (title) title.textContent = _updT("Update check failed", "Provjera ažuriranja nije uspjela");
      body.appendChild(el("p", "diff-info", (j && j.err) ? String(j.err) : _updT("Update source unavailable.", "Izvor ažuriranja nije dostupan.")));
      if (dl) dl.hidden = true;
      return;
    }
    var avail = !!j.update_available;
    if (title) title.textContent = avail ? (_updT("Update available: ", "Dostupno ažuriranje: ") + (j.latest || "")) : _updT("GAMACODE is up to date", "GAMACODE je ažuriran");
    var card = el("div", "update-info");
    var rows = [
      [_updT("Current version", "Trenutna verzija"), j.current || "?"],
      [_updT("Latest version", "Najnovija verzija"), j.latest || "?"],
      [_updT("Your platform", "Tvoja platforma"), j.platform || "?"]
    ];
    if (j.published_at) rows.push([_updT("Published", "Objavljeno"), String(j.published_at).slice(0, 10)]);
    rows.forEach(function (kv) {
      var r = el("div", "update-row");
      r.appendChild(el("span", "update-k", kv[0]));
      r.appendChild(el("code", "update-v", kv[1]));
      card.appendChild(r);
    });
    body.appendChild(card);
    if (!avail) {
      body.appendChild(el("p", "diff-info", _updT("You are using the latest published GAMACODE build.", "Koristiš najnoviju objavljenu GAMACODE verziju.")));
      if (dl) dl.hidden = true;
      if (inst) inst.hidden = true;
    } else {
      var canSelf = (j.platform === "windows" || j.platform === "linux") && j.self_update !== false;
      body.appendChild(el("p", "diff-info", canSelf
        ? _updT("Click Install update & restart: GAMACODE downloads the new version, verifies its SHA256, replaces the app files and restarts. Your config.env, providers, API keys and sessions are preserved.",
                "Klikni Instaliraj ažuriranje i restartuj: GAMACODE preuzme novu verziju, provjeri SHA256, zamijeni fajlove aplikacije i restartuje se. config.env, provajderi, API ključevi i sesije ostaju sačuvani.")
        : _updT("Download the installer for your platform, run it, and restart GAMACODE. Your providers and sessions are preserved.",
                "Preuzmi instalater za svoju platformu, pokreni ga i ponovo otvori GAMACODE. Provajderi i sesije ostaju sačuvani.")));
      if (dl) {
        var url = j.download_url || j.release_url || "https://github.com/gamai-io/gama-harness/releases/latest";
        dl.href = url; dl.hidden = false;
        dl.textContent = canSelf ? _updT("Manual download ", "Ručno preuzimanje ") + (j.latest || "")
                                 : _updT("Download update ", "Preuzmi ažuriranje ") + (j.latest || "");
      }
      if (inst) {
        inst.hidden = !canSelf;
        inst.disabled = false;
        inst.textContent = _updT("Install update & restart", "Instaliraj ažuriranje i restartuj");
      }
    }
    if (j.notes) {
      var notes = el("pre", "update-notes", String(j.notes).slice(0, 1600));
      body.appendChild(notes);
    }
    var extra = el("p", "diff-info");
    extra.appendChild(document.createTextNode(_updT("Download page: ", "Stranica za preuzimanje: ")));
    var a = el("a", null, "gamai.io/gamacode-en.html#download");
    a.href = j.download_page || "https://gamai.io/gamacode-en.html#download";
    a.target = "_blank"; a.rel = "noopener";
    extra.appendChild(a);
    body.appendChild(extra);
    if (rel) rel.href = j.release_url || "https://github.com/gamai-io/gama-harness/releases/latest";
  }
  function checkForUpdates(force, silent) {
    var btn = $("updateBtn"), body = $("updateBody");
    if (btn) btn.setAttribute("aria-busy", "true");
    if (!silent && body) { body.textContent = ""; body.appendChild(el("p", "diff-info", _updT("Checking for updates…", "Provjeravam ažuriranja…"))); }
    return fetchJSON("/update/check" + (force ? "?force=1" : ""), { timeout: 14000 }).then(function (j) {
      _updateInfo = j;
      _setUpdateButton(j);
      if (!silent) _renderUpdateInfo(j);
      try { localStorage.setItem("gama_update_last", String(Date.now())); } catch (eL) {}
      if (silent && j && j.ok && j.update_available) {
        try {
          var seen = localStorage.getItem("gama_update_seen");
          if (seen !== String(j.latest)) {
            localStorage.setItem("gama_update_seen", String(j.latest));
            if (typeof showToast === "function") showToast(_updT("Update available: ", "Dostupno ažuriranje: ") + String(j.latest) + _updT(" — open Update", " — otvori Ažuriraj"), { ms: 8000 });
          }
        } catch (eS) {}
      }
      return j;
    }).catch(function (e) {
      var j = { ok: false, err: (e && e.message) || _updT("update check failed", "provjera nije uspjela") };
      _updateInfo = j;
      if (!silent) _renderUpdateInfo(j);
      return j;
    }).then(function (j) {
      if (btn) btn.removeAttribute("aria-busy");
      return j;
    });
  }
  function maybeAutoUpdateCheck() {
    try {
      if (!token()) return;
      var last = Number(localStorage.getItem("gama_update_last") || 0);
      if (Date.now() - last < 6 * 3600 * 1000) { return; }
    } catch (e0) {}
    setTimeout(function () { try { checkForUpdates(false, true); } catch (e1) {} }, 1400);
  }
  /* UPDATE_APPLY_V1: in-app self-update (download + SHA256 verify + replace + restart). */
  function _updProgress(msg, pct) {
    var box = $("updateProgress"), fill = $("updateBarFill"), pm = $("updateProgressMsg");
    if (box) box.hidden = false;
    if (pm) pm.textContent = msg || "";
    if (fill) fill.style.width = Math.max(2, Math.min(100, Number(pct || 0))) + "%";
  }
  function _updInstallFailed(msg) {
    _updAutoRunning = false;
    var inst = $("updateInstall");
    if (inst) { inst.disabled = false; inst.hidden = false; }
    _updProgress((msg || _updT("Update failed", "Ažuriranje nije uspjelo")), 0);
    try { if (typeof showToast === "function") showToast(msg || _updT("Update failed", "Ažuriranje nije uspjelo"), { ms: 7000 }); } catch (e0) {}
  }
  function _updWatchRestart(latest, t0) {
    var done = false;
    function pollHealth() {
      if (done) return;
      if (Date.now() - t0 > 150000) { _updInstallFailed(_updT("Update is taking longer than expected. Check the app or download page.", "Ažuriranje traje duže nego očekivano. Provjeri aplikaciju ili stranicu za preuzimanje.")); return; }
      fetch("/health?ts=" + Date.now(), { cache: "no-store" }).then(function (r) { return r.json(); }).then(function (h) {
        if (done) return;
        if (h && h.ok && latest && String(h.ver || "") === String(latest)) {
          done = true;
          _updProgress(_updT("Updated to GAMACODE ", "Ažurirano na GAMACODE ") + latest + _updT(". Reloading…", ". Učitavam ponovo…"), 100);
          setTimeout(function () { try { window.location.reload(); } catch (eR) { location.href = location.href; } }, 1000);
        } else if (h && h.ok && String(h.ver || "") !== String(latest)) {
          setTimeout(pollHealth, 1200);
        } else { setTimeout(pollHealth, 1000); }
      }).catch(function () { setTimeout(pollHealth, 1200); });
    }
    pollHealth();
  }
  function _updPollStatus(latest, t0) {
    function tick() {
      fetchJSON("/update/status", { timeout: 4000 }).then(function (st) {
        if (!st || st.ok === false) { setTimeout(tick, 1200); return; }
        if (st.state === "error") {
          _updInstallFailed(st.error || st.msg || _updT("Update failed", "Ažuriranje nije uspjelo"));
          return;
        }
        if (st.state === "uptodate") {
          _updAutoRunning = false;  /* UPDATE_AUTO_RESET_V1 */
          _updProgress(st.msg || _updT("GAMACODE is already up to date", "GAMACODE je već ažuriran"), 100);
          var inst = $("updateInstall"); if (inst) inst.hidden = true;
          checkForUpdates(true, false);
          return;
        }
        _updProgress(st.msg || _updT("Updating…", "Ažuriram…"), st.percent || 10);
        if (st.state === "installing" || (Date.now() - t0) > 5000) {
          setTimeout(function () { _updWatchRestart(latest || st.latest || "", t0); }, 900);
        } else {
          setTimeout(tick, 900);
        }
      }).catch(function () {
        if (Date.now() - t0 > 3500) _updWatchRestart(latest || "", t0);
        else setTimeout(tick, 900);
      });
    }
    tick();
  }
  function startUpdateInstall() {
    var inst = $("updateInstall");
    var latest = (_updateInfo && _updateInfo.latest) || "";
    if (inst) { inst.disabled = true; inst.hidden = true; }
    _updProgress(_updT("Starting update…", "Pokrećem ažuriranje…"), 2);
    var t0 = Date.now();
    fetchJSON("/update/apply", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: "{}", timeout: 15000
    }).then(function (j) {
      if (!j || !j.ok) {
        _updInstallFailed((j && j.err) || _updT("Update could not start", "Ažuriranje nije moglo početi"));
        return;
      }
      _updPollStatus(latest, t0);
    }).catch(function (e) {
      var msg = (e && e.body && e.body.err) || (e && e.message) || String(e);
      _updInstallFailed(msg);
    });
  }

  /* USAGE_DETAILS_UI_V1: detailed cost/token breakdowns in the usage modal.
     All server content goes through el()/textContent (no HTML injection). */
  var _usageSeq = 0;
  function _uLocalToday() {
    var d = new Date();
    var mm = d.getMonth() + 1, dd = d.getDate();
    return d.getFullYear() + "-" + (mm < 10 ? "0" : "") + mm + "-" + (dd < 10 ? "0" : "") + dd;
  }
  function _usageTable(heads, rows) {
    var tbl = el("table", "usage-table");
    var thead = el("thead");
    var hr = el("tr");
    heads.forEach(function (h) { hr.appendChild(el("th", null, h)); });
    thead.appendChild(hr);
    tbl.appendChild(thead);
    var tb = el("tbody");
    rows.forEach(function (r) {
      var tr = el("tr");
      r.forEach(function (c) {
        var td = el("td");
        if (c && typeof c === "object" && c.nodeType) td.appendChild(c);
        else td.textContent = (c === undefined || c === null) ? "—" : String(c);
        tr.appendChild(td);
      });
      tb.appendChild(tr);
    });
    tbl.appendChild(tb);
    return tbl;
  }
  function closeUsageModal() {
    _usageSeq++;
    var m = $("usageModal");
    if (m) m.hidden = true;
  }
  function openUsageModal() {
    var m = $("usageModal"), b = $("usageModalBody");
    if (!m || !b) return;
    _usageSeq++;
    var mySeq = _usageSeq;
    m.hidden = false;
    try { trapTab($("usageModal")); } catch (eTTm) {}
    b.textContent = "";
    b.appendChild(el("p", "diff-info", "Loading…"));
    fetchJSON("/usage?sid=" + encodeURIComponent(getSid() || "")).then(function (r) {
      if (mySeq !== _usageSeq || m.hidden) return;
      var u = (r && r.usage) || {};
      b.textContent = "";
      var byDay = u.by_day || {};
      var todayKey = _uLocalToday();
      var todayRow = byDay[todayKey] || null;
      var todayCost = (u.today_cost_usd !== undefined && u.today_cost_usd !== null)
        ? u.today_cost_usd : (todayRow ? todayRow.cost_usd : 0);
      var grid = el("div", "usage-grid");
      [[ "Total cost", _uFmtMoney(u.cost_usd) ],
       [ "Today cost", _uFmtMoney(todayCost) ],
       [ "Calls", _uFmtNum(u.calls) ],
       [ "Tokens", _uFmtNum(u.total_tokens) ],
       [ "Input tokens", _uFmtNum(u.prompt_tokens) ],
       [ "Output tokens", _uFmtNum(u.completion_tokens) ],
       [ "Cached tokens", _uFmtNum(u.cache_hit_tokens) ],
       [ "Cache hit", Math.round(Number(u.cache_hit_rate || 0) * 100) + "%" ]].forEach(function (kv) {
        var card = el("div", "usage-card");
        card.appendChild(el("div", "usage-k", kv[0]));
        card.appendChild(el("div", "usage-v", kv[1]));
        grid.appendChild(card);
      });
      b.appendChild(grid);
      try {
        var su = (u && (u.session_limit_usd || u.session_cost_usd)) ? u : _lastUsage;
        if (su && su.session_limit_usd) {
          var lim = Number(su.session_limit_usd || 0), used = Number(su.session_cost_usd || 0);
          var bar = el("div", "usage-bar");
          var fill = el("div", "usage-bar-fill");
          fill.style.width = Math.max(0, Math.min(100, lim ? (used / lim * 100) : 0)).toFixed(1) + "%";
          bar.appendChild(fill);
          b.appendChild(el("p", "diff-info", "Session: " + _uFmtMoney(used) + " / " + _uFmtMoney(lim)));
          b.appendChild(bar);
        }
      } catch (e) {}
      var totalCost = Number(u.cost_usd || 0);
      var bm = u.by_model || {};
      var modelKeys = Object.keys(bm).sort(function (a, c) {
        return Number((bm[c] || {}).cost_usd || 0) - Number((bm[a] || {}).cost_usd || 0);
      }).slice(0, 20);
      var secModel = el("div", "usage-section");
      secModel.appendChild(el("h3", null, "By model"));
      if (modelKeys.length) {
        var modelRows = modelKeys.map(function (k) {
          var v = bm[k] || {};
          var cst = Number(v.cost_usd || 0);
          var share = totalCost > 0 ? ((cst / totalCost) * 100).toFixed(1) + "%" : "0.0%";
          return [ String(k).slice(0, 48), _uFmtNum(v.llm_calls),
            _uFmtNum(v.prompt_tokens), _uFmtNum(v.completion_tokens),
            _uFmtNum(v.cache_hit_tokens), _uFmtMoney(cst), share ];
        });
        secModel.appendChild(_usageTable(["Model", "Calls", "Input", "Output", "Cached", "Cost ($)", "Share%"], modelRows));
      } else {
        secModel.appendChild(el("p", "diff-info", "No model data."));
      }
      b.appendChild(secModel);
      var secDay = el("div", "usage-section");
      secDay.appendChild(el("h3", null, "By day (server local)"));
      var dayKeys = Object.keys(byDay).sort(function (a, c) {
        if (a === "unknown") return 1;
        if (c === "unknown") return -1;
        return a < c ? 1 : (a > c ? -1 : 0);
      }).slice(0, 14);
      if (dayKeys.length) {
        var dayRows = dayKeys.map(function (d) {
          var v = byDay[d] || {};
          var toks = Number(v.prompt_tokens || 0) + Number(v.completion_tokens || 0);
          return [ d, _uFmtNum(v.llm_calls), _uFmtNum(toks), _uFmtMoney(v.cost_usd) ];
        });
        secDay.appendChild(_usageTable(["Date", "Calls", "Tokens", "Cost ($)"], dayRows));
      } else {
        secDay.appendChild(el("p", "diff-info", "No daily data."));
      }
      b.appendChild(secDay);
      var secSid = el("div", "usage-section");
      secSid.appendChild(el("h3", null, "By session"));
      var bySid = u.by_sid || {};
      var sidKeys = Object.keys(bySid).sort(function (a, c) {
        return Number((bySid[c] || {}).cost_usd || 0) - Number((bySid[a] || {}).cost_usd || 0);
      }).slice(0, 10);
      if (sidKeys.length) {
        var sidRows = sidKeys.map(function (sid) {
          var v = bySid[sid] || {};
          var toks = Number(v.prompt_tokens || 0) + Number(v.completion_tokens || 0);
          var openCell = "—";
          if (sid && sid !== "-") {
            openCell = el("button", "usage-open-btn", "Open");
            openCell.type = "button";
            openCell.addEventListener("click", function () {
              closeUsageModal();
              try { openSession(String(sid)); } catch (eOS) {}
            });
          }
          return [ String(sid).slice(0, 36), _uFmtNum(v.llm_calls), _uFmtNum(toks),
            _uFmtMoney(v.cost_usd), openCell ];
        });
        secSid.appendChild(_usageTable(["Session", "Calls", "Tokens", "Cost ($)", ""], sidRows));
      } else {
        secSid.appendChild(el("p", "diff-info", "No session data."));
      }
      b.appendChild(secSid);
      var meta = el("div", "usage-meta diff-info");
      var metaText = "Usage source: " + (u.usage_source || "—") +
        " · Price source: " + (u.cost_price_source || "—") +
        " · Rows: " + ((u.usage_rows === undefined || u.usage_rows === null) ? "—" : u.usage_rows);
      var chain = [];
      [u.model_alias, u.model, u.model_actual].forEach(function (x) {
        if (x && chain.indexOf(String(x)) < 0) chain.push(String(x));
      });
      if (chain.length) metaText += " · Model: " + chain.join(" → ");
      meta.textContent = metaText;
      b.appendChild(meta);
    }).catch(function (e) {
      if (mySeq !== _usageSeq || m.hidden) return;
      b.textContent = "";
      b.appendChild(el("p", "diff-info", "Error: " + ((e && e.message) || "not available")));
    });
  }

  function diffModalOpen() { var m = $("diffModal"); return !!(m && !m.hidden); }
  function openDiffModal(opts) {
    var m = $("diffModal");
    if (!m) return;
    opts = opts || {};
    _diffFocus = opts.opener || document.activeElement;
    var files = [];
    if (Array.isArray(opts.files)) {
      files = opts.files.filter(function (f) { return f && (typeof f.diff === "string" || f.path); });
    }
    if (!files.length && opts.diff) files = splitUnifiedDiff(String(opts.diff));
    if (!files.length && opts.path) files = [{ path: String(opts.path), diff: "" }];
    var idx = 0;
    if (opts.path) {
      for (var i = 0; i < files.length; i++) {
        if (cleanDiffPath(files[i].path) === cleanDiffPath(opts.path)) { idx = i; break; }
      }
    }
    _diffState = { title: String(opts.title || "Change"), files: files, idx: idx, info: String(opts.info || "") };
    var ttl = $("diffModalTitle"); if (ttl) ttl.textContent = _diffState.title;
    renderDiffModal();
    m.hidden = false;
    trapTab(m);
    var box = m.querySelector(".modal-box");
    if (box) { try { box.focus(); } catch (e) {} }
  }
  function closeDiffModal() {
    var m = $("diffModal");
    if (!m) return;
    m.hidden = true;
    var f = _diffFocus; _diffFocus = null;
    if (f && f.focus && document.documentElement.contains(f)) { try { f.focus(); } catch (e) {} }
  }
  function currentDiffFile() {
    var files = _diffState.files || [];
    return files[_diffState.idx] || null;
  }
  function currentDiffPath() {
    var f = currentDiffFile();
    return f ? cleanDiffPath(f.path) : "";
  }
  function currentDiffText() {
    var f = currentDiffFile();
    return f && typeof f.diff === "string" ? f.diff : "";
  }
  function renderDiffModal() {
    var tabsBox = $("diffModalFiles"), body = $("diffModalBody"), st = $("diffModalStatus");
    if (!tabsBox || !body) return;
    if (st) st.textContent = "";
    tabsBox.textContent = ""; body.textContent = "";
    var files = _diffState.files || [];
    var cur = files[_diffState.idx] || null;
    if (files.length > 1) {
      tabsBox.hidden = false;
      files.forEach(function (f, i) {
        var b = el("button", "diff-tab" + (i === _diffState.idx ? " active" : ""), cleanDiffPath(f.path) || ("file " + (i + 1)));
        b.type = "button";
        b.setAttribute("role", "tab");
        b.setAttribute("aria-selected", i === _diffState.idx ? "true" : "false");
        b.setAttribute("aria-label", "Show diff for " + (f.path || ("file " + (i + 1))));
        var cc = diffCounts(f.diff);
        var stat = el("span", "diff-tab-stat");
        stat.appendChild(el("span", "add", "+" + cc.add));
        stat.appendChild(el("span", "del", "−" + cc.del));
        b.appendChild(stat);
        b.onclick = function () { _diffState.idx = i; renderDiffModal(); };
        tabsBox.appendChild(b);
      });
    } else {
      tabsBox.hidden = true;
    }
    var path = cur ? cleanDiffPath(cur.path) : "";
    if (path) {
      var pl = el("div", "diff-pathline");
      pl.appendChild(el("span", "diff-pathline-lbl", "path"));
      pl.appendChild(el("code", null, path));
      var cpq = el("button", "diff-pathline-copy", "Copy");
      cpq.type = "button";
      cpq.setAttribute("aria-label", "Copy path " + path);
      cpq.onclick = function () {
        var okc = copyText(path);
        if (st) st.textContent = okc ? "path copied" : "copy failed";
      };
      pl.appendChild(cpq);
      body.appendChild(pl);
    }
    if (_diffState.info) body.appendChild(el("p", "diff-info", _diffState.info));
    if (cur && cur.diff) {
      var _nH = (cur.diff.match(/^@@/gm) || []).length;
      var _sel = {};
      for (var _i = 0; _i < _nH; _i++) _sel[_i] = true;
      body.appendChild(renderUnifiedDiff(cur.diff, 0, {
        selectable: _nH > 1,
        onSelect: function (i, on) { _sel[i] = on; }
      }));
      if (_nH > 1) {
        var selBar = el("div", "diff-selbar");
        var selBtn = el("button", "diff-accept", "Apply selected");
        selBtn.type = "button";
        selBtn.onclick = function () {
          var idxs = [];
          for (var k = 0; k < _nH; k++) if (_sel[k]) idxs.push(k);
          if (!idxs.length) { if (st) st.textContent = "no hunk selected"; return; }
          selBtn.disabled = true; selBtn.textContent = "Applying…";
          fetchJSON("/change/apply", {
            method: "POST", headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ patch: String(cur.diff || ""), select: idxs,
                                   dry_run: !!(cur && cur.pending === false) })
          }).then(function (r) {
            selBtn.textContent = "Applied ✓";
            if (st) st.textContent = "hunkova: " + idxs.length + (r && r.backup ? (" · backup: " + r.backup) : "");
          }).catch(function (e) {
            selBtn.disabled = false; selBtn.textContent = "Not applied";
            if (st) st.textContent = (e && e.message) ? e.message : "error";
          });
        };
        selBar.appendChild(selBtn);
        selBar.appendChild(el("span", "diff-selinfo", _nH + " hunks — uncheck the ones you don't want"));
        body.appendChild(selBar);
      }
    }
    else if (cur && !_diffState.info) body.appendChild(el("p", "diff-info", "No diff content for this file."));
    if (!files.length && !_diffState.info) body.appendChild(el("p", "diff-info", "No diff."));
    var cpBtn = $("diffCopyPath"); if (cpBtn) cpBtn.disabled = !path;
    var dlBtn = $("diffDownload"); if (dlBtn) dlBtn.disabled = !path;
    var ctBtn = $("diffCopyText"); if (ctBtn) ctBtn.disabled = !(cur && cur.diff);
  }

  function baseName(p) {
    var s = String(p || "").replace(/[\\\/]+$/, "");
    var i = Math.max(s.lastIndexOf("/"), s.lastIndexOf("\\"));
    return i >= 0 ? s.slice(i + 1) : s;
  }
  function downloadPath(path, statusEl) {
    if (!path) return;
    if (statusEl) statusEl.textContent = "preuzimam…";
    fetch("/download?path=" + encodeURIComponent(path), { headers: headers({}) }).then(function (res) {
      if (!res.ok) {
        return res.text().then(function (txt) {
          var j = null;
          try { j = JSON.parse(txt); } catch (e) {}
          var er = new Error((j && j.err) || ("HTTP " + res.status));
          er.status = res.status;
          throw er;
        });
      }
      return res.blob();
    }).then(function (blob) {
      var u = URL.createObjectURL(blob);
      var a = document.createElement("a");
      a.href = u;
      a.download = baseName(path) || "file";
      a.rel = "noopener";
      document.body.appendChild(a);
      a.click();
      setTimeout(function () {
        try { URL.revokeObjectURL(u); } catch (e) {}
        if (a.parentNode) a.parentNode.removeChild(a);
      }, 30000);
      if (statusEl) statusEl.textContent = "preuzeto ✓";
    }).catch(function (e) {
      var msg = (e && e.status === 403)
        ? "download not allowed for this path (server allows only output folders)"
        : ("error: " + (e && e.message ? e.message : "?"));
      if (statusEl) statusEl.textContent = msg;
      try { showToast(msg, { ms: 3500 }); } catch (e2) {}
    });
  }

  /* --- Files / Changes panel --- */
  function devPanelOpen() { var p = $("devPanel"); return !!(p && !p.hidden); }
  function openDevPanel(tab) {
    var p = $("devPanel");
    if (!p) return;
    if (splitActive()) {
      var _tp = $("termPanel"); if (_tp && !_tp.hidden) { try { termShow(false); } catch (e0) {} }
      try { var _em = $("editorModal"); if (_em) _em.hidden = true; } catch (e1) {}
      try { var _fm = $("fileViewer"); if (_fm) _fm.hidden = true; } catch (e2) {}
    }
    if (!devPanelOpen()) _devFocus = document.activeElement;
    p.hidden = false;
    if (splitActive()) { try { splitSyncPanels(); } catch (e3) {} }
    var btn = $("devFilesBtn"); if (btn) btn.setAttribute("aria-expanded", "true");
    setDevTab(tab || _devTab);
    var cl = $("devPanelClose");
    if (cl) { try { cl.focus(); } catch (e) {} }
  }
  function closeDevPanel() {
    var p = $("devPanel");
    if (!p) return;
    p.hidden = true;
    var btn = $("devFilesBtn"); if (btn) btn.setAttribute("aria-expanded", "false");
    var f = _devFocus; _devFocus = null;
    if (f && f.focus && document.documentElement.contains(f)) { try { f.focus(); } catch (e) {} }
  }
  function toggleDevPanel(tab) {
    if (devPanelOpen()) closeDevPanel();
    else openDevPanel(tab || "files");
  }
  function setDevTab(name) {
    _devTab = (name === "changes") ? "changes" : (name === "worktree" ? "worktree" : "files");
    var tb = { files: $("devTabFiles"), changes: $("devTabChanges"), worktree: $("devTabWorktree") };
    Object.keys(tb).forEach(function (k) {
      if (!tb[k]) return;
      var on = (k === _devTab);
      tb[k].setAttribute("aria-selected", on ? "true" : "false");
      tb[k].classList.toggle("active", on);
    });
    var pf = $("devPaneFiles"), pc = $("devPaneChanges"), pw = $("devPaneWorktree");
    if (pf) pf.hidden = _devTab !== "files";
    if (pc) pc.hidden = _devTab !== "changes";
    if (pw) pw.hidden = _devTab !== "worktree";
    if (_devTab === "files") loadFileTree();
    else if (_devTab === "changes") loadChanges();
    else loadWorktreePanel();
  }

  /* WORKTREE_UI_V1: session worktree panel in dev panel. */
  var _wtSeq = 0, _wtNotice = "", _wtErrNotice = "";
  var WT_DIFF_MAX = 20000, WT_TAIL_MAX = 4000;
  function _wtSetButtonsDisabled(d) {
    var r = $("wtRefresh");
    if (r) r.disabled = !!d;
    var bs = document.querySelectorAll("#wtBody button");
    for (var i = 0; i < bs.length; i++) bs[i].disabled = !!d;
  }
  function _wtRunAction(sid, action, extra, btn, okMsg) {
    var myOp = ++_wtSeq;
    _wtSetButtonsDisabled(true);
    var meta = $("wtMeta");
    if (meta) meta.textContent = action + "…";
    var payload = { sid: sid, action: action };
    Object.keys(extra || {}).forEach(function (k) {
      if (extra[k] !== undefined && extra[k] !== null && String(extra[k]) !== "") payload[k] = extra[k];
    });
    fetchJSON("/session/worktree", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
      timeout: action === "remove" ? 60000 : 30000
    }).then(function (r) {
      if (myOp !== _wtSeq) return;
      var _cs = ""; try { _cs = String(getSid() || ""); } catch (eWTS3) {}
      if (_cs !== sid) return;
      if (!r || r.ok === false) throw new Error((r && r.err) || "failed");
      _wtNotice = okMsg ? (typeof okMsg === "function" ? okMsg(r) : okMsg) : "";
      _wtSetButtonsDisabled(false);
      loadWorktreePanel();
    }).catch(function (e) {
      if (myOp !== _wtSeq) return;
      var _cs2 = ""; try { _cs2 = String(getSid() || ""); } catch (eWTS4) {}
      if (_cs2 !== sid) return;
      var msg = (e && e.message) || "error";
      var st = $("wtStatus");
      if (st) { st.textContent = msg; st.className = "wt-status err"; }
      var me = $("wtMeta");
      if (me) me.textContent = "error: " + msg;
      _wtSetButtonsDisabled(false);
      try { showToast("Worktree: " + msg); } catch (eWT0) {}
    });
  }
  function loadWorktreePanel() {
    var body = $("wtBody"), meta = $("wtMeta"), st = $("wtStatus");
    var sid = "";
    try { sid = String(getSid() || ""); } catch (eWTS0) {}
    var my = ++_wtSeq;
    if (!sid) {
      if (meta) meta.textContent = "";
      if (st) { st.textContent = ""; st.className = "wt-status"; }
      if (body) {
        body.textContent = "";
        body.appendChild(el("p", "diff-info", "Open a session first."));
      }
      return;
    }
    if (meta) meta.textContent = "loading…";
    if (body) {
      body.textContent = "";
      body.appendChild(el("p", "diff-info", "Loading…"));
    }
    fetchJSON("/session/worktree", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ sid: sid, action: "status" }),
      timeout: 15000
    }).then(function (j) {
      if (my !== _wtSeq) return;
      var _nowSid = "";
      try { _nowSid = String(getSid() || ""); } catch (eWTS1) {}
      if (_nowSid !== sid) { loadWorktreePanel(); return; }
      if (!j || j.ok === false) throw new Error((j && j.err) || "failed");
      var wtPath = String(j.worktree || "");
      var branch = String(j.branch || "");
      var repo = String(j.repo || "");
      var active = !!wtPath;
      if (meta) meta.textContent = active ? "active" : "none";
      if (st) {
        if (_wtNotice) { st.textContent = _wtNotice; st.className = "wt-status ok"; _wtNotice = ""; _wtErrNotice = ""; }
        else if (_wtErrNotice) { st.textContent = _wtErrNotice; st.className = "wt-status err"; _wtErrNotice = ""; }
        else { st.textContent = ""; st.className = "wt-status"; }
      }
      if (!body) return;
      body.textContent = "";
      var cards = el("div", "wt-cards");
      [["Status", active ? "Active" : "None"],
       ["Branch", branch || "—"],
       ["Worktree", wtPath || "—"],
       ["Repo", repo || "—"]].forEach(function (kv) {
        var row = el("div", "wt-row");
        row.appendChild(el("span", "wt-k", kv[0]));
        row.appendChild(el("span", "wt-v", kv[1]));
        cards.appendChild(row);
      });
      body.appendChild(cards);
      var gitInfo = j.git || null;
      if (gitInfo && typeof gitInfo === "object") {
        /* WORKTREE_GIT_UI_V1: read-only git status from /session/worktree status response */
        var gsec = el("div", "wt-git");
        gsec.id = "wtGit";
        gsec.appendChild(el("h3", "wt-git-title", "Git status"));
        if (gitInfo.ok) {
          var gmeta = el("div", "wt-git-meta");
          var tgt = String(gitInfo.target || "");
          if (tgt) gmeta.appendChild(el("span", "wt-git-badge wt-git-target", tgt));
          gmeta.appendChild(el("span", "wt-git-badge " + (gitInfo.clean ? "wt-git-clean" : "wt-git-dirty"),
            gitInfo.clean ? "Clean" : "Changes: " + String((gitInfo.counts && gitInfo.counts.total) || 0)));
          if (gitInfo.branch) gmeta.appendChild(el("code", "wt-git-branch", String(gitInfo.branch)));
          if (gitInfo.head) gmeta.appendChild(el("code", "wt-git-head", String(gitInfo.head)));
          gsec.appendChild(gmeta);
          var cnt = gitInfo.counts || {};
          gsec.appendChild(el("div", "diff-info wt-git-counts",
            "staged " + String(cnt.staged || 0) + " · unstaged " + String(cnt.unstaged || 0) + " · untracked " + String(cnt.untracked || 0)));
          var chs = Array.isArray(gitInfo.changes) ? gitInfo.changes : [];
          if (chs.length) {
            var glist = el("div", "wt-git-list");
            chs.slice(0, 50).forEach(function (c) {
              c = c || {};
              var grow = el("div", "wt-git-row");
              grow.appendChild(el("code", "wt-git-status", String(c.status || "").replace(/ /g, "·")));
              grow.appendChild(el("span", "wt-git-path", String(c.path || "")));
              if (c.from) grow.appendChild(el("span", "wt-git-from", "← " + String(c.from)));
              glist.appendChild(grow);
            });
            gsec.appendChild(glist);
            if (gitInfo.truncated) gsec.appendChild(el("p", "diff-info wt-git-trunc", "… more changes (showing " + String(chs.length) + ")"));
          } else {
            gsec.appendChild(el("p", "diff-info wt-git-cleanmsg", "Working tree is clean."));
          }
        } else {
          gsec.appendChild(el("p", "diff-info wt-git-err", "Git: " + String(gitInfo.err || "not available")));
        }
        body.appendChild(gsec);
      }
      if (active) {
        /* WORKTREE_ACTIONS_UI_V1: diff, test, merge, reject (batch 184 backend). */
        function _wtPreview() {
          var pv = $("wtPreview");
          if (!pv || pv.parentNode !== body) {
            pv = el("div", "wt-preview");
            pv.id = "wtPreview";
            var oldPv = $("wtPreview");
            if (oldPv && oldPv.parentNode) oldPv.parentNode.removeChild(oldPv);
            body.appendChild(pv);
          }
          pv.textContent = "";
          return pv;
        }
        function _wtShowPreview(title, metaText, blocks) {
          var pv = _wtPreview();
          pv.appendChild(el("h3", "wt-preview-title", title));
          if (metaText) pv.appendChild(el("div", "diff-info", metaText));
          (blocks || []).forEach(function (b) {
            b = b || {};
            if (b.label) pv.appendChild(el("div", "diff-info", b.label));
            if (b.text) pv.appendChild(el("pre", "wt-preview-pre" + (b.cls ? " " + b.cls : ""), b.text));
          });
          return pv;
        }
        function _wtClip(s, max) {
          s = String(s === undefined || s === null ? "" : s);
          return s.length > max ? s.slice(0, max) + "\n… (truncated, " + s.length + " chars)" : s;
        }
        function _wtErrText(msg) { return _wtClip(msg || "error", 2000); }
        function _wtFail(st, msg) {
          var m = _wtErrText(msg);
          if (st) { st.textContent = m; st.className = "wt-status err"; }
          if (meta) meta.textContent = "error: " + _wtClip(m, 120);
          _wtSetButtonsDisabled(false);
          try { showToast("Worktree: " + _wtClip(m, 200)); } catch (eWT0) {}
        }
        function _wtStill(myOp, sid) {
          if (myOp !== _wtSeq) return false;
          var cs = ""; try { cs = String(getSid() || ""); } catch (eWTS5) {}
          return cs === sid;
        }

        var diffBtn = el("button", "wt-btn", "Diff");
        diffBtn.type = "button";
        diffBtn.id = "wtDiff";
        diffBtn.onclick = function () {
          var myOp = ++_wtSeq;
          _wtSetButtonsDisabled(true);
          if (meta) meta.textContent = "diff…";
          if (st) { st.textContent = ""; st.className = "wt-status"; }
          fetchJSON("/session/worktree", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ sid: sid, action: "diff" }),
            timeout: 30000
          }).then(function (r) {
            if (!_wtStill(myOp, sid)) return;
            if (!r || r.ok === false) throw new Error((r && r.err) || "diff failed");
            var files = Array.isArray(r.files) ? r.files : [];
            var stat = String(r.stat || "");
            var changed = r.changed !== undefined ? r.changed : files.length;
            var info = "changed: " + String(changed) + " · files: " + String(files.length) +
              (files.length ? " (" + _wtClip(files.slice(0, 30).join(", "), 600) + ")" : "") + (r.truncated ? " · truncated" : "");
            var blocks = [];
            if (stat) blocks.push({ label: "Stat", text: _wtClip(stat, WT_DIFF_MAX) });
            blocks.push({ label: "Diff", text: _wtClip(r.diff || "", WT_DIFF_MAX), cls: "wt-diff-pre" });
            if (r.truncated) blocks.push({ label: "Note: diff truncated by server.", text: "" });
            _wtShowPreview("Diff", info, blocks);
            if (meta) meta.textContent = "diff";
            _wtSetButtonsDisabled(false);
          }).catch(function (e) {
            if (!_wtStill(myOp, sid)) return;
            _wtFail(st, (e && e.message) || "diff error");
          });
        };

        var testBtn = el("button", "wt-btn", "Run test");
        testBtn.type = "button";
        testBtn.id = "wtTest";
        testBtn.onclick = function () {
          var myOp = ++_wtSeq;
          _wtSetButtonsDisabled(true);
          if (meta) meta.textContent = "test running…";
          if (st) { st.textContent = ""; st.className = "wt-status"; }
          testBtn.disabled = true;
          fetchJSON("/session/worktree", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ sid: sid, action: "test" }),
            timeout: 180000
          }).then(function (r) {
            if (!_wtStill(myOp, sid)) return;
            if (!r || r.ok === false) throw new Error((r && r.err) || "test failed");
            var rc = (r.rc === undefined || r.rc === null) ? "?" : String(r.rc);
            var info = "rc: " + rc + " · ms: " + String(r.ms !== undefined ? r.ms : "?") +
              (r.timeout ? " · TIMEOUT" : "") + (r.cmd ? " · cmd: " + _wtClip(r.cmd, 200) : "");
            var blocks = [];
            if (r.stdout_tail) blocks.push({ label: "stdout", text: _wtClip(r.stdout_tail, WT_TAIL_MAX) });
            if (r.stderr_tail) blocks.push({ label: "stderr", text: _wtClip(r.stderr_tail, WT_TAIL_MAX), cls: "wt-err-pre" });
            if (!blocks.length) blocks.push({ label: "(no output)", text: "" });
            _wtShowPreview("Test result", info, blocks);
            if (meta) meta.textContent = "test";
            _wtSetButtonsDisabled(false);
            try { showToast(r.timeout ? "Test timed out" : (String(r.rc) === "0" ? "Test passed (rc 0)" : "Test failed (rc " + rc + ")")); } catch (eWT1) {}
          }).catch(function (e) {
            if (!_wtStill(myOp, sid)) return;
            _wtFail(st, "Test error: " + ((e && e.message) || "error"));
          });
        };

        var mergeBtn = el("button", "wt-btn", "Merge");
        mergeBtn.type = "button";
        mergeBtn.id = "wtMerge";
        mergeBtn.onclick = function () {
          var okc = false;
          try { okc = window.confirm("Merge worktree branch into repo?\n" + wtPath); } catch (eWMC) { okc = false; }
          if (!okc) return;
          var myOp = ++_wtSeq;
          _wtSetButtonsDisabled(true);
          if (meta) meta.textContent = "merge…";
          if (st) { st.textContent = ""; st.className = "wt-status"; }
          fetchJSON("/session/worktree", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ sid: sid, action: "merge" }),
            timeout: 120000
          }).then(function (r) {
            if (!_wtStill(myOp, sid)) return;
            if (!r || r.ok === false || !r.merged) {
              var files = Array.isArray(r && r.files) ? r.files : [];
              var msg = (r && r.err) ? String(r.err) : "";
              if (r && r.conflict) msg = "Merge conflict" + (files.length ? ": " + files.slice(0, 30).join(", ") : "");
              else if (r && r.dirty) msg = "Worktree has uncommitted changes" + (msg ? ": " + msg : "");
              if (!msg) msg = "merge failed";
              _wtErrNotice = _wtClip(msg, 2000);
              _wtSetButtonsDisabled(false);
              try { showToast("Worktree: " + _wtClip(msg, 200)); } catch (eWT0) {}
              loadWorktreePanel();
              return;
            }
            var commit = String(r.commit || "");
            var note = "Merged: " + commit;
            try { showToast(note); } catch (eWT2) {}
            _wtNotice = note;
            _wtSetButtonsDisabled(false);
            loadWorktreePanel();
          }).catch(function (e) {
            if (!_wtStill(myOp, sid)) return;
            var em = "Merge error: " + ((e && e.message) || "error");
            _wtErrNotice = _wtClip(em, 2000);
            _wtSetButtonsDisabled(false);
            try { showToast("Worktree: " + _wtClip(em, 200)); } catch (eWT0) {}
            loadWorktreePanel();
          });
        };

        var rejectBtn = el("button", "wt-btn wt-danger", "Reject");
        rejectBtn.type = "button";
        rejectBtn.id = "wtReject";
        rejectBtn.onclick = function () {
          var okc = false;
          try { okc = window.confirm("Reject and remove session worktree?\n" + wtPath); } catch (eWRC) { okc = false; }
          if (!okc) return;
          var myOp = ++_wtSeq;
          _wtSetButtonsDisabled(true);
          if (meta) meta.textContent = "reject…";
          if (st) { st.textContent = ""; st.className = "wt-status"; }
          fetchJSON("/session/worktree", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ sid: sid, action: "reject" }),
            timeout: 60000
          }).then(function (r) {
            if (!_wtStill(myOp, sid)) return;
            if (!r || r.ok === false) throw new Error((r && r.err) || "reject failed");
            try { showToast("Worktree rejected"); } catch (eWT3) {}
            _wtNotice = "Worktree rejected";
            _wtSetButtonsDisabled(false);
            loadWorktreePanel();
          }).catch(function (e) {
            if (!_wtStill(myOp, sid)) return;
            _wtFail(st, "Reject error: " + ((e && e.message) || "error"));
          });
        };

        var rm = el("button", "wt-btn wt-danger", "Remove worktree");
        rm.type = "button";
        rm.id = "wtRemove";
        rm.onclick = function () {
          var msg = "Remove session worktree?\n" + wtPath;
          var okc = false;
          try { okc = window.confirm(msg); } catch (eWC) { okc = false; }
          if (!okc) return;
          _wtRunAction(sid, "remove", {}, rm, "Worktree removed");
        };
        var act = el("div", "wt-actions");
        act.appendChild(diffBtn);
        act.appendChild(testBtn);
        act.appendChild(mergeBtn);
        act.appendChild(rejectBtn);
        act.appendChild(rm);
        body.appendChild(act);
      } else {
        var form = el("div", "wt-form");
        var rep = el("input");
        rep.type = "text";
        rep.id = "wtRepo";
        rep.placeholder = "Repo path (optional)";
        rep.setAttribute("aria-label", "Repo path (optional)");
        rep.autocomplete = "off";
        var nam = el("input");
        nam.type = "text";
        nam.id = "wtName";
        nam.placeholder = "name (optional)";
        nam.setAttribute("aria-label", "Worktree name (optional)");
        nam.autocomplete = "off";
        var cr = el("button", "wt-btn", "Create worktree");
        cr.type = "button";
        cr.id = "wtCreate";
        cr.onclick = function () {
          var repEl = $("wtRepo"), namEl = $("wtName");
          var repoV = String((repEl && repEl.value) || "").trim();
          var nameV = String((namEl && namEl.value) || "").trim();
          var extra = {};
          if (repoV) extra.repo = repoV;
          if (nameV) extra.name = nameV;
          _wtRunAction(sid, "create", extra, cr, function (r) {
            return "Worktree created: " + String((r && r.worktree) || "");
          });
        };
        form.appendChild(rep);
        form.appendChild(nam);
        form.appendChild(cr);
        body.appendChild(form);
      }
    }).catch(function (e) {
      if (my !== _wtSeq) return;
      var msg = (e && e.message) || "error";
      if (meta) meta.textContent = "error: " + msg;
      if (st) { st.textContent = msg; st.className = "wt-status err"; }
      if (body) {
        body.textContent = "";
        body.appendChild(el("p", "diff-info", "Worktree error: " + msg));
      }
    });
  }

  function humanSize(n) {
    n = Number(n) || 0;
    if (n < 1024) return n + " B";
    if (n < 1024 * 1024) return (n / 1024).toFixed(n < 10240 ? 1 : 0) + " KB";
    return (n / (1024 * 1024)).toFixed(1) + " MB";
  }

  /* DESKTOP_FILES_V1: real folder browser rooted in the user's workspace (not harness install dir). */
  var _fileBrowserPath = "";
  var _fileTreeCache = { dirs: [], files: [], path: "", parent: "", root: "", truncated: false };
  function loadFileTree(targetPath) {
    if (targetPath !== undefined) _fileBrowserPath = String(targetPath || "");
    var meta = $("fileTreeMeta");
    if (meta) meta.textContent = (_uiLang() === "en" ? "loading…" : "učitavam…");
    var url = "/files/list" + (_fileBrowserPath ? "?path=" + encodeURIComponent(_fileBrowserPath) : "");
    fetchJSON(url, { timeout: 15000 }).then(function (j) {
      if (!j || j.ok === false) throw new Error((j && j.err) || "error");
      _fileBrowserPath = String(j.path || _fileBrowserPath || "");
      _fileTreeCache = { dirs: j.dirs || [], files: j.files || [], path: j.path || "",
                         parent: j.parent || "", root: j.root || "", truncated: !!j.truncated };
      var pthEl = $("fileTreePath");
      if (pthEl) { pthEl.textContent = _fileTreeCache.path || ""; pthEl.title = _fileTreeCache.path || ""; }
      var ub = $("fileTreeUp");
      if (ub) { ub.disabled = !_fileTreeCache.parent; ub.title = _fileTreeCache.parent ? ("↑ " + _fileTreeCache.parent) : "Root"; }
      renderFileTreeList();
      if (meta) meta.textContent = _fileTreeCache.dirs.length + (_uiLang() === "en" ? " folders · " : " foldera · ") + _fileTreeCache.files.length + (_uiLang() === "en" ? " files" : " fajlova") + (_fileTreeCache.truncated ? " (truncated)" : "");
    }).catch(function (e) {
      if (meta) meta.textContent = "error: " + (e && e.message ? e.message : "?");
      var box = $("fileTree");
      if (box) { box.textContent = ""; box.appendChild(el("p", "diff-info", (_uiLang() === "en" ? "Cannot load folder: " : "Ne mogu učitati folder: ") + ((e && e.message) || ""))); }
    });
  }
  function renderFileTreeList() {
    var box = $("fileTree");
    if (!box) return;
    box.textContent = "";
    var inp = $("fileTreeSearch");
    var q = inp ? inp.value.trim().toLowerCase() : "";
    var dirs = (_fileTreeCache.dirs || []).filter(function (d) { return !q || String(d.name || "").toLowerCase().indexOf(q) >= 0; });
    var files = (_fileTreeCache.files || []).filter(function (f) { return !q || String(f.name || "").toLowerCase().indexOf(q) >= 0; });
    if (!dirs.length && !files.length) {
      box.appendChild(el("p", "diff-info", q ? (_uiLang() === "en" ? "Nothing matches in this folder." : "Ništa ne odgovara u ovom folderu.") : (_uiLang() === "en" ? "Empty folder." : "Prazan folder.")));
      return;
    }
    dirs.forEach(function (d) {
      var b = el("button", "ft-file ft-dir");
      b.type = "button";
      b.setAttribute("aria-label", "Folder " + d.name);
      b.title = d.path;
      b.appendChild(el("span", "ft-file-name", "▸ " + d.name));
      b.onclick = function () { _fileBrowserPath = d.path; loadFileTree(d.path); };
      box.appendChild(b);
    });
    files.forEach(function (f) {
      var b = el("button", "ft-file");
      b.type = "button";
      b.setAttribute("aria-label", "File " + f.path);
      b.title = f.path + " · " + humanSize(f.size);
      b.appendChild(el("span", "ft-file-name", f.name));
      b.appendChild(el("span", "ft-file-size", humanSize(f.size)));
      b.onclick = function () { openFileInTab(f.path, b); };
      box.appendChild(b);
    });
  }
  function openFileInTab(path, opener) {
    if (!path) return;
    /* openFileInTab name kept for compatibility; opens the in-app viewer/editor */
    try { openFileViewer(path); } catch (e) {
      try { showToast("File unavailable: " + ((e && e.message) || e), { ms: 4000 }); } catch (e2) {}
    }
  }

  function loadChanges() {
    var meta = $("changesMeta");
    if (meta) meta.textContent = "loading…";
    fetchJSON("/changes?limit=20", { timeout: 15000 }).then(function (j) {
      var items = (j && Array.isArray(j.changes)) ? j.changes : [];
      _changesCache = items;
      renderChanges(items);
      if (meta) meta.textContent = items.length + " changes" + (j && j.count ? " od " + j.count : "");
    }).catch(function (e) {
      if (meta) meta.textContent = "error: " + (e && e.message ? e.message : "?");
      var box = $("changesList");
      if (box) { box.textContent = ""; box.appendChild(el("p", "diff-info", "Cannot load changes.")); }
    });
  }
  function renderChanges(items) {
    var box = $("changesList");
    if (!box) return;
    box.textContent = "";
    if (!items.length) { box.appendChild(el("p", "diff-info", "No recorded changes.")); return; }
    items.forEach(function (c) {
      var card = el("div", "chg-card");
      var hd = el("div", "chg-head");
      hd.appendChild(el("span", "chg-time", String(c.ts_iso || "")));
      hd.appendChild(el("span", "chg-tool", String(c.tool || "tool")));
      hd.appendChild(el("span", "chg-status " + (c.status === "pending" ? "pending" : "ok"), String(c.status || "ok")));
      card.appendChild(hd);
      var files = Array.isArray(c.files) ? c.files : [];
      if (!files.length) card.appendChild(el("div", "chg-empty", "no files"));
      files.forEach(function (p) {
        var fp = (p && p.path) ? p.path : String(p || "");
        if (!fp) return;
        var b = el("button", "chg-file", fp);
        b.type = "button";
        b.setAttribute("aria-label", "Show file change " + fp);
        b.title = fp;
        b.onclick = function () { openChangeDiff(c, fp, b); };
        card.appendChild(b);
      });
      box.appendChild(card);
    });
  }
  function openChangeDiff(c, filePath, opener) {
    if (!c || !c.id) return;
    fetchJSON("/change/" + encodeURIComponent(c.id), { timeout: 15000 }).then(function (j) {
      var files = (j && Array.isArray(j.files) ? j.files : []).map(function (f) {
        return { path: f && f.path, diff: String((f && f.diff) || "") };
      }).filter(function (f) { return f.diff || cleanDiffPath(f.path) === cleanDiffPath(filePath); });
      if (!files.length) { showToast("No diff content for this change."); return; }
      openDiffModal({
        title: "Change · " + String(c.tool || "tool") + " · " + String(c.ts_iso || c.id || ""),
        files: files, path: filePath, opener: opener
      });
    }).catch(function (e) {
      showToast("Cannot load change: " + (e && e.message ? e.message : "?"));
    });
  }

  /* ---- init / events ---- */
  /* TERMINAL_PTY_V1 + TERM_XTERM_V1 (2026-12-02): real PTY on the server.
     Primary xterm.js (vendored, CSP 'self') -> TUI programs work too (vim, htop, mc);
     if xterm fails to load, the line fallback remains (pre + input) with ↑/↓ history. */
  var term = { tid: null, since: 0, timer: null, es: null, term: null, fit: null, xterm: false,
               hist: [], hi: -1, dead: false };

  function termClean(s) {
    return String(s || "")
      .replace(/\x1b\][^\x07]*\x07/g, "")
      .replace(/\x1b\[[0-9;?]*[A-Za-z]/g, "")
      .replace(/\x1b[()][A-Za-z0-9]/g, "")
      .replace(/\r\n/g, "\n")
      .replace(/\r/g, "\n");
  }

  function termFocus() {
    if (term.xterm && term.term) { try { term.term.focus(); return; } catch (e) {} }
    var i = $("termIn"); if (i) i.focus();
  }

  function termInitX() {
    try {
      if (!window.Terminal) return false;
      var el0 = $("termX");
      if (!el0) return false;
      var t = new window.Terminal({
        cursorBlink: true, fontSize: 12.5, scrollback: 5000, convertEol: false,
        fontFamily: 'ui-monospace, Menlo, Consolas, "DejaVu Sans Mono", monospace',
        theme: { background: "#0d1117", foreground: "#e6edf3", cursor: "#5ac8fa",
                 selectionBackground: "#264f78" }
      });
      term.fit = (window.FitAddon && window.FitAddon.FitAddon) ? new window.FitAddon.FitAddon() : null;
      t.open(el0);
      if (term.fit) { try { t.loadAddon(term.fit); } catch (e) {} }
      t.onData(function (d) { termSend(d); });
      term.term = t;
      term.xterm = true;
      try { document.body.classList.add("term-xterm"); } catch (e) {}
      return true;
    } catch (e) {
      term.xterm = false;
      return false;
    }
  }

  function termApplyMode() {
    /* xterm works -> hide the line fallback; otherwise SHOW it (previously hidden in HTML) */
    try {
      var pre = $("termOut");
      var row = document.querySelector("#termPanel .term-inrow");
      if (term.xterm) {
        if (pre) pre.hidden = true;
        if (row) row.hidden = true;
      } else {
        if (pre) pre.hidden = false;
        if (row) row.hidden = false;
      }
    } catch (e) {}
  }

  function termFitNow() {
    try {
      if (!term.xterm || !term.term) return;
      if (term.fit) term.fit.fit();
      var cols = term.term.cols || 80, rows = term.term.rows || 24;
      if (term.tid) {
        fetchJSON("/term/resize", {
          method: "POST", timeout: 6000,
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ tid: term.tid, cols: cols, rows: rows })
        }).catch(function () {});
      }
    } catch (e) {}
  }

  function termShow(on) {
    var p = $("termPanel");
    if (!p) return;
    if (on && splitActive()) {
      try { var _dp = $("devPanel"); if (_dp && !_dp.hidden) closeDevPanel(); } catch (e0) {}
      try { var _em2 = $("editorModal"); if (_em2) _em2.hidden = true; } catch (e1) {}
      try { var _fm2 = $("fileViewer"); if (_fm2) _fm2.hidden = true; } catch (e2) {}
    }
    p.hidden = !on;
    if (on && splitActive()) { try { splitSyncPanels(); } catch (e3) {} }
    try { localStorage.setItem("gama.term.open", on ? "1" : "0"); } catch (e) {}
    var b = $("termBtn"); if (b) b.classList.toggle("active", !!on);
    if (on) {
      if (!term.tid) termOpen();
      else {
        termFitNow(); termFocus();
        if (!term.dead) { try { termStartStream(); } catch (eTS0) {} }  /* TERM_SHOW_RESTREAM_V1 */
      }
    } else {
      termStopStream();
    }
  }

  function termToggle() { var p = $("termPanel"); termShow(!!(p && p.hidden)); }

  function termAppend(txt) {
    if (!txt) return;
    if (term.xterm && term.term) { try { term.term.write(String(txt)); return; } catch (e) {} }
    var o = $("termOut");
    if (!o) return;
    var stick = (o.scrollTop + o.clientHeight) >= (o.scrollHeight - 40);
    o.textContent += termClean(txt);
    if (o.textContent.length > 500000) o.textContent = o.textContent.slice(-380000);
    if (stick) o.scrollTop = o.scrollHeight;
  }

  function termMark(dead) {
    var st = $("termState");
    if (st) st.textContent = dead ? "finished" : "alive";
    if (dead) { term.dead = true; termStopStream(); }
  }

  function termPoll() {
    if (!term.tid) return;
    fetchJSON("/term/output?tid=" + encodeURIComponent(term.tid) + "&since=" + term.since, { timeout: 8000 })
      .then(function (r) {
        if (!r || !r.ok) return;
        if (typeof r.next === "number") term.since = r.next;
        if (r.data) termAppend(r.data);
        if (r.alive === false) termMark(true);
      }).catch(function () {});
  }

  function termStopStream() {
    if (term.timer) { clearInterval(term.timer); term.timer = null; }
    if (term.es) { try { term.es.close(); } catch (e) {} term.es = null; }
    try { term.wantStream = false; term.streamSeq = (term.streamSeq || 0) + 1; } catch (eS0) {}
  }
  var termStopPoll = termStopStream;

  function termStartStream() {
    termStopStream();
    var ES = window.EventSource;
    var tid0 = term.tid;
    if (!ES || !tid0) { term.timer = setInterval(termPoll, 500); return; }
    term.wantStream = true;
    var seq = term.streamSeq;
    fetchJSON("/term/ticket", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ tid: tid0 }), timeout: 5000
    }).then(function (r) {
      if (!term.wantStream || term.streamSeq !== seq || term.tid !== tid0) return;
      if (!r || !r.ticket) throw new Error("no term ticket");
      var u = "/term/stream?tid=" + encodeURIComponent(tid0) + "&ticket=" + encodeURIComponent(r.ticket);
      var es = new ES(u);
      term.es = es;
      es.onmessage = function (ev) {
        var j = null;
        try { j = JSON.parse(ev.data); } catch (e) {}
        if (!j) return;
        term.since = j.next || term.since;
        if (j.d) termAppend(j.d);
        if (j.alive === false) termMark(true);
      };
      es.addEventListener("end", function () { termMark(true); });
      es.onerror = function () {
        // fallback: if SSE fails (proxy/old browser), switch to polling (X-Token header)
        if (term.es === es) { try { term.es.close(); } catch (e) {} term.es = null; }
        if (term.wantStream && !term.timer && !term.dead) term.timer = setInterval(termPoll, 600);
      };
    }).catch(function () {
      if (term.wantStream && term.streamSeq === seq && !term.timer && !term.dead) term.timer = setInterval(termPoll, 500);
    });
  }

  function termOpen() {
    var st = $("termState"); if (st) st.textContent = "otvaram…";
    var cwd = "";
    try { cwd = localStorage.getItem("gama.term.cwd") || ""; } catch (e) {}
    fetchJSON("/term/open", {
      method: "POST", timeout: 15000,
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ sid: getSid(), cwd: cwd, cols: 140, rows: 40 })
    }).then(function (r) {
      if (!r || !r.ok) throw new Error((r && r.err) || "cannot open terminal");
      term.tid = r.tid; term.since = 0; term.dead = false;
      var c = $("termCwd"); if (c) c.textContent = r.cwd || "";
      var o = $("termOut"); if (o) o.textContent = "";
      if (term.xterm && term.term) { try { term.term.reset(); } catch (e) {} }
      termMark(false);
      termFitNow();
      termStartStream();
      termFocus();
    }).catch(function (e) {
      var st3 = $("termState"); if (st3) st3.textContent = "error";
      termAppend("\n[terminal] " + (e && e.message ? e.message : "error") + "\n");
    });
  }

  var _termQ = [], _termBusy = false;

  function termSend(data) {
    if (!term.tid) { termOpen(); return; }
    if (term.dead) {
      if (data === "\r") { return; }
      termAppend("\n[terminal] session ended — open a new one (⟳)\n");
      return;
    }
    // TERM_INPUT_ORDER_V1 (2026-12-02): xterm salje svaki otkucaj posebno; paralelni POST-ovi
    // arrived mixed ("stty size" -> "yize ch") so characters get lost. Hence row + serial sending.
    _termQ.push(String(data));
    termFlushQ();
  }

  function termFlushQ() {
    if (_termBusy || !_termQ.length || !term.tid) return;
    var chunk = _termQ.join("");
    _termQ = [];
    _termBusy = true;
    fetchJSON("/term/input", {
      method: "POST", timeout: 10000,
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ tid: term.tid, data: chunk })
    }).catch(function () {
    }).then(function () {
      _termBusy = false;
      if (_termQ.length) termFlushQ();
    });
  }

  function termRun() {
    var i = $("termIn");
    if (!i) return;
    var line = i.value;
    i.value = "";
    if (line.trim()) { term.hist.push(line); if (term.hist.length > 200) term.hist.shift(); }
    term.hi = -1;
    termSend(line + "\n");
  }

  function termRestart() {
    if (term.tid) fetchJSON("/term/close", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ tid: term.tid })
    }).catch(function () {});
    termStopStream(); term.tid = null; term.since = 0; term.dead = false;
    var o = $("termOut"); if (o) o.textContent = "";
    if (term.xterm && term.term) { try { term.term.reset(); } catch (e) {} }
    termOpen();
  }

  function initTerminal() {
    if (!$("termPanel")) return;
    termInitX();
    termApplyMode();
    var b = $("termBtn");
    if (b) b.addEventListener("click", termToggle);
    var c = $("termClose"); if (c) c.addEventListener("click", function () { termShow(false); });
    var r = $("termRestart"); if (r) r.addEventListener("click", termRestart);
    var cl = $("termClear"); if (cl) cl.addEventListener("click", function () {
      if (term.xterm && term.term) { try { term.term.clear(); return; } catch (e) {} }
      var o = $("termOut"); if (o) o.textContent = "";
    });
    var k = $("termCtrlC"); if (k) k.addEventListener("click", function () { termSend("\x03"); termFocus(); });
    var i = $("termIn");
    if (i) {
      i.addEventListener("keydown", function (e) {
        if (e.key === "Enter") { e.preventDefault(); termRun(); }
        else if (e.key === "ArrowUp") {
          e.preventDefault();
          if (term.hist.length) { term.hi = term.hi < 0 ? term.hist.length - 1 : Math.max(0, term.hi - 1); i.value = term.hist[term.hi] || ""; }
        } else if (e.key === "ArrowDown") {
          e.preventDefault();
          if (term.hi >= 0) { term.hi++; if (term.hi >= term.hist.length) { term.hi = -1; i.value = ""; } else i.value = term.hist[term.hi] || ""; }
        } else if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); termShow(false); }
      });
    }
    document.addEventListener("keydown", function (e) {
      if (e.ctrlKey && (e.key === "`" || e.code === "Backquote")) { e.preventDefault(); termToggle(); }
    });
    try {
      if (window.ResizeObserver && $("termX")) {
        var ro = new ResizeObserver(function () { termFitNow(); });
        ro.observe($("termX"));
      }
    } catch (e) {}
    try { if (localStorage.getItem("gama.term.open") === "1") termShow(true); } catch (e) {}
  }

  function toolModeCurrent() {
    try { var s = $("toolModeSel"); var v = s ? String(s.value || "") : ""; if (!v) v = localStorage.getItem("gama_tool_mode") || "lean"; return v || "lean"; } catch (e) { return "lean"; }
  }
  function loadToolModes() {
    try {
      fetchJSON("/tool-modes", { timeout: 6000 }).then(function (j) {
        if (!j || !Array.isArray(j.modes)) return;
        var s = $("toolModeSel"); if (!s) return;
        var cur = localStorage.getItem("gama_tool_mode") || j.current || j.default || "lean";
        s.textContent = "";
        var seen = {};
        j.modes.forEach(function (m) {
          if (!m || !m.id || seen[m.id]) return; seen[m.id] = 1;
          var o = document.createElement("option");
          o.value = m.id; o.textContent = String(m.label || m.id) + (m.public === false ? " 🔒" : "");
          s.appendChild(o);
        });
        try { if (!seen[cur]) cur = j.current || j.default || "lean"; if (seen[cur]) s.value = cur; } catch (eS) {}
      }).catch(function () {});
    } catch (e) {}
  }
  function initToolModePicker() {
    try {
      var s = $("toolModeSel"); if (!s) return;
      var saved = localStorage.getItem("gama_tool_mode");
      if (saved) { try { s.value = saved; } catch (e0) {} }
      s.addEventListener("change", function () {
        try { localStorage.setItem("gama_tool_mode", s.value || "lean"); } catch (e1) {}
        try { if (typeof showToast === "function") showToast("Tool mode: " + (s.value || "lean")); } catch (e2) {}
      });
      loadToolModes();
    } catch (e) {}
  }
  function initProfilePicker() {
    /* AGENT_PICKER_V1 (2026-12-02): agent profile in the UI (previously only ?profile= in the URL).
       Auto = no header (harness default), Code/Business/General = X-Gama-Profile on every call. */
    var sel = $("profileSel");
    if (!sel) return;
    try { sel.value = currentProfile() || ""; } catch (e) {}
    var _chip0 = $("slProfile");
    if (_chip0) _chip0.textContent = "profile: " + (currentProfile() || "auto");
    sel.addEventListener("change", function () {
      var v = String(sel.value || "").toLowerCase();
      try {
        if (v) localStorage.setItem("gama.profile", v);
        else localStorage.removeItem("gama.profile");
      } catch (e) {}
      var chip = $("slProfile");
      if (chip) chip.textContent = "profile: " + (v || "auto");
      try {  /* PROFILE_PRESET_APPLY_V1 */
        var _pp = JSON.parse(localStorage.getItem("gama_profile_preset_" + (v || "auto")) || "null");
        if (_pp && _pp.model) { try { chooseModel(_pp.model, { skipServer: true }); } catch (ePP1) {} }
        if (_pp && _pp.effort) { try { setReasoningEffort(_pp.effort); } catch (ePP2) {} }
        if (_pp) { try { if (typeof showToast === "function") showToast("Applied profile preset: " + (_pp.model || "auto") + (_pp.effort && _pp.effort !== "auto" ? " · " + _pp.effort : "")); } catch (ePP3) {} }
      } catch (ePP0) {}
      appendMsg("bot", el("div", "bubble muted",
        "Agent profile: " + (v ? v : "auto (harness default)")));
      try { ping(); } catch (e) {}
    });
  }

  var _bootUrlSid = "", _hadLocalSid = "";
  /* BACKGROUND_ACTIVITY_V1: compact live strip above composer (subagents / shells / bg jobs) */
  var _bgActivityTimer = null;
  var _bgActivityLast = 0;
  function _bgAgeText(sec) {
    var n = Math.max(0, Math.round(Number(sec) || 0));
    if (n >= 3600) return Math.floor(n / 3600) + "h " + Math.floor((n % 3600) / 60) + "m";
    if (n >= 60) return Math.floor(n / 60) + "m " + (n % 60) + "s";
    return n + "s";
  }
  function updateBgActivity() {
    try {
      var box = $("bgActivity");
      if (!box || !token()) { if (box) box.hidden = true; return; }
      if (Date.now() - _bgActivityLast < 1200) return;
      _bgActivityLast = Date.now();
      fetchJSON("/agents/status", { timeout: 5000 }).then(function (j) {
        try {
          var sid = String(getSid() || "");
          var nowS = Math.floor(Date.now() / 1000);
          var items = [];
          (j && Array.isArray(j.subagents) ? j.subagents : []).forEach(function (x) {
            if (!x || x.status !== "running") return;
            var ps = String(x.parent_sid || "");
            if (ps && sid && ps !== sid) return;
            var subId = String(x.sub_sid || x.id || "");
            var label = String(x.description || x.role || x.id || "subagent").slice(0, 32);
            var ts = Number(x.ts || x.since || 0);
            if (ts > 100000000000) ts = Math.floor(ts / 1000);
            var age = ts ? Math.max(0, nowS - ts) : (Number(x.age_s) || 0);
            items.push({ kind: "subagent", id: subId, label: "⛓ " + label + " · " + _bgAgeText(age), sid: subId, cancel: true });
          });
          (j && Array.isArray(j.processes) ? j.processes : []).forEach(function (x) {
            if (!x) return;
            var ps = String(x.sid || "");
            if (ps && sid && ps !== sid) return;
            items.push({ kind: "process", id: String(x.pid || ""), label: "$ " + String(x.cmd || "process").slice(0, 42) + " · " + _bgAgeText(x.age_s) });
          });
          (j && Array.isArray(j.jobs) ? j.jobs : []).forEach(function (x) {
            if (!x || (x.status && x.status !== "running")) return;
            var ps = String(x.sid || "");
            if (ps && sid && ps !== sid) return;
            items.push({ kind: "job", id: String(x.id || ""), label: "▷ job " + String(x.preview || x.id || "").slice(0, 34) });
          });
          try {
            var _dl = _delegations[sid] || {};
            if (Object.keys(_dl).length) {
              fetchJSON("/subagents/status", { timeout: 4000 }).then(function (sj) { try { syncDelegations(sid, sj); } catch (eSD2) {} }).catch(function () {});
            }
          } catch (eSD1) {}
          box.textContent = "";
          if (!items.length) { box.hidden = true; return; }
          box.hidden = false;
          items.slice(0, 10).forEach(function (it) {
            var chip = el("span", "bg-chip bg-" + it.kind);
            chip.textContent = it.label;
            chip.style.cssText = "display:inline-flex;align-items:center;gap:4px;padding:2px 7px;border-radius:999px;border:1px solid var(--c-line,#2b3e56);background:var(--c-panel2,#111c2a);color:var(--c-fg,#e6edf3);font-size:11px;max-width:100%;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;";
            if (it.sid && it.kind === "subagent") {
              chip.style.cursor = "pointer";
              chip.title = _uiLang() === "en" ? "Open subagent session" : "Otvori subagent sesiju";
              chip.addEventListener("click", function () { try { openSession(String(it.sid)); } catch (eBG1) {} });
            }
            if (it.cancel) {
              var xb = el("button", "bg-chip-x", "×");
              xb.type = "button";
              xb.title = _uiLang() === "en" ? "Stop subagent" : "Zaustavi subagenta";
              xb.setAttribute("aria-label", "Stop subagent");
              xb.style.cssText = "border:0;background:transparent;color:var(--c-muted,#8b949e);cursor:pointer;font-size:13px;line-height:1;padding:0 1px;";
              xb.addEventListener("click", function (ev) {
                if (ev) { ev.preventDefault(); ev.stopPropagation(); }
                fetchJSON("/subagents/cancel", { method: "POST", headers: { "Content-Type": "application/json" },
                  body: JSON.stringify({ id: it.id }) }).then(function () { _bgActivityLast = 0; updateBgActivity(); }).catch(function () {});
              });
              chip.appendChild(xb);
            }
            box.appendChild(chip);
          });
        } catch (eBG2) {}
      }).catch(function () { try { var b = $("bgActivity"); if (b) b.hidden = true; } catch (eBG3) {} });
    } catch (eBG4) {}
  }
  function startBgActivity() {
    if (_bgActivityTimer) return;
    updateBgActivity();
    _bgActivityTimer = setInterval(function () { if (!document.hidden) updateBgActivity(); }, 3000);
  }

  function init() {
    try { _bootUrlSid = new URLSearchParams(location.search).get("sid") || ""; } catch (eBUS) { _bootUrlSid = ""; }
    try { _hadLocalSid = localStorage.getItem(SID_KEY) || ""; } catch (eHLS) { _hadLocalSid = ""; }
    try { _hadLocalTabs = !!(localStorage.getItem(TABS_KEY) && loadTabs().length); } catch (eHLT) { _hadLocalTabs = false; }
    tokenFromUrl();
    profileFromUrl();
    try {
      _authGate = autoDeviceAuth().catch(function () {}).then(function () { _authGate = null; });
    } catch (eDA0) {}
    stickInit(); /* STICK_BOTTOM_V1: auto-prati dno razgovora */
    initTerminal();
    initEditor();
    initProfilePicker();
    loadTheme();
    try { applySrMode(); } catch (eSRM0) {}
    initUndo();
    initComposer();
    initPreviewFullWidth();
    initAttachments();
    initVoiceButtons();
    initTakeoverPreview();
    initUndoEdit();
    initModelPicker();
    /* BYOK release: no forced default model; server uses active provider model. */
    try { if (localStorage.getItem("gama_focus") === "1") document.body.classList.add("focus-mode"); } catch (e1) {}
    try { window.__renderDiffCard = renderDiffCard; } catch (e0) {}  // TEST_HOOK_DIFF_V1
    initSidebarResizer();
    initSplitPane();
    try { if (window.GamaFeedback && window.GamaFeedback.start) window.GamaFeedback.start(); } catch (e) {}
    try { if ($("token")) $("token").value = localStorage.getItem(TOKEN_KEY) || ""; } catch (e) {}
    applyTokenVisibility();
    hideAuthBanner();
    try {  /* CROSS_DEVICE_SID_URL_V1: /ui?sid=<sid> opens that session on any device with a token */
      var _usid = _bootUrlSid || "";
      if (/^[A-Za-z0-9._:-]{4,160}$/.test(_usid)) {
        setSid(_usid);
        try { ensureTab(_usid); } catch (eUS1) {}
        try { renderSessionTabs(); } catch (eUS2) {}
      }
      _tabsSyncFromServer();
    } catch (eUS0) {}
    try {
      var _ag = _authGate;
      if (_ag) {
        _ag.then(function () {
          hideAuthBanner();
          try { setSid(getSid()); } catch (eS) {}
          try { refreshProviderBanner(); } catch (ePB) {}
          if (!token()) showAuthBanner("Lost connection to server — check network (token is obtained automatically).");
          else setTimeout(function () { try { refreshCurrentSession(); } catch (eR0) {} }, 300);
        });
      } else if (!token()) {
        showAuthBanner("Lost connection to server — check network (token is obtained automatically).");
      }
    } catch (eDA) {}
    try { refreshResume(); } catch (e) {}
    try { setTimeout(_consumeSharedTarget, 600); } catch (eSC1) {}
    try { setTimeout(loadBgJobsResume, 1200); } catch (eBG0b) {}
    if ($("token")) $("token").addEventListener("change", function () {
      try { localStorage.setItem(TOKEN_KEY, token()); } catch (e) {}
      applyTokenVisibility();
      if (token()) hideAuthBanner();
      else showAuthBanner();
      ping(); loadStats(); loadSessions(); try { loadToolModes(); } catch (eTM2) {}
      try { refreshProviderBanner(); } catch (ePB2) {}
      try { _resumeTries = 0; refreshResume(); } catch (e) {}
      setTimeout(restoreDraft, 400);
    });
    if ($("connectToken")) $("connectToken").addEventListener("click", focusToken);
    setSid(getSid());
    try { _renderSubBanner(); } catch (eInitSub) {}
    ensureTab(getSid());
    renderSessionTabs();
    restoreLog();
    try { renderAttachments(); renderQueueChip(); syncComposerState(); } catch (eInitAQ) {}
    try { loadInputDraft(getSid()); } catch (eDinit) {}
    try { applyTimelinePreset(timelinePreset(), true); } catch (eTL0) {}
    try { startBgActivity(); } catch (eBG5) {}
    setTimeout(restoreDraft, 500);  /* DRAFT_RELOAD_V1 */
    renderRecentSessions();
    renderTodo(null);
    loadTodos();
    loadModels();
    try { initToolModePicker(); } catch (eTMP) {}
    var ms = $("modelSearch");
    if (ms) ms.addEventListener("input", function () { renderModels(ms.value); });
    var msel = $("model");
    if (msel) msel.addEventListener("change", function () { updateModelChip(); });
    loadSessions();
    try { if (token()) setTimeout(function () { try { refreshCurrentSession(); } catch (eR1) {} }, 500); } catch (eR2) {}
    if ($("sessions")) $("sessions").addEventListener("change", function () {
      var s = ($("sessions").value || "").trim();
      if (s) openSession(s);
    });
    if ($("sessionSearch")) $("sessionSearch").addEventListener("input", function () {
      renderSessionList();
      try { scheduleSessionSearch($("sessionSearch").value); } catch (e) {}
    });
    /* SESSION_TREE_UI_V1: Branches toggle (sidebar) */
    _sessionTreeOpen = _sessionTreeLoadOpen();
    _sessionTreeSetToggle(_sessionTreeOpen);
    if ($("sessionTreeToggle")) $("sessionTreeToggle").addEventListener("click", function () {
      _sessionTreeOpen = !_sessionTreeOpen;
      _sessionTreeSaveOpen();
      _sessionTreeSetToggle(_sessionTreeOpen);
      if (_sessionTreeOpen) { try { loadSessionTree(); } catch (eST0) {} }
    });
    if (_sessionTreeOpen) { try { loadSessionTree(); } catch (eST1) {} }

    var form = $("sendForm");
    if (form) form.addEventListener("submit", function (ev) {
      ev.preventDefault();
      send($("input").value);        // SEND_SEPARATE_V1: Send always sends (or queues), Stop is #stop
    });
    else if ($("send")) $("send").addEventListener("click", function (ev) {
      ev.preventDefault();
      var inp = $("input");
      send(inp ? inp.value : "");
    });
    if ($("stop")) $("stop").addEventListener("click", function (ev) { if (ev && ev.preventDefault) ev.preventDefault(); stopRun(); });

    if ($("newSession")) $("newSession").addEventListener("click", newSessionTab);
    if ($("newTabBtn")) $("newTabBtn").addEventListener("click", newSessionTab);
    if ($("tabPrev")) $("tabPrev").addEventListener("click", function (ev) { if (ev) ev.preventDefault(); switchRelativeTab(-1); });
    if ($("tabNext")) $("tabNext").addEventListener("click", function (ev) { if (ev) ev.preventDefault(); switchRelativeTab(1); });
    if ($("deleteSession")) $("deleteSession").addEventListener("click", deleteSession);
    if ($("renameSession")) $("renameSession").addEventListener("click", function () { renameSession(getSid()); });
    if ($("forkSession")) $("forkSession").addEventListener("click", function () { forkSession(getSid()); });
    if ($("shareSession")) $("shareSession").addEventListener("click", function () { shareSession(getSid()); });
    if ($("exportSession")) $("exportSession").addEventListener("click", function () { exportSession(getSid()); });
    initOptionMenus();

    // SIDEBAR_TOGGLE_V1 (2026-11-14): the button opens/closes (previously it only opened)
    if ($("sidebarToggle")) $("sidebarToggle").addEventListener("click", function () {
      // SIDEBAR_COLLAPSE_V1 (2026-11-15): desktop = minimizuj/prikazi sidebar; mobilni = overlay
      var desk = false;
      try { desk = window.matchMedia("(min-width: 901px)").matches; } catch (e0) {}
      if (desk) {
        document.body.classList.toggle("sidebar-collapsed");
        try { localStorage.setItem("gama_sidebar_collapsed", document.body.classList.contains("sidebar-collapsed") ? "1" : "0"); } catch (e1) {}
      } else {
        if (document.body.classList.contains("nav-open")) closeSidebar(); else openSidebar();
      }
    });
    try { if (localStorage.getItem("gama_sidebar_collapsed") === "1") document.body.classList.add("sidebar-collapsed"); } catch (e2) {}
    if ($("sidebarClose")) $("sidebarClose").addEventListener("click", closeSidebar);
    if ($("sidebarBackdrop")) $("sidebarBackdrop").addEventListener("click", function () {
      closeSidebar();
      if (_ctxOpen && isMobileCtx()) { _ctxOpen = false; applyCtx(); }
    });
    if ($("contextToggle")) $("contextToggle").addEventListener("click", toggleCtx);
    if ($("contextClose")) $("contextClose").addEventListener("click", function () { _ctxOpen = false; applyCtx(); });
    _ctxOpen = false;  /* CTX_CLOSED_DEFAULT_V1 */
    applyCtx();
    window.addEventListener("resize", applyCtx);

    document.querySelectorAll(".tab").forEach(function (b) {
      b.addEventListener("click", function (ev) {
        /* SPLIT_PANE_V1: pane tabs have data-tab; action buttons (Files/Terminal/Split) do not change the tab */
        var _t = b.getAttribute("data-tab");
        if (!_t) return;
        document.querySelectorAll(".tab").forEach(function (x) { x.classList.remove("active"); });
        document.querySelectorAll(".pane").forEach(function (p) { p.classList.remove("active"); });
        b.classList.add("active");
        var name = b.getAttribute("data-tab");
        var pane = $("tab-" + name);
        if (pane) pane.classList.add("active");
        var crumb = $("crumbTitle"); if (crumb) crumb.textContent = name;
        if (name === "metrics") loadStats();
        else if (name === "admin") loadAdmin();
          });
    });
    if ($("reloadStats")) $("reloadStats").addEventListener("click", loadStats);
    if ($("reloadAdmin")) $("reloadAdmin").addEventListener("click", loadAdmin);
    if ($("reloadSystem")) $("reloadSystem").addEventListener("click", loadSystem);

    if ($("themeBtn")) $("themeBtn").addEventListener("click", cycleTheme);
    if ($("helpBtn")) $("helpBtn").addEventListener("click", toggleHelp);
    if ($("helpClose")) $("helpClose").addEventListener("click", closeHelp);

    var pm = $("paletteModal");
    if (pm) pm.addEventListener("click", function (ev) { if (ev.target === pm) closePalette(); });
    trapTab(pm);
    var hm = $("helpModal");
    if (hm) hm.addEventListener("click", function (ev) { if (ev.target === hm) closeHelp(); });
    trapTab(hm);
    var pin = $("paletteInput");
    if (pin) {
      pin.addEventListener("input", function () { _pIdx = 0; renderPalette(pin.value); });
      pin.addEventListener("keydown", function (ev) {
        if (ev.key === "ArrowDown") { ev.preventDefault(); ev.stopPropagation(); movePalette(1); }
        else if (ev.key === "ArrowUp") { ev.preventDefault(); ev.stopPropagation(); movePalette(-1); }
        else if (ev.key === "Enter") { ev.preventDefault(); ev.stopPropagation(); runPalette(_pItems[_pIdx]); }
        else if (ev.key === "Escape") { ev.preventDefault(); ev.stopPropagation(); closePalette(); }
      });
    }

    var _lastEscTs = 0;
    document.addEventListener("keydown", function (ev) {
      if (ev.key !== "Escape") { _lastEscTs = 0; }
      var kb = loadKeybinds();
      var ae = document.activeElement;
      var tag = ae && ae.tagName ? ae.tagName : "";
      var typing = tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT";
      if (matchKey(ev, kb.palette)) { ev.preventDefault(); togglePalette(); return; }
      if (matchKey(ev, kb.help) || (ev.ctrlKey && (ev.key === "/" || ev.key === "?"))) {
        ev.preventDefault(); toggleHelp(); return;
      }
      if (ev.key === "Escape") {
        var moreEl = $("moreMenu"), compEl = $("composerMenu");
        if ((moreEl && !moreEl.hidden) || (compEl && !compEl.hidden)) { closeMore(); ev.preventDefault(); return; }
        var mmEl = $("modelMenu");
        if (mmEl && !mmEl.hidden) { closeModelMenu(true); ev.preventDefault(); return; }
        if ((ev.ctrlKey || ev.metaKey) && (ev.key === "f" || ev.key === "F")) { ev.preventDefault(); openFind(); return; }
        var _edmEsc = $("editorModal");
        if (_edmEsc && !_edmEsc.hidden) { closeEditorSafe(); ev.preventDefault(); return; }  /* ESC_MODAL_PRIORITY_V2 */
        var _fbmEsc = $("findBar");
        if (_fbmEsc && !_fbmEsc.hidden) { closeFind(); ev.preventDefault(); return; }
        var _fvm = $("fileViewer");
        if (_fvm && !_fvm.hidden) { closeFileViewer(); ev.preventDefault(); return; }
        var _tm = $("themeModal");
        if (_tm && !_tm.hidden) { closeThemeGrid(); ev.preventDefault(); return; }
        var _um = $("usageModal");
        if (_um && !_um.hidden) { closeUsageModal(); ev.preventDefault(); return; }
        if (mcpSettingsOpen()) { closeMcpSettings(); ev.preventDefault(); return; }  /* MCP_SETTINGS_PANEL_V1 */
        if (diffModalOpen()) { closeDiffModal(); ev.preventDefault(); return; }  /* IDE_VIEWS_V1 */
        var _imEsc = $("importModal");
        if (_imEsc && !_imEsc.hidden) { closeImportModal(); ev.preventDefault(); return; }  /* SESSION_IMPORT_UI_V1 */
        if ($("shareModal") && !$("shareModal").hidden) { closeShareModal(); ev.preventDefault(); return; }  /* SHARE_UI_V1 */
        if (devPanelOpen()) { closeDevPanel(); ev.preventDefault(); return; }    /* IDE_VIEWS_V1 */
        var helpEl = $("helpModal");
        if (helpEl && !helpEl.hidden) { closeHelp(); ev.preventDefault(); return; }
        var palEl = $("paletteModal");
        if (palEl && !palEl.hidden) { closePalette(); ev.preventDefault(); return; }
        if (_menuKind) { hideMenu(); ev.preventDefault(); return; }
        var _umEsc = $("updateModal");
        if (_umEsc && !_umEsc.hidden) { _umEsc.hidden = true; ev.preventDefault(); return; }  /* UPDATE_MODAL_ESC_V1 */
        var _trm = $("transcriptModal");
        if (_trm && !_trm.hidden) { _trm.hidden = true; ev.preventDefault(); return; }
        if (agentsModalOpen()) { closeAgentsModal(); ev.preventDefault(); return; }  /* ESC_MODAL_PRIORITY_V1 */
        if (sendIsStop()) { ev.preventDefault(); stopRun(); return; }
        var _escNow = Date.now();
        if (_lastEscTs && (_escNow - _lastEscTs) <= 550) {
          _lastEscTs = 0;
          ev.preventDefault();
          try { rewindSession(); } catch (eEsc) {}
          return;
        }
        _lastEscTs = _escNow;
        if (typing) return;  /* ESC_IN_INPUT_V1: Esc u inputu ne zatvara Context panel */
        if (_ctxOpen) { _ctxOpen = false; applyCtx(); ev.preventDefault(); return; }
        if (document.body.classList.contains("nav-open")) { closeSidebar(); ev.preventDefault(); return; }
        return;
      }
      if (ev.altKey && (ev.key === "ArrowLeft" || ev.key === "ArrowRight")) {
        ev.preventDefault(); switchRelativeTab(ev.key === "ArrowRight" ? 1 : -1); return;
      }
      if (matchKey(ev, kb.stop) && sendIsStop()) { ev.preventDefault(); stopRun(); return; }
      if (ev.ctrlKey && !ev.shiftKey && !ev.altKey && (ev.key === "o" || ev.key === "O")) {
        ev.preventDefault(); openTranscript(); return;
      }
      if ((ev.ctrlKey || ev.metaKey) && !ev.altKey && !ev.shiftKey && (ev.key === "r" || ev.key === "R")) {
        ev.preventDefault();
        try { loadSessions(); openSession(getSid()); } catch (eCr) {}
        showToast("Session refreshed");
        return;
      }
      if (ev.altKey && !ev.ctrlKey && !ev.metaKey && !ev.shiftKey && (ev.key === "p" || ev.key === "P")) {
        ev.preventDefault(); toggleMode(); showToast("Mode: " + loadMode()); return;
      }
      if (ev.shiftKey && !ev.ctrlKey && !ev.altKey && !ev.metaKey && ev.key === "Tab") {
        if (!document.querySelector(".modal:not([hidden])")) {
          ev.preventDefault(); cyclePermissionMode(); return;
        }
      }
      if (typing) return;
      if (matchKey(ev, kb["new"])) { ev.preventDefault(); var b = $("newSession"); if (b) b.click(); return; }
      if (ev.ctrlKey && ev.shiftKey && (ev.key === "t" || ev.key === "T")) {
        ev.preventDefault(); if (!reopenClosedTab()) showToast("No closed tab to reopen"); return;
      }
      if (matchKey(ev, kb.model)) { ev.preventDefault(); nextModel(); return; }
      if (ev.key === "?") { ev.preventDefault(); toggleHelp(); return; }
      if (!ev.ctrlKey && !ev.metaKey && !ev.altKey && (ev.key === "t" || ev.key === "T")) { cycleTheme(); return; }
      if (ev.altKey && (ev.key === "n" || ev.key === "N")) {
        ev.preventDefault(); var b2 = $("newSession"); if (b2) b2.click();
      }
    });

    // AGENTS_VIEW_V1 (22.12.2026): modal roster
    if ($("agentsBtn")) $("agentsBtn").addEventListener("click", function () { if (agentsModalOpen()) closeAgentsModal(); else openAgentsModal(); });
    if ($("agentsClose")) $("agentsClose").addEventListener("click", closeAgentsModal);
    if ($("agentsReload")) $("agentsReload").addEventListener("click", loadAgentsView);
    if ($("agentsModal")) {
      $("agentsModal").addEventListener("click", function (ev) { if (ev.target === $("agentsModal")) closeAgentsModal(); });
      $("agentsModal").addEventListener("keydown", function (ev) {
        if ((ev.key === "Enter" || ev.key === " ") && ev.target && ev.target.classList && ev.target.classList.contains("av-row")) {
          ev.preventDefault(); ev.target.click();
        }
      });
      trapTab($("agentsModal"));
    }
    document.addEventListener("keydown", function (ev) {
      if (ev.key === "Escape" && agentsModalOpen()) { ev.preventDefault(); closeAgentsModal(); }
    });
    // IDE_VIEWS_V1: Files/Changes panel + diff modal
    if ($("devFilesBtn")) $("devFilesBtn").addEventListener("click", function () { toggleDevPanel("files"); });
    if ($("devPanelClose")) $("devPanelClose").addEventListener("click", closeDevPanel);
    if ($("devTabFiles")) $("devTabFiles").addEventListener("click", function () { setDevTab("files"); });
    if ($("devTabChanges")) $("devTabChanges").addEventListener("click", function () { setDevTab("changes"); });
    if ($("devTabWorktree")) $("devTabWorktree").addEventListener("click", function () { setDevTab("worktree"); });
    if ($("wtRefresh")) $("wtRefresh").addEventListener("click", loadWorktreePanel);
    if ($("fileTreeReload")) $("fileTreeReload").addEventListener("click", function () { loadFileTree(); });
    if ($("fileTreeUp")) $("fileTreeUp").addEventListener("click", function () { if (_fileTreeCache.parent) loadFileTree(_fileTreeCache.parent); });
    if ($("changesReload")) $("changesReload").addEventListener("click", loadChanges);
    var ftsEl = $("fileTreeSearch");
    if (ftsEl) ftsEl.addEventListener("input", function () {
      if (_treeTimer) clearTimeout(_treeTimer);
      _treeTimer = setTimeout(renderFileTreeList, 120);
    });
    var dmEl2 = $("diffModal");
    if (dmEl2) {
      dmEl2.addEventListener("click", function (ev) { if (ev.target === dmEl2) closeDiffModal(); });
      trapTab(dmEl2);
    }
    if ($("diffModalClose")) $("diffModalClose").addEventListener("click", closeDiffModal);
    if ($("usageMoreBtn")) $("usageMoreBtn").addEventListener("click", openUsageModal);
    if ($("modePill")) $("modePill").addEventListener("click", toggleMode);
    setMode(loadMode());
    if ($("fileViewerClose")) $("fileViewerClose").addEventListener("click", closeFileViewer);
    if ($("themeBtn")) $("themeBtn").addEventListener("dblclick", openThemeGrid);
    if ($("themeModalClose")) $("themeModalClose").addEventListener("click", closeThemeGrid);
    if ($("findInput")) {
      $("findInput").addEventListener("input", findInChat);
      $("findInput").addEventListener("keydown", function (ev) {
        if (ev.key === "Enter") { ev.preventDefault(); _findJump(ev.shiftKey ? -1 : 1); }
        else if (ev.key === "Escape") { ev.preventDefault(); ev.stopPropagation(); closeFind(); }
      });
    }
    if ($("findPrev")) $("findPrev").addEventListener("click", function () { _findJump(-1); });
    if ($("findNext")) $("findNext").addEventListener("click", function () { _findJump(1); });
    if ($("findClose")) $("findClose").addEventListener("click", closeFind);
    /* FIND_CAPTURE_V1: Ctrl+F works even when focus is in the palette/input (capture phase) */
    document.addEventListener("keydown", function (ev) {
      if ((ev.ctrlKey || ev.metaKey) && !ev.altKey && (ev.key === "f" || ev.key === "F")) {
        var pal = $("paletteModal");
        if (pal && !pal.hidden) return;
        ev.preventDefault();
        openFind();
      }
    }, true);
    try { window.__gamaUI = { openDiffModal: openDiffModal, openUsageModal: openUsageModal, closeDiffModal: closeDiffModal, openFileViewer: openFileViewer, closeFileViewer: closeFileViewer }; } catch (e) {}  /* UI_TEST_HOOK_V1 */
    try { window.__openFileViewer = openFileViewer; } catch (e) {}
    if ($("usageModalClose")) $("usageModalClose").addEventListener("click", closeUsageModal);
    /* MCP_SETTINGS_PANEL_V1 */
    if ($("mcpSettingsBtn")) $("mcpSettingsBtn").addEventListener("click", function () { openMcpSettings(); });
    if ($("mcpSettingsClose")) $("mcpSettingsClose").addEventListener("click", closeMcpSettings);
    if ($("mcpTabProviders")) $("mcpTabProviders").addEventListener("click", function () { setMcpTab("providers"); });
    if ($("mcpTabServers")) $("mcpTabServers").addEventListener("click", function () { setMcpTab("servers"); });
    if ($("mcpTabStatus")) $("mcpTabStatus").addEventListener("click", function () { setMcpTab("status"); });
    if ($("mcpTabPermissions")) $("mcpTabPermissions").addEventListener("click", function () { setMcpTab("permissions"); });
    if ($("mcpTabSkills")) $("mcpTabSkills").addEventListener("click", function () { setMcpTab("skills"); });
    if ($("mcpTabMemory")) $("mcpTabMemory").addEventListener("click", function () { setMcpTab("memory"); });
    if ($("mcpTabSchedules")) $("mcpTabSchedules").addEventListener("click", function () { setMcpTab("schedules"); });
    if ($("schedRefresh")) $("schedRefresh").addEventListener("click", function () { loadSchedulesPanel(); });
    if ($("mcpTabPlugins")) $("mcpTabPlugins").addEventListener("click", function () { setMcpTab("plugins"); });
    if ($("pluginsRefresh")) $("pluginsRefresh").addEventListener("click", function () { loadPluginsPanel(); });
    if ($("pluginsReload")) $("pluginsReload").addEventListener("click", function () { _pluginsReload(); });
    if ($("permRefresh")) $("permRefresh").addEventListener("click", function () { loadPermissionsPanel(); });
    if ($("skillsRefresh")) $("skillsRefresh").addEventListener("click", function () { loadSkillsPanel(); });
    if ($("memRefresh")) $("memRefresh").addEventListener("click", function () { loadMemoryPanel(); });
    if ($("memSearchInput")) {
      $("memSearchInput").addEventListener("input", function () {
        if (_memSearchTimer) clearTimeout(_memSearchTimer);
        _memSearchTimer = setTimeout(function () { loadMemoryPanel(); }, 280);
      });
      $("memSearchInput").addEventListener("keydown", function (ev) {
        if (ev.key === "Enter") {
          ev.preventDefault();
          if (_memSearchTimer) { clearTimeout(_memSearchTimer); _memSearchTimer = null; }
          loadMemoryPanel();
        }
      });
    }
    if ($("mcpServersReload")) $("mcpServersReload").addEventListener("click", loadMcpServersPanel);
    if ($("mcpStatusReload")) $("mcpStatusReload").addEventListener("click", loadMcpStatusPanel);
    if ($("provReload")) $("provReload").addEventListener("click", loadProvidersPanel);
    if ($("provPreset")) $("provPreset").addEventListener("change", _provOnPreset);
    ["permModeSelect", "permModeMenu"].forEach(function (id) {
      var _ps = $(id);
      if (_ps) _ps.addEventListener("change", function () { setPermissionMode(_ps.value); });
    });
    if ($("updateBtn")) $("updateBtn").addEventListener("click", function () { openUpdateModal(); });
    if ($("updateClose")) $("updateClose").addEventListener("click", closeUpdateModal);
    if ($("updateCheckBtn")) $("updateCheckBtn").addEventListener("click", function () { checkForUpdates(true, false); });
    if ($("updateModal")) $("updateModal").addEventListener("click", function (ev) { if (ev.target === $("updateModal")) closeUpdateModal(); });
    if ($("updateRelease")) $("updateRelease").addEventListener("click", function (ev) { ev.stopPropagation(); });
    if ($("provSave")) $("provSave").addEventListener("click", function () {
      var p = _provFormPayload("save");
      if (!p.base) { _provSetStatus("Base URL is required.", true); return; }
      if (!p.model) { _provSetStatus("Model is required.", true); return; }
      _provAction(p);
    });
    if ($("provTest")) $("provTest").addEventListener("click", function () {
      var p = _provFormPayload("test");
      if (!p.base) { _provSetStatus("Base URL is required.", true); return; }
      _provAction(p);
    });
    if ($("provDetect")) $("provDetect").addEventListener("click", function () {
      var p = _provFormPayload("detect_local");
      _provAction(p);
    });
    if ($("updateInstall")) $("updateInstall").addEventListener("click", function () { startUpdateInstall(); });
    if ($("providerBannerBtn")) $("providerBannerBtn").addEventListener("click", function () { openMcpSettings("providers"); });
    if ($("mcpSettingsModal")) $("mcpSettingsModal").addEventListener("click", function (ev) {
      if (ev.target === $("mcpSettingsModal")) closeMcpSettings();  /* klik na pozadinu zatvara */
    });
    try { if (window.__gamaUI) window.__gamaUI.openMcpSettings = openMcpSettings; } catch (eMcp) {}
    if ($("diffCopyPath")) $("diffCopyPath").addEventListener("click", function () {
      var p = currentDiffPath(), st = $("diffModalStatus");
      if (!p) return;
      var okc = copyText(p);
      if (st) st.textContent = okc ? "path copied" : "copy failed";
    });
    if ($("diffCopyText")) $("diffCopyText").addEventListener("click", function () {
      var t = currentDiffText(), st = $("diffModalStatus");
      if (!t) return;
      var okc = copyText(t);
      if (st) st.textContent = okc ? "diff copied" : "copy failed";
    });
    if ($("diffDownload")) $("diffDownload").addEventListener("click", function () {
      downloadPath(currentDiffPath(), $("diffModalStatus"));
    });
    try {
      window.__openDiffModal = openDiffModal; window.__openDevPanel = openDevPanel;
      window.__loadFileTree = loadFileTree; window.__loadChanges = loadChanges;
      window.__renderToolCard = renderToolCard; window.__renderDiffCard = renderDiffCard;
      window.__devState = function () { return { open: devPanelOpen(), tab: _devTab, changes: _changesCache.length }; };
    } catch (eHook) {}

    ping();
    setInterval(ping, 10000);
    try { syncPermissionMode(); } catch (ePM0) {}
    try { maybeAutoUpdateCheck(); } catch (eUA0) {}
    refreshAgentStatus();
    setInterval(refreshAgentStatus, 5000);
    // GRANT_PILL_ONLOAD_V1: without this, the pill/menu text stays "Superadmin: on" until the menu is opened
    try { refreshGrant(); } catch (e) {}
  }
  /* UI_AUTO_RELOAD_V1: when server build changes (new fix deployed), open tabs reload once automatically. */
  var _uiBootBuild = null;
  function _uiVersionWatch() {
    try {
      fetch("/health?ts=" + Date.now(), { cache: "no-store" }).then(function (r) { return r.json(); }).then(function (h) {
        if (!h || !h.build) return;
        if (!_uiBootBuild) { _uiBootBuild = String(h.build); return; }
        if (String(h.build) !== _uiBootBuild) {
          try { if (typeof showToast === "function") showToast("Nova verzija GAMACODE — osvježavam stranicu…"); } catch (e0) {}
          setTimeout(function () { try { window.location.reload(); } catch (e1) { location.href = location.href; } }, 700);
        }
      }).catch(function () {});
    } catch (e2) {}
  }
  try { setTimeout(_uiVersionWatch, 2500); setInterval(_uiVersionWatch, 30000); } catch (eVW) {}
  /* UI_REV_AUTORELOAD_V1: after model/code edits to ui/* (yellow theme, CSS, JS) reload automatically when idle */
  var _uiAssetRev = null, _uiAssetTold = null, _uiAssetReloading = false;
  function _uiBusyNow() {
    try {
      if (document.querySelector("#stop") && !document.querySelector("#stop").hidden) return true;
      if (document.querySelector("#sendForm") && document.querySelector("#sendForm").classList.contains("busy")) return true;
      if (document.querySelector("#log .bubble.streaming")) return true;
    } catch (e0) {}
    return false;
  }
  function _uiCanReloadNow() {
    if (_uiBusyNow()) return false;
    try {
      var inp = $("input");
      if (inp && String(inp.value || "").trim()) return false;
      if (document.querySelector(".modal:not([hidden])")) return false;
    } catch (e1) {}
    return true;
  }
  function _uiRevApply() {
    if (!_uiAssetRev || _uiAssetRev === _uiAssetTold || _uiAssetReloading) return;
    if (!_uiCanReloadNow()) {
      if (_uiAssetTold !== _uiAssetRev && typeof showToast === "function") {
        _uiAssetTold = _uiAssetRev;
        try { showToast("UI updated — reload when ready", { action: "Reload", ms: 6000, onAction: function () { location.reload(); } }); } catch (e2) {}
      }
      return;
    }
    _uiAssetTold = _uiAssetRev;
    _uiAssetReloading = true;
    try { if (typeof showToast === "function") showToast("UI updated — reloading…"); } catch (e3) {}
    setTimeout(function () { try { location.reload(); } catch (e4) { location.href = location.href; } }, 250);
  }
  function _uiRevWatch() {
    try {
      if (_uiAssetReloading) return;
      fetch("/ui/rev?ts=" + Date.now(), { cache: "no-store" }).then(function (r) { return r.json(); }).then(function (j) {
        if (!j || !j.ok || !j.rev) return;
        if (!_uiAssetRev) { _uiAssetRev = String(j.rev); _uiAssetTold = String(j.rev); return; }  /* UI_REV_BASELINE_FIX_V1 */
        if (String(j.rev) !== _uiAssetRev) {
          _uiAssetRev = String(j.rev);
          _uiRevApply();
        }
      }).catch(function () {});
    } catch (e5) {}
  }
  try { setTimeout(_uiRevWatch, 1200); setInterval(_uiRevWatch, 3000); } catch (eRVW) {}
  try { window.GamaUI = { toast: showToast, switchTab: switchRelativeTab, openSession: openSession, newSession: newSessionTab }; } catch (eGUI) {}
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
