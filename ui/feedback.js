/* GAMA_FEEDBACK_V1 (2026-11-13)
 * UI feedback capture for Approve/Reject of a diff in harness chat.
 * - POST /feedback {sid, kind, tool, path}; feature-detect: if the endpoint
 *   does not exist (404/405) or the network fails, the event stays in the localStorage
 *   queue (max 100) and is sent on the next flush (retry).
 * - record() is synchronous and never throws: the UI is not blocked.
 * Works in the browser (window.GamaFeedback) and in node (module.exports, for tests). */
(function (root, factory) {
  "use strict";
  var api = factory(root || {});
  if (typeof module === "object" && module && module.exports) module.exports = api;
  if (root) root.GamaFeedback = api;
})(
  typeof globalThis !== "undefined" ? globalThis : (typeof window !== "undefined" ? window : this),
  function (root) {
    "use strict";

    var KEY = "gama.feedbackQueue";
    var ENDPOINT = "/feedback";
    var MAX = 100;
    var RETRY_MS = 30000;

    var _mem = {};
    var _timer = null;
    var _interval = null;
    var _inflight = false;
    var _started = false;

    function memStore() {
      return {
        getItem: function (k) {
          return Object.prototype.hasOwnProperty.call(_mem, k) ? _mem[k] : null;
        },
        setItem: function (k, v) {
          _mem[k] = String(v);
        },
        removeItem: function (k) {
          delete _mem[k];
        }
      };
    }

    function getStore() {
      try {
        var ls = root && root.localStorage;
        if (ls) {
          var probe = "__gama_fb_probe__";
          ls.setItem(probe, "1");
          ls.removeItem(probe);
          return ls;
        }
      } catch (e) {}
      return memStore();
    }

    function loadQueue() {
      try {
        var raw = getStore().getItem(KEY);
        var q = raw ? JSON.parse(raw) : [];
        return Array.isArray(q) ? q : [];
      } catch (e) {
        return [];
      }
    }

    function saveQueue(q) {
      var out = Array.isArray(q) ? q : [];
      if (out.length > MAX) out = out.slice(out.length - MAX);
      try {
        getStore().setItem(KEY, JSON.stringify(out));
      } catch (e) {}
      return out;
    }

    function makeEvent(kind, extra) {
      extra = extra || {};
      return {
        sid: extra.sid || null,
        kind: String(kind || "edit"),
        tool: extra.tool || "apply_patch",
        path: extra.path || null,
        ts: Date.now(),
        attempts: 0
      };
    }

    function enqueue(ev) {
      var q = loadQueue();
      q.push(ev);
      return saveQueue(q).length;
    }

    function sameEvent(a, b) {
      return !!a && !!b && a.ts === b.ts && a.kind === b.kind && a.sid === b.sid && a.path === b.path;
    }

    function markAttempt(ev) {
      var cur = loadQueue();
      for (var i = 0; i < cur.length; i++) {
        if (sameEvent(cur[i], ev)) {
          cur[i].attempts = (cur[i].attempts || 0) + 1;
          break;
        }
      }
      saveQueue(cur);
    }

    function removeEvent(ev) {
      var cur = loadQueue();
      for (var i = 0; i < cur.length; i++) {
        if (sameEvent(cur[i], ev)) {
          cur.splice(i, 1);
          break;
        }
      }
      saveQueue(cur);
    }

    function post(ev, fetchImpl) {
      var f = fetchImpl || (root && root.fetch);
      if (typeof f !== "function") return Promise.resolve(false);
      var body = JSON.stringify({
        sid: ev.sid,
        kind: ev.kind,
        tool: ev.tool,
        path: ev.path
      });
      var _hdr = { "Content-Type": "application/json" };
      try {
        var _tk = localStorage.getItem("gama_token") || "";
        if (_tk) _hdr["X-Token"] = _tk;
      } catch (eT) {}
      return Promise.resolve()
        .then(function () {
          return f(ENDPOINT, {
            method: "POST",
            headers: _hdr,
            body: body,
            keepalive: true
          });
        })
        .then(function (res) {
          if (!res) return false;
          if (res.ok === true) return true;
          if (typeof res.status === "number") return res.status >= 200 && res.status < 300;
          return false;
        })
        .catch(function () {
          return false;
        });
    }

    function step(fetchImpl, sent) {
      var q = loadQueue();
      if (!q.length) return Promise.resolve({ sent: sent, left: 0, ok: true });
      var ev = q[0];
      markAttempt(ev);
      return post(ev, fetchImpl).then(function (ok) {
        if (!ok) {
          return { sent: sent, left: loadQueue().length, ok: false };
        }
        removeEvent(ev);
        return step(fetchImpl, sent + 1);
      });
    }

    function flush(opts) {
      opts = opts || {};
      if (_inflight) {
        return Promise.resolve({ sent: 0, left: loadQueue().length, ok: false, busy: true });
      }
      _inflight = true;
      return step(opts.fetch, 0).then(
        function (r) {
          _inflight = false;
          return r;
        },
        function () {
          _inflight = false;
          return { sent: 0, left: loadQueue().length, ok: false };
        }
      );
    }

    function schedule() {
      if (typeof setTimeout !== "function") return;
      if (_timer) return;
      _timer = setTimeout(function () {
        _timer = null;
        try {
          flush();
        } catch (e) {}
      }, 0);
      if (_timer && typeof _timer.unref === "function") _timer.unref();
    }

    function record(kind, extra) {
      var ev = makeEvent(kind, extra);
      try {
        enqueue(ev);
      } catch (e) {}
      schedule();
      return ev;
    }

    function feedback(kind, extra) {
      record(kind, extra);
      return true;
    }

    function start() {
      if (_started) return;
      _started = true;
      flush();
      try {
        if (root && typeof root.addEventListener === "function") {
          root.addEventListener("online", function () {
            flush();
          });
        }
        if (root && typeof root.setInterval === "function") {
          _interval = root.setInterval(function () {
            if (loadQueue().length) flush();
          }, RETRY_MS);
        }
      } catch (e) {}
    }

    function reset() {
      if (_timer && typeof clearTimeout === "function") clearTimeout(_timer);
      _timer = null;
      if (_interval && typeof clearInterval === "function") clearInterval(_interval);
      _interval = null;
      _inflight = false;
      saveQueue([]);
    }

    return {
      KEY: KEY,
      ENDPOINT: ENDPOINT,
      MAX: MAX,
      RETRY_MS: RETRY_MS,
      record: record,
      feedback: feedback,
      enqueue: enqueue,
      makeEvent: makeEvent,
      queue: loadQueue,
      flush: flush,
      retry: flush,
      start: start,
      reset: reset,
      _post: post
    };
  }
);
