/* GAMA mobilni dashboard — vanilla, bez CDN. Sav sadrzaj ide kroz textContent. */
(function () {
  "use strict";
  var TOKEN_KEY = "gama_token", REFRESH_MS = 15000, FLEET_CACHE_KEY = "gama_fleet_cache";
  var thumbUrls = [];
  var _hadTimeout = false;
  var _fleetCache = null;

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
    /* DASH_NO_TOKEN_URL_V1: token se nikad ne prima iz URL-a (history/log/proxy). */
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
  /* TOKEN_FROM_URL_V1: kad je token iz URL-a (ili localStorage), polje se skriva
     isto kao na /ui — /dash ne smije tražiti ponovan unos. */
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
          if (res.status === 401) showBanner("Token nije valjan ili je istekao (401). Upiši novi token ispod.");
          else if (res.status === 403) showBanner("Token je valjan ali nema admin scope (403). Potreban je admin token.");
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
  function clearThumbs() {
    thumbUrls.forEach(function (u) { try { URL.revokeObjectURL(u); } catch (e) {} });
    thumbUrls = [];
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
        " · mrtvi provideri " + String(j.providers_dead || 0) + " · " + new Date().toLocaleTimeString());
      setDot(true);
      hideBanner();
      return true;
    }).catch(function (e) {
      if (e && (e.status === 401 || e.status === 403)) return false;
      if (e && e.timeout) {
        _hadTimeout = true;
        setDot(false);
        setText("statusText", "nedostupno (timeout)");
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
        setText("metaLine", "nedostupno (timeout)");
        return;
      }
      setDot(false);
    });
  }

  function buildCard(node, bytes) {
    var card = el("div", "card");
    var ph = el("div", "ph", "bez slike");
    card.appendChild(ph);
    var cap = el("div", "cap");
    cap.appendChild(el("span", "node", node || "?"));
    cap.appendChild(el("span", "bytes", String(bytes || 0) + " B"));
    card.appendChild(cap);
    return { card: card, ph: ph };
  }

  function loadThumb(node, ph) {
    return fetch("/fleet/thumb/" + encodeURIComponent(String(node || "")) + "?t=" + Date.now(),
      { headers: headers(), cache: "no-store" }).then(function (res) {
      if (!res.ok) throw new Error("HTTP " + res.status);
      return res.blob();
    }).then(function (blob) {
      var u = URL.createObjectURL(blob);
      thumbUrls.push(u);
      var img = el("img");
      img.alt = String(node || "");
      img.loading = "lazy";
      img.src = u;
      if (ph && ph.parentNode) ph.parentNode.replaceChild(img, ph);
    }).catch(function (e) {
      if (ph) ph.textContent = "nema (" + String(e.message || "greška") + ")";
    });
  }

  function readFleetCache() {
    try {
      var raw = localStorage.getItem(FLEET_CACHE_KEY);
      if (raw) return JSON.parse(raw);
    } catch (e) {}
    return null;
  }
  function writeFleetCache(j) {
    try { localStorage.setItem(FLEET_CACHE_KEY, JSON.stringify(j)); } catch (e) {}
  }
  /* FLEET_CACHE_V1: kad /fleet/grid ne odgovori, prikaži zadnje poznato stanje
     (nikad „—“), i ne blokiraj ostatak dashboarda. */
  function renderFleetCached(why) {
    var box = $("fleetGrid");
    var c = _fleetCache || readFleetCache();
    if (!c) {
      setText("fleetCount", "?");
      setText("fleetMeta", "nedostupno (" + why + ")");
      var msg = (why === "timeout") ? "Flota nedostupna (timeout)."
                                    : "Flota nedostupna (" + why + ").";
      if (box && !box.children.length) box.appendChild(el("div", "meta", msg));
      return false;
    }
    _fleetCache = c;
    var online = Number(c.online || 0), total = Number(c.total || 0);
    var when = c.ts ? new Date(c.ts).toLocaleTimeString() : "?";
    setText("fleetCount", online + "/" + total);
    setText("fleetMeta", "nedostupno (" + why + ") · keš " + when);
    if (box) {
      box.textContent = "";
      clearThumbs();
      var nodes = Array.isArray(c.nodes) ? c.nodes : [];
      var thumbs = Array.isArray(c.thumbs) ? c.thumbs : [];
      var shown = {};
      nodes.forEach(function (n) {
        if (!n || !n.node) return;
        shown[String(n.node)] = true;
        box.appendChild(buildCard(String(n.node), n.bytes).card);
      });
      thumbs.forEach(function (t) {
        if (!t || !t.node || shown[String(t.node)]) return;
        shown[String(t.node)] = true;
        box.appendChild(buildCard(String(t.node), t.bytes).card);
      });
      if (!nodes.length && !thumbs.length) box.appendChild(el("div", "meta", "Nema čvorova u kešu."));
    }
    return true;
  }

  function loadFleet() {
    var box = $("fleetGrid");
    if (!box) return Promise.resolve();
    return fetchJSON("/fleet/grid", { timeout: 5000 }).then(function (j) {
      j = j || {};
      if (j.ok === false || j.timeout || j.stale) {
        if (j.timeout) { _hadTimeout = true; setDot(false); }
        renderFleetCached(j.stale ? "stale" : (j.timeout ? "timeout" : "greška"));
        return;
      }
      var online = Number(j.online || 0), total = Number(j.total || 0);
      j.ts = Date.now();
      _fleetCache = j;
      writeFleetCache(j);
      setText("fleetCount", online + "/" + total);
      setText("fleetMeta", "online " + online + "/" + total);
      box.textContent = "";
      clearThumbs();
      var nodes = Array.isArray(j.nodes) ? j.nodes : [];
      var thumbs = Array.isArray(j.thumbs) ? j.thumbs : [];
      var shown = {};
      nodes.forEach(function (n) {
        if (!n || !n.node) return;
        var node = String(n.node);
        shown[node] = true;
        var made = buildCard(node, n.bytes);
        box.appendChild(made.card);
        if (n.ok) loadThumb(node, made.ph);
      });
      thumbs.forEach(function (t) {
        if (!t || !t.node || shown[String(t.node)]) return;
        var node = String(t.node);
        shown[node] = true;
        var made = buildCard(node, t.bytes);
        box.appendChild(made.card);
        loadThumb(node, made.ph);
      });
      if (!nodes.length && !thumbs.length) {
        box.appendChild(el("div", "meta", "Nema čvorova u gridu."));
      }
    }).catch(function (e) {
      if (e && (e.status === 401 || e.status === 403)) {
        setText("fleetMeta", "token potreban");
        return;
      }
      if (e && e.timeout) {
        _hadTimeout = true;
        setDot(false);
        renderFleetCached("timeout");
        return;
      }
      renderFleetCached("greška");
    });
  }

  var busy = false, _authErr = 0;
  function refresh() {
    if (busy) return;
    busy = true;
    _authErr = 0;
    var btn = $("reload");
    if (btn) btn.disabled = true;
    setText("statusText", "osvježavam…");
    loadAdmin().then(function (ok) {
      if (ok) return null;
      return loadStatsFallback();
    }).catch(function (e) {
      if (e && (e.status === 401 || e.status === 403)) _authErr = e.status;
      setDot(false);
      setText("statusText", "offline: " + String(e.message || e));
    }).then(function () {
      try { loadFleet(); } catch (e) {}  /* DASH_FLEET_NONBLOCK_V1: flota ne blokira refresh */
      return null;
    }).then(function () {
      if (_authErr === 401) setText("statusText", "token odbijen (401)");
      else if (_authErr === 403) setText("statusText", "token bez admin scope (403)");
      else {
        if (token()) hideBanner();
        setText("statusText", token() ? "token postavljen" : "bez tokena (javni dio)");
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
      /* DASH_TOKEN_TYPING_FIX: ne skrivaj polje na svaki input; sacuvaj na change/submit. */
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
          }).catch(function (e) { view.hidden = false; view.textContent = "Greška: " + String(e.message || e); });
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
