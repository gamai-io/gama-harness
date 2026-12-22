/* GAMA minimalni chat — localStorage token (nikad u URL-u), perzistentan sid, timeout. */
(function () {
  "use strict";
  var TOKEN_KEY = "gama_token", SID_KEY = "gama_min_sid";
  var log = document.getElementById("log"), q = document.getElementById("q"),
      b = document.getElementById("b"), st = document.getElementById("st"), tok = document.getElementById("tok");
  function token() {
    try { return ((tok && tok.value) || localStorage.getItem(TOKEN_KEY) || "").trim(); } catch (e) { return (tok && tok.value || "").trim(); }
  }
  function saveToken() {
    try { if (tok) localStorage.setItem(TOKEN_KEY, (tok.value || "").trim()); } catch (e) {}
  }
  function sid() {
    var s = "";
    try { s = localStorage.getItem(SID_KEY) || ""; } catch (e) {}
    if (!s) {
      s = "min-" + Math.random().toString(36).slice(2, 8);
      try { localStorage.setItem(SID_KEY, s); } catch (e) {}
    }
    return s;
  }
  try {
    var saved = localStorage.getItem(TOKEN_KEY) || "";
    if (tok) tok.value = saved;
  } catch (e) {}
  if (tok) tok.addEventListener("change", saveToken);
  function add(cls, text, meta) {
    var d = document.createElement("div");
    d.className = "m " + cls;
    d.textContent = text;
    if (meta) { var m = document.createElement("div"); m.className = "meta"; m.textContent = meta; d.appendChild(m); }
    log.appendChild(d);
    if (d.scrollIntoView) d.scrollIntoView({block: "end"});
    return d;
  }
  document.getElementById("f").addEventListener("submit", function (e) {
    e.preventDefault();
    var text = q.value.trim();
    if (!text || b.disabled) return;
    q.value = "";
    add("me", text);
    var out = add("ai", "…");
    b.disabled = true;
    st.textContent = "radim…";
    var t0 = Date.now();
    var ac = (typeof AbortController !== "undefined") ? new AbortController() : null;
    var tm = ac ? setTimeout(function () { try { ac.abort(); } catch (e) {} }, 130000) : null;
    var headers = { "Content-Type": "application/json" };
    var tk = token();
    if (tk) headers["X-Token"] = tk;
    var opts = { method: "POST", headers: headers,
                 body: JSON.stringify({ text: text, sid: sid(), max_steps: 12, profile: "full" }) };
    if (ac) opts.signal = ac.signal;
    fetch("/chat", opts).then(function (r) {
      return r.text().then(function (t) {
        var d = null;
        try { d = t ? JSON.parse(t) : null; } catch (e) {}
        if (!r.ok) {
          var msg = (d && d.err) ? d.err : ("HTTP " + r.status);
          throw new Error((r.status === 401 || r.status === 403) ? "token odbijen (" + r.status + "): upiši token gore" : msg);
        }
        return d || {};
      });
    }).then(function (d) {
      var sec = ((Date.now() - t0) / 1000).toFixed(1);
      out.textContent = d.say || d.err || "(bez odgovora)";
      var m = document.createElement("div"); m.className = "meta";
      m.textContent = (d.ok ? "ok" : "nije potvrđeno") + " · " + sec + " s · koraka " + (d.steps || 0);
      out.appendChild(m);
      st.textContent = "spremno";
    }).catch(function (err) {
      out.textContent = "Greška: " + (err && err.message ? err.message : String(err));
      st.textContent = "greška";
    }).then(function () {
      if (tm) clearTimeout(tm);
      b.disabled = false;
      q.focus();
    });
  });
})();
