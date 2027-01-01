"""Extracted from gama_harness (gama_tool_watch); live harness context resolved at call time."""


def tool_watch(harness, args):
    """WATCH_V1: start/status/stop/list — polling watcher koji pokrece cmd na izmjenu."""
    h = harness
    _GATE_DESTR = h._GATE_DESTR
    _NT_ROOTS = h._NT_ROOTS
    _WATCH = h._WATCH
    _WATCH_LOCK = h._WATCH_LOCK
    _re = h._re
    _watch_sig = h._watch_sig
    os = h.os
    subprocess = h.subprocess
    threading = h.threading
    time = h.time
    try:
        a = args or {}
        op = str(a.get("op") or "list").lower()
        if op == "start":
            path = str(a.get("path") or "")
            cmd = str(a.get("cmd") or "")
            if not path or not cmd:
                return {"ok": False, "err": "path i cmd su obavezni"}
            if _GATE_DESTR.search(cmd) or _re.search(r"gama[ _-]*harness|gama_sigil_guard|gama_policy|/etc/gama-harness", cmd, _re.I):
                return {"ok": False, "err": "rejected: destructive/self command in watch"}
            rp = os.path.realpath(path)
            if not any(rp == os.path.realpath(r) or rp.startswith(os.path.realpath(r).rstrip("/") + "/") for r in _NT_ROOTS):
                return {"ok": False, "err": "path is not in allowed roots"}
            if not os.path.exists(rp):
                return {"ok": False, "err": "path does not exist"}
            key = str(a.get("id") or ("w_%d" % int(time.time() * 1000)))[:80]
            interval = max(1.0, min(30.0, float(a.get("interval") or 2)))
            st = {"stop": threading.Event(), "events": [], "path": rp, "cmd": cmd, "sig": _watch_sig(rp), "ts": time.time()}

            def _loop():
                _last = st["sig"]
                while not st["stop"].wait(interval):
                    s2 = _watch_sig(rp)
                    if s2 and s2 != _last:
                        _last = s2
                        st["sig"] = s2
                        try:
                            pr = subprocess.run(["/bin/bash", "-lc", cmd], capture_output=True, text=True, timeout=30)
                            ev = {"ts": time.time(), "rc": pr.returncode,
                                  "out": ((pr.stdout or "") + (pr.stderr or ""))[:800]}
                        except Exception as e:
                            ev = {"ts": time.time(), "rc": None, "out": "ERR " + str(e)[:200]}
                        st["events"].append(ev)
                        st["events"] = st["events"][-50:]

            th = threading.Thread(target=_loop, daemon=True)
            th.start()
            st["thread"] = th
            with _WATCH_LOCK:
                if len(_WATCH) >= 10:
                    return {"ok": False, "err": "max 10 watchera"}
                _WATCH[key] = st
            return {"ok": True, "id": key, "path": rp, "interval": interval}
        if op == "status":
            key = str(a.get("id") or "")
            with _WATCH_LOCK:
                st = _WATCH.get(key)
            if not st:
                return {"ok": False, "err": "no watcher", "id": key}
            return {"ok": True, "id": key, "path": st["path"], "running": not st["stop"].is_set(),
                    "events": st["events"][-20:]}
        if op == "stop":
            key = str(a.get("id") or "")
            with _WATCH_LOCK:
                st = _WATCH.pop(key, None)
            if st:
                st["stop"].set()
                try:
                    st["thread"].join(timeout=2)
                except Exception:
                    pass
            return {"ok": True, "id": key, "stopped": bool(st)}
        if op == "list":
            with _WATCH_LOCK:
                _ls = [{"id": k, "path": v["path"], "running": not v["stop"].is_set(), "events": len(v["events"])} for k, v in _WATCH.items()]
            return {"ok": True, "watchers": _ls}
        return {"ok": False, "err": "op: start|status|stop|list"}
    except Exception as e:
        return {"ok": False, "err": "watch: %s" % str(e)[:200]}


