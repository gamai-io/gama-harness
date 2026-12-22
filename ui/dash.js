/* GAMACODE dashboard — vanilla JS, no external dependencies. All content uses textContent. */
(function () {
  "use strict";
  var TOKEN_KEY = "gama_token", REFRESH_MS = 15000;
  var _hadTimeout = false;

  function $(id) { return document.getElementById(id); }
  function el(tag, cls, text) {
    var n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined && text !== null) n.textContent = String(text);
    return n;
  }
  function setText(id, v) {
    var n = $(id);
    if (n) n.textContent = String(v);
  }
  function token() {
    try { return ($("token").value || "").trim(); } catch (e) { return ""; }
  }
  function loadToken() {
    var t = "";
    try { t = (localStorage.getItem(TOKEN_KEY) || "").trim(); } catch (e) {}
    try { if ($("token")) $("token").value = t; } catch (e) {}
    applyTokenVisibility();
    return t;
  }
  function saveToken() {
    try { localStorage.setItem(TOKEN_KEY, token()); } catch (e) {}
    applyTokenVisibility();
  }
  function storedToken() {
    try { return (localStorage.getItem(TOKEN_KEY) || "").trim(); } catch (e) { return ""; }
  }
  function hasToken() { return !!(token() || storedToken()); }
  function applyTokenVisibility() {
    try {
      var body = document.body;
      if (!body) return;
      var has = hasToken();
      body.classList.toggle("has-token", has);
      var inp = $("token");
      if (inp) inp.hidden = has;
      if (has) hideBanner();
    } catch (e) {}
  }
  function headers(extra) {
    var h = extra || {}, t = token();
    if (t) h["X-Token"] = t;
    return h;
  }
  function showBanner(msg) {
    var b = $("authBanner");
    if (b) { if (msg) b.textContent = msg; b.hidden = false; }
    try {
      document.body.classList.remove("has-token");
      var inp = $("token");
      if (inp) { inp.hidden = false; inp.focus(); }
    } catch (e) {}
  }
  function hideBanner() {
    var b = $("authBanner");
    if (b) b.hidden = true;
  }
  function setDot(ok) {
    var d = $("dot");
    if (!d) return;
    d.classList.remove("on", "off");
    d.classList.add(ok ? "on" : "off");
  }
  function fetchJSON(url, opts) {
    opts = opts || {};
    opts.headers = headers(opts.headers);
    opts.cache = "no-store";
    var _timeout = 0;
    try { _timeout = Number(opts.timeout || 0); } catch (e) {}
    try { delete opts.timeout; } catch (e) {}
    var _ac = null, _tm = null;
    if (_timeout > 0 && typeof AbortController !== "undefined") {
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
    return fetch(url, opts).then(function (res) {
      return res.text().then(function (txt) {
        var j = null;
        try { j = txt ? JSON.parse(txt) : null; } catch (e) {}
        if (!res.ok) {
          if (res.status === 401) showBanner("Token is invalid or expired (401). Enter a new token below.");
          else if (res.status === 403) showBanner("Token is valid but lacks admin scope (403). An admin token is required.");
          var err = new Error("HTTP " + res.status + (j && j.err ? ": " + j.err : ""));
          err.status = res.status;
          throw err;
        }
        return j;
      });
    }).then(function (v) { _clear(); return v; }, function (e) { _clear(); throw _norm(e); });
  }
  function fmtUptime(sec) {
    var s = Number(sec);
    if (!isFinite(s) || s < 0) return "—";
    s = Math.floor(s);
    var d = Math.floor(s / 86400), h = Math.floor((s % 86400) / 3600),
        m = Math.floor((s % 3600) / 60);
    if (d > 0) return d + "d " + h + "h";
    if (h > 0) return h + "h " + m + "m";
    if (m > 0) return m + "m " + (s % 60) + "s";
    return s + "s";
  }

  function loadAdmin() {
    return fetchJSON("/admin/panel", { timeout: 5000 }).then(function (j) {
      j = j || {};
      var st = (j.stats && typeof j.stats === "object") ? j.stats : {};
      setText("uptime", fmtUptime(j.uptime_s));
      setText("sessions", (j.sessions !== undefined ? j.sessions : st.sessions) || 0);
      setText("threads", (j.threads !== undefined ? j.threads : st.threads) || 0);
      setText("tools", (st.tools !== undefined ? st.tools : j.tools) || 0);
      setText("metaLine", "ver " + String(j.ver || "?") + " · model " + String(st.model || "?") +
        " · dead providers " + String(j.providers_dead || 0) + " · " + new Date().toLocaleTimeString());
      setDot(true);
      hideBanner();
      return true;
    }).catch(function (e) {
      if (e && (e.status === 401 || e.status === 403)) return false;
      if (e && e.timeout) {
        _hadTimeout = true;
        setDot(false);
        setText("statusText", "unavailable (timeout)");
        return true;
      }
      throw e;
    });
  }

  function loadStatsFallback() {
    return fetchJSON("/stats", { timeout: 5000 }).then(function (j) {
      j = j || {};
      setText("uptime", fmtUptime(j.uptime_s));
      setText("tools", j.tools || 0);
      setText("metaLine", "ver " + String(j.ver || "?") + " · model " + String(j.model || "?") +
        " · " + new Date().toLocaleTimeString());
      setDot(true);
      hideBanner();
    }).catch(function (e) {
      if (e && e.timeout) {
        _hadTimeout = true;
        setDot(false);
        setText("metaLine", "unavailable (timeout)");
        return;
      }
      setDot(false);
    });
  }

  var busy = false, _authErr = 0;
  function refresh() {
    if (busy) return;
    busy = true;
    _authErr = 0;
    var btn = $("reload");
    if (btn) btn.disabled = true;
    setText("statusText", "refreshing…");
    loadAdmin().then(function (ok) {
      if (ok) return null;
      return loadStatsFallback();
    }).catch(function (e) {
      if (e && (e.status === 401 || e.status === 403)) _authErr = e.status;
      setDot(false);
      setText("statusText", "offline: " + String(e.message || e));
    }).then(function () {
      if (_authErr === 401) setText("statusText", "token rejected (401)");
      else if (_authErr === 403) setText("statusText", "token lacks admin scope (403)");
      else {
        if (token()) hideBanner();
        setText("statusText", token() ? "token set" : "no token (public section)");
      }
    }).catch(function () {}).then(function () {
      busy = false;
      if (btn) btn.disabled = false;
    });
  }

  function init() {
    loadToken();
    var tok = $("token");
    if (tok) {
      tok.addEventListener("change", function () { saveToken(); refresh(); });
    }
    var showBtn = $("showToken");
    if (showBtn) showBtn.addEventListener("click", function () {
      try { document.body.classList.remove("has-token"); var inp = $("token"); if (inp) { inp.hidden = false; inp.focus(); } } catch (e) {}
    });
    var btn = $("reload");
    if (btn) btn.addEventListener("click", function (ev) { if (ev) ev.preventDefault(); saveToken(); refresh(); });
    var form = $("tokenForm");
    if (form) form.addEventListener("submit", function (ev) { ev.preventDefault(); saveToken(); refresh(); });
    try {
      document.querySelectorAll("[data-authlink]").forEach(function (a) {
        a.addEventListener("click", function (ev) {
          ev.preventDefault();
          var path = a.getAttribute("data-authlink");
          var view = $("linkView");
          if (!view) return;
          fetch(path, { headers: headers(), cache: "no-store" }).then(function (res) {
            if (res.status === 401 || res.status === 403) showBanner();
            return res.text().then(function (t) { return { status: res.status, text: t }; });
          }).then(function (o) {
            view.hidden = false;
            view.textContent = "GET " + path + " -> HTTP " + o.status + "\n\n" + String(o.text || "").slice(0, 20000);
          }).catch(function (e) { view.hidden = false; view.textContent = "Error: " + String(e.message || e); });
        });
      });
    } catch (e) {}
    refresh();
    setInterval(function () {
      if (document.hidden) return;
      refresh();
    }, REFRESH_MS);
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
