/* LivePanels — standalone LIVE panel for chat: status bar, phases, tool cards, reasoning.
   No innerHTML with user text: only createElement / textContent.
   API: window.LivePanels { mount, reset, setPhase, status, toolStart, toolEnd, reason, isMounted } */
(function () {
  "use strict";
  function _t(k) {
    try { if (window.GamaI18n && typeof window.GamaI18n.t === "function") return window.GamaI18n.t(k); } catch (e) {}
    var m = { thinking: "Thinking", tools: "Tools", answering: "Answering", done: "Done", error: "Error", reasoning: "Reasoning" };
    return m[k] || k;
  }

  var root = null, statusBar = null, phaseEl = null, textEl = null, statusDots = null, metaEl = null, timeline = null;
  var mounted = false;
  var timerId = null, elapsedStart = null, elapsedFixedMs = null;
  var phase = "idle";
  var lastStep = null, lastMaxSteps = null;
  var toolSeq = 0, tools = {};
  var reasonBox = null, reasonDetails = null, reasonBody = null, reasonSummary = null;
  var reasonBuffer = "", reasonScheduled = false, reasonUserToggled = false, reasonSeen = false;

  var PHASE_LABELS = { thinking: "Thinking", tools: "Tools", answering: "Answering", done: "Done", error: "Error" };

  function now() {
    try { if (window.performance && window.performance.now) return window.performance.now(); } catch (e) {}
    return Date.now();
  }
  function raf(cb) {
    try {
      if (window.requestAnimationFrame) return window.requestAnimationFrame(cb);
    } catch (e) {}
    return setTimeout(function () { cb(now()); }, 16);
  }
  function el(tag, cls, text) {
    var n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined && text !== null) n.textContent = String(text);
    return n;
  }
  function fmtDur(ms) {
    if (typeof ms !== "number" || !isFinite(ms) || ms < 0) ms = 0;
    if (ms < 1000) return Math.round(ms) + " ms";
    return (ms / 1000).toFixed(1) + " s";
  }
  function toText(v, pretty) {
    if (v === null || v === undefined) return "";
    if (typeof v === "string") return v;
    try { return pretty ? JSON.stringify(v, null, 2) : JSON.stringify(v); } catch (e) { return String(v); }
  }
  function nearBottom(box) {
    if (!box) return false;
    return (box.scrollHeight - box.scrollTop - box.clientHeight) < 48;
  }
  function scrollBox() {
    var n = timeline;
    while (n && (typeof document === "undefined" || n !== document.body)) {
      if (n.scrollHeight > n.clientHeight + 1) return n;
      n = n.parentNode;
    }
    try { return document.scrollingElement || document.documentElement || null; } catch (e) { return null; }
  }
  function withScroll(fn) {
    var box = scrollBox();
    var stick = box ? nearBottom(box) : true;
    fn();
    if (stick && box) { try { box.scrollTop = box.scrollHeight; } catch (e) {} }
  }

  function currentElapsedMs() {
    if (elapsedFixedMs !== null) return elapsedFixedMs;
    if (elapsedStart !== null) return now() - elapsedStart;
    return null;
  }
  function renderMeta() {
    if (!metaEl) return;
    var parts = [];
    var ms = currentElapsedMs();
    if (ms !== null) parts.push(fmtDur(ms));
    if (lastStep !== null) {
      var s = (String(document.documentElement.lang || "bs").indexOf("en") === 0 ? "step " : "step ") + lastStep;
      if (lastMaxSteps !== null) s += "/" + lastMaxSteps;
      parts.push(s);
    }
    metaEl.textContent = parts.join(" · ");
    if (reasonDetails && reasonSummary) {
      var live = (phase === "thinking" || phase === "tools");
      var head;
      if (live) {
        head = (phase === "tools" ? _t("tools") : _t("thinking") + "…") + (ms !== null ? " · " + fmtDur(ms) : "");
      } else {
        head = (ms !== null ? ((String(document.documentElement.lang || "bs").indexOf("en") === 0 ? "Thought for " : "Thought for ") + fmtDur(ms)) : _t("reasoning"));
      }
      reasonSummary.textContent = "✦ " + head;
    }
  }
  function startTimer() {
    if (!mounted || timerId || elapsedFixedMs !== null) return;
    if (elapsedStart === null) elapsedStart = now();
    timerId = setInterval(renderMeta, 200);
    renderMeta();
  }
  function stopTimer() {
    if (elapsedStart !== null && elapsedFixedMs === null) elapsedFixedMs = now() - elapsedStart;
    elapsedStart = null;
    if (timerId) { try { clearInterval(timerId); } catch (e) {} timerId = null; }
    renderMeta();
  }

  function ensureReason() {
    if (!mounted || !timeline) return null;
    if (reasonBox) return reasonBox;
    withScroll(function () {
      reasonBox = el("div", "lp-reason");
      reasonDetails = el("details", "lp-reason-det");
      reasonDetails.open = false;  // OPENCODE_THINK_COLLAPSED_V1: stay collapsed until user clicks
      reasonSummary = el("summary", "lp-reason-sum", "✦ " + _t("thinking") + "…");
      reasonBody = el("pre", "lp-reason-text");
      reasonBody.setAttribute("aria-label", _t("reasoning"));
      reasonDetails.addEventListener("toggle", function () {
        try { reasonUserToggled = true; } catch (e0) {}
      });
      reasonDetails.appendChild(reasonSummary);
      reasonDetails.appendChild(reasonBody);
      reasonBox.appendChild(reasonDetails);
      timeline.appendChild(reasonBox);
    });
    return reasonBox;
  }
  function flushReason() {
    if (!reasonBody) return;
    if (reasonBody.textContent === reasonBuffer) return;
    var box = scrollBox();
    var stick = box ? nearBottom(box) : false;
    reasonBody.textContent = reasonBuffer;
    if (stick && box) { try { box.scrollTop = box.scrollHeight; } catch (e) {} }
  }

  function mount(rootEl) {
    if (!rootEl || typeof rootEl.appendChild !== "function") return false;
    if (mounted && root === rootEl && statusBar && timeline &&
        statusBar.parentNode === rootEl && timeline.parentNode === rootEl) return true;

    if (mounted && root !== rootEl) {
      reset();
      try { if (statusBar && statusBar.parentNode) statusBar.parentNode.removeChild(statusBar); } catch (e) {}
      try { if (timeline && timeline.parentNode) timeline.parentNode.removeChild(timeline); } catch (e) {}
      tools = {}; reasonBox = null; reasonDetails = null; reasonBody = null; reasonSummary = null; reasonBuffer = "";
    }

    root = rootEl;
    statusBar = el("div", "lp-status");
    phaseEl = el("span", "lp-phase", "");
    textEl = el("span", "lp-text", "");
    statusDots = el("span", "thinking-dots lp-thinking-dots");
    statusDots.setAttribute("aria-hidden", "true");
    statusDots.appendChild(el("i")); statusDots.appendChild(el("i")); statusDots.appendChild(el("i"));
    metaEl = el("span", "lp-meta", "");
    textEl.setAttribute("aria-live", "polite");
    statusBar.appendChild(phaseEl);
    statusBar.appendChild(textEl);
    statusBar.appendChild(statusDots);
    statusBar.appendChild(metaEl);
    timeline = el("div", "lp-timeline");
    timeline.setAttribute("role", "log");
    rootEl.appendChild(statusBar);
    rootEl.appendChild(timeline);
    mounted = true;
    if (reasonBuffer) { ensureReason(); flushReason(); }
    return true;
  }

  function syncDots() {
    try {
      if (!statusDots) return;
      var live = !!(mounted && phase !== "done" && phase !== "error" && phase !== "idle" &&
        (phase === "thinking" || phase === "tools" || (textEl && textEl.textContent) || (phase === "answering" && !elapsedFixedMs)));
      statusDots.hidden = !live;
    } catch (e0) {}
  }

  function reset() {
    stopTimer();
    elapsedStart = null;
    elapsedFixedMs = null;
    lastStep = null;
    lastMaxSteps = null;
    if (timerId) { try { clearInterval(timerId); } catch (e) {} timerId = null; }
    tools = {};
    reasonBox = null; reasonDetails = null; reasonBody = null; reasonSummary = null;
    reasonBuffer = ""; reasonScheduled = false; reasonUserToggled = false; reasonSeen = false;
    phase = "idle";
    if (timeline) {
      while (timeline.firstChild) {
        try { timeline.removeChild(timeline.firstChild); } catch (e) { break; }
      }
    }
    if (phaseEl) phaseEl.textContent = "";
    if (textEl) textEl.textContent = "";
    if (metaEl) metaEl.textContent = "";
    if (statusBar) statusBar.setAttribute("data-phase", "idle");
    syncDots();
    return true;
  }

  function setPhase(p, label) {
    phase = p || "thinking";
    if (phase === "done" || phase === "error") elapsedFixedMs = elapsedFixedMs === null ? (elapsedStart !== null ? now() - elapsedStart : 0) : elapsedFixedMs;
    if (phaseEl) phaseEl.textContent = (label !== undefined && label !== null) ? String(label) : (PHASE_LABELS[phase] || phase);
    if (statusBar) statusBar.setAttribute("data-phase", phase);
    syncDots();
    if (reasonDetails) {
      if ((phase === "done" || phase === "error" || phase === "answering") && !reasonUserToggled) reasonDetails.open = false;
    }
    if (phase === "done" || phase === "error") stopTimer();
    renderMeta();
    return true;
  }

  function status(text, meta) {
    meta = meta || {};
    if (textEl) textEl.textContent = (text !== undefined && text !== null) ? String(text) : "";
    /* LIVE_STEP_KEEP_V1: tool progress calls pass {} — keep the last known step instead of
       clearing it; explicit 0/absent from a new turn only clears when sent as step:null. */
    if (Object.prototype.hasOwnProperty.call(meta, "step")) {
      lastStep = (typeof meta.step === "number" && meta.step > 0) ? meta.step : null;
    }
    if (Object.prototype.hasOwnProperty.call(meta, "max_steps")) {
      lastMaxSteps = (typeof meta.max_steps === "number" && meta.max_steps > 0) ? meta.max_steps : null;
    }

    if (typeof meta.elapsed_s === "number" && isFinite(meta.elapsed_s)) {
      elapsedStart = null;
      elapsedFixedMs = meta.elapsed_s * 1000;
      stopTimer();
    } else if (elapsedFixedMs === null && phase !== "done" && phase !== "error") {
      startTimer();
    }
    renderMeta();
    syncDots();
    return true;
  }

  /* HUMAN_OUT_V1: result of type {"ok":true,"path":"..."} must not be shown to the user as raw JSON. */
  function humanOut(txt) {
    var raw = (txt === null || txt === undefined) ? "" : String(txt);
    var t = raw.trim();
    if (t.charAt(0) === "{" && t.charAt(t.length - 1) === "}") {
      try {
        var o = JSON.parse(t);
        if (o && typeof o === "object" && !Array.isArray(o)) {
          if (o.ok === false) return "ERROR: " + String(o.err || o.error || o.note || o.details || "unknown").slice(0, 300);
          var keys = ["text", "out", "output", "stdout", "content", "say", "message", "result", "path", "file", "rows", "matches", "count", "found"];
          for (var i = 0; i < keys.length; i++) {
            var v = o[keys[i]];
            if (typeof v === "string" && v.trim()) return (o.rc && o.rc !== 0 ? ("rc=" + o.rc + "  ") : "") + v;
            if (v && typeof v === "object") { try { return JSON.stringify(v, null, 1); } catch (e) { return String(v); } }
            if (typeof v === "number" || typeof v === "boolean") return keys[i] + "=" + v;
          }
          var ks = Object.keys(o).filter(function (k) { return k !== "ok"; }).slice(0, 5);
          if (ks.length) return ks.map(function (k) { return k + "=" + String(o[k]).slice(0, 70); }).join("  ");
          return "ok";
        }
      } catch (e) { /* not JSON -> stays raw */ }
    }
    return raw;
  }

  /* CMD_PREVIEW_V1: single-line, shortened display of command/arguments in the tool
     card header (flex:1 + ellipsis) — "shell: npm test … 0.4s  ok" */
  function cmdPreview(args) {
    if (args === undefined || args === null) return "";
    var v = "";
    if (typeof args === "string") v = args;
    else if (typeof args === "object") {
      var keys = ["cmd", "command", "text", "path", "file", "filename", "pattern", "query", "url", "q", "action"];
      for (var i = 0; i < keys.length; i++) {
        if (typeof args[keys[i]] === "string" && args[keys[i]]) { v = args[keys[i]]; break; }
      }
      if (!v) { try { v = JSON.stringify(args); } catch (e) { v = String(args); } }
    } else v = String(args);
    v = String(v).replace(/\s+/g, " ").trim();
    return v.length > 90 ? v.slice(0, 90) + "…" : v;
  }


/* TOOL_INTENT_V1: human description ABOVE the tool card — what the agent is doing right now */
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

  function toolStart(name, args, ev) {
    /* APP_TOOLCARD_OWNER_V2: app.js renders .tool-card; never draw a second .lp-tool set. */
    if (window.__livePanelOwn === false) return null;
    var id = "t" + (++toolSeq);
    var card = el("div", "lp-tool run");
    var head = el("div", "lp-tool-h");
    var spin = el("span", "lp-spin", "◐");
    spin.setAttribute("aria-hidden", "true");
    var nameEl = el("span", "lp-tool-name", String(name || "tool"));
    var cmdEl = el("span", "lp-tool-cmd", (ev && typeof ev.preview === "string" && ev.preview) ? ev.preview : cmdPreview(args));
    var durEl = el("span", "lp-tool-dur", "");
    head.appendChild(spin);
    head.appendChild(nameEl);
    head.appendChild(cmdEl);
    head.appendChild(durEl);

    var details = el("details", "lp-tool-det");
    var sum = el("summary", null, "output");
    var pre = el("pre", "lp-tool-out", "");
    details.appendChild(sum);
    details.appendChild(pre);
    var _itxt2 = "";
    try { _itxt2 = toolIntentText(name, args, ev); } catch (e) { _itxt2 = ""; }
    if (_itxt2) card.appendChild(el("div", "lp-tool-intent", "\u2192 " + _itxt2));
    card.appendChild(head);
    var prev = el("pre", "lp-tool-prev", "");  /* OUT_PREVIEW_V1: output visible below the command */
    prev.hidden = true;
    card.appendChild(prev);
    card.appendChild(details);

    var rec = {
      id: id, el: card, spin: spin, pre: pre, details: details, durEl: durEl, cmdEl: cmdEl, prev: prev, headEl: head,
      t0: now(), done: false
    };
    tools[id] = rec;

    if (args !== undefined && args !== null) {
      try { pre.textContent = toText(args, true); } catch (e) {}
    }
    try {  /* TAP_TARGET_V1: the entire card header is the target (34px) and toggles the output */
      head.setAttribute("role", "button");
      head.setAttribute("tabindex", "0");
      head.onclick = function () {
        if (details.hidden) return;
        details.open = !details.open;
        head.setAttribute("aria-expanded", details.open ? "true" : "false");
      };
      head.onkeydown = function (ev) {
        if (ev && (ev.key === "Enter" || ev.key === " ")) { ev.preventDefault(); head.onclick(); }
      };
    } catch (e) {}
    if (mounted && timeline) withScroll(function () { timeline.appendChild(card); });
    return id;
  }

  function toolEnd(id, ok, text, ms) {
    var t = tools[id];
    if (!t) return false;
    var dur = (typeof ms === "number" && isFinite(ms)) ? ms : (now() - t.t0);
    t.el.className = "lp-tool " + (ok ? "ok" : "err");
    t.spin.textContent = ok ? "✓" : "✗";
    t.durEl.textContent = fmtDur(dur);
    var _full = humanOut(toText(text, true));
    t.pre.textContent = _full;
    try {  /* OUT_PREVIEW_V1: 3 linije / ~240 znakova vidljivo odmah, ostatak u details */
      var _ls = String(_full || "").split("\n").filter(function (l) { return l.trim() !== ""; });
      var _pv = _ls.slice(0, 3).join("\n");
      if (_pv.length > 240) _pv = _pv.slice(0, 240).replace(/\s+\S*$/, "") + " …";
      if (t.prev) { t.prev.textContent = _pv; t.prev.hidden = !_pv; }
      if (t.details) { t.details.hidden = _ls.length <= 3; if (t.headEl) t.headEl.setAttribute("aria-expanded", (!t.details.hidden && t.details.open) ? "true" : "false"); }
    } catch (e) {}
    if (t.cmdEl && !t.cmdEl.textContent) {
      var out1 = String(toText(text, false) || "").split("\n")[0].trim();
      if (out1) t.cmdEl.textContent = out1.length > 90 ? out1.slice(0, 90) + "…" : out1;
    }
    t.details.open = (!ok) && !t.details.hidden;
    t.done = true;
    t.ms = dur;
    var box = scrollBox();
    if (box && nearBottom(box)) { try { box.scrollTop = box.scrollHeight; } catch (e) {} }
    return true;
  }

  function reason(text) {
    if (text === undefined || text === null) return false;
    var _rt = String(text);
    if (!_rt) return true;
    if (_rt === reasonBuffer) return true;
    if (reasonBuffer && _rt.indexOf(reasonBuffer) === 0) reasonBuffer = _rt;
    else reasonBuffer += _rt;  /* REASON_DEDUPE_V2: substring dedupe was losing repeated chunks */
    reasonSeen = true;
    if (!mounted) return true;
    ensureReason();
    /* OPENCODE_THINK_COLLAPSED_V1: never auto-open reasoning while it streams */
    if (!reasonScheduled) {
      reasonScheduled = true;
      raf(function () {
        reasonScheduled = false;
        flushReason();
      });
    }
    return true;
  }

  function finishRunning(ok, note) {
    /* TOOLCARD_FINAL_V1 (2026-12-04): at the end of the turn no card may
       remain "run" (◐). If tool_result did not arrive, close as ok/err.
       The status line must not remain on "Razmišljam…"/"radi…" (THINK_GUARD_V1). */
    var good = ok !== false;
    for (var k in tools) {
      if (!Object.prototype.hasOwnProperty.call(tools, k)) continue;
      var t = tools[k];
      if (!t || t.done) continue;
      try { toolEnd(k, good, good ? "(no separate result)" : "(stopped before result)", now() - t.t0); } catch (e) {}
      t.done = true;
    }
    phase = good ? "done" : "error";
    if (statusBar) statusBar.setAttribute("data-phase", good ? "done" : "error");
    if (phaseEl) phaseEl.textContent = good ? (PHASE_LABELS.done || "Done") : (PHASE_LABELS.error || "Error");
    try { if (reasonDetails && !reasonUserToggled) reasonDetails.open = false; } catch (eRC) {}
    if (textEl) textEl.textContent = "";
    if (metaEl) metaEl.textContent = "";
    stopTimer();
    return true;
  }

  function endStatus(ok) {
    /* THINK_GUARD_V1 (2026-12-04): when the turn ends, the entire status line is hidden —
       no more "Razmišljam…"/timer/row taking up space below the answer.
       The error remains visible (“Greška”). */
    if (statusBar) {
      statusBar.setAttribute("data-phase", ok === false ? "error" : "done");
      statusBar.hidden = (ok !== false);
      if (ok === false) {
        if (phaseEl) phaseEl.textContent = PHASE_LABELS.error || "Error";
        if (textEl) textEl.textContent = "";
        if (metaEl) metaEl.textContent = "";
      }
    }
    stopTimer();
    return true;
  }

  function isMounted() {
    return !!(mounted && root && statusBar);
  }

  window.LivePanels = {
    mount: mount,
    reset: reset,
    setPhase: setPhase,
    status: status,
    toolStart: toolStart,
    intentText: toolIntentText,
    toolEnd: toolEnd,
    finishRunning: finishRunning,
    endStatus: endStatus,
    reason: reason,
    isMounted: isMounted
  };
})();

/* LIVE_PANELS_CONNECTED_V1: never reuse a detached singleton panel */
(function () {
  try {
    var _iv = setInterval(function () {
      var w = document.getElementById("livePanel");
      if (w && !w.isConnected && window.LivePanels && typeof window.LivePanels.reset === "function") {
        try { window.LivePanels.reset(); } catch (e) {}
      }
      if (!w && document.body) clearInterval(_iv);
    }, 2000);
  } catch (e) {}
})();
