"""Extracted from gama_harness (gama_tool_pty); live harness context resolved at call time."""


def tool_pty(harness, args):
    """PTY_V1: start/run/write/read/stop/list nad pravim TTY procesom."""
    h = harness
    _GATE_DESTR = h._GATE_DESTR
    _PTY = h._PTY
    _PTY_LOCK = h._PTY_LOCK
    _cur_sid_now = h._cur_sid_now
    _pty_drain = h._pty_drain
    _re = h._re
    os = h.os
    time = h.time
    try:
        import pty as _pty, subprocess as _sp, signal as _sig
        a = args or {}
        op = str(a.get("op") or "run").lower()
        key = str(a.get("id") or _cur_sid_now() or "default")[:80]
        if op in ("start", "run"):
            cmd = str(a.get("cmd") or "").strip()
            if not cmd:
                return {"ok": False, "err": "no cmd"}
            if _GATE_DESTR.search(cmd) or _re.search(r"gama[ _-]*harness|gama_sigil_guard|gama_policy|/etc/gama-harness", cmd, _re.I):
                return {"ok": False, "err": "rejected: destructive/self command in pty"}
            _m, _s = _pty.openpty()
            p = _sp.Popen(["/bin/bash", "-lc", cmd], stdin=_s, stdout=_s, stderr=_s,
                          close_fds=True, start_new_session=True)
            os.close(_s)
            with _PTY_LOCK:
                _old = _PTY.get(key)
                if _old:
                    try:
                        os.killpg(os.getpgid(_old["p"].pid), _sig.SIGKILL)
                    except Exception:
                        pass
                    try:
                        os.close(_old["fd"])
                    except Exception:
                        pass
                _PTY[key] = {"p": p, "fd": _m, "ts": time.time()}
            inp = str(a.get("input") or "")
            if inp:
                try:
                    os.write(_m, (inp + ("" if inp.endswith("\n") else "\n")).encode())
                except Exception:
                    pass
            if op == "run":
                out = _pty_drain(_m, float(a.get("timeout") or 5))
                try:
                    p.terminate(); p.wait(timeout=2)
                except Exception:
                    try:
                        os.killpg(os.getpgid(p.pid), _sig.SIGKILL)
                    except Exception:
                        pass
                with _PTY_LOCK:
                    _PTY.pop(key, None)
                try:
                    os.close(_m)
                except Exception:
                    pass
                return {"ok": True, "id": key, "output": out[-8000:], "rc": p.returncode}
            return {"ok": True, "id": key, "pid": p.pid}
        st = None
        with _PTY_LOCK:
            st = _PTY.get(key)
        if op == "write":
            if not st:
                return {"ok": False, "err": "no session", "id": key}
            os.write(st["fd"], (str(a.get("input") or "") + "\n").encode())
            return {"ok": True, "id": key}
        if op == "read":
            if not st:
                return {"ok": False, "err": "no session", "id": key}
            return {"ok": True, "id": key, "output": _pty_drain(st["fd"], float(a.get("timeout") or 2))[-8000:]}
        if op == "stop":
            with _PTY_LOCK:
                st = _PTY.pop(key, None)
            if st:
                try:
                    os.killpg(os.getpgid(st["p"].pid), _sig.SIGKILL)
                except Exception:
                    try: st["p"].kill()
                    except Exception: pass
                try:
                    os.close(st["fd"])
                except Exception:
                    pass
            return {"ok": True, "id": key, "stopped": bool(st)}
        if op == "list":
            with _PTY_LOCK:
                _ls = [{"id": k, "pid": v["p"].pid, "alive": v["p"].poll() is None} for k, v in _PTY.items()]
            return {"ok": True, "sessions": _ls}
        return {"ok": False, "err": "op: start|run|write|read|stop|list"}
    except Exception as e:
        return {"ok": False, "err": "pty: %s" % str(e)[:200]}


