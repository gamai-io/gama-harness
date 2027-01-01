"""Extracted from gama_harness (gama_nt_process); live harness context resolved at call time."""


def nt_process(harness, args):
    """NATIVE_TOOLS_2_V1: list|output|wait|kill over processes started by harness."""
    h = harness
    _CUR_SID = h._CUR_SID
    _CUR_SID_V = h._CUR_SID_V
    _PROCS = h._PROCS
    _PROCS_LOCK = h._PROCS_LOCK
    _nt_proc_log = h._nt_proc_log
    _nt_proc_state = h._nt_proc_state
    os = h.os
    subprocess = h.subprocess
    time = h.time
    import signal as _sig
    _a = str(args.get("action") or "list").strip().lower()
    try:
        _tail = max(1, min(int(args.get("tail") or 100), 5000))
    except Exception:
        _tail = 100
    try:
        _tmo = max(1, min(int(args.get("timeout") or 30), 120))
    except Exception:
        _tmo = 30
    try:
        _cur_sid_p = str(_CUR_SID_V.get() or getattr(_CUR_SID, "v", "") or "")
    except Exception:
        _cur_sid_p = ""

    def _proc_mine(_r):
        try:
            if not _cur_sid_p:
                return True
            _rs = str((_r or {}).get("sid") or "")
            return (not _rs) or _rs == _cur_sid_p
        except Exception:
            return True

    if _a in ("list", "ls"):
        _items = []
        with _PROCS_LOCK:
            _snap = [r for r in _PROCS.values() if _proc_mine(r)]
        for _r in sorted(_snap, key=lambda x: x.get("t0") or 0):
            _items.append({"pid": _r.get("pid"), "cmd": _r.get("cmd"),
                           "start": _r.get("start"), "status": _nt_proc_state(_r),
                           "rc": _r.get("rc"), "log": _r.get("log"),
                           "age_s": int(time.time() - (_r.get("t0") or time.time()))})
        return {"ok": True, "count": len(_items), "processes": _items}
    if _a not in ("output", "wait", "kill"):
        return {"ok": False, "err": "action must be list|output|wait|kill"}
    try:
        _pid = int(args.get("pid"))
    except Exception:
        return {"ok": False, "err": "pid is required (number from action=list)"}
    with _PROCS_LOCK:
        _rec = _PROCS.get(_pid)
    if _rec and not _proc_mine(_rec):
        return {"ok": False, "err": "pid %d pripada drugoj sesiji" % _pid}
    if not _rec:
        return {"ok": False, "err": "pid %d not in harness registry (process only sees its own processes)" % _pid}
    if _a == "kill":
        _how = "SIGTERM"
        try:
            try:
                os.killpg(os.getpgid(_pid), _sig.SIGTERM)
            except Exception:
                os.kill(_pid, _sig.SIGTERM)
        except Exception as _e:
            return {"ok": False, "err": "kill: %s" % str(_e)[:160]}
        _p = _rec.get("proc")
        try:
            if _p is not None:
                _p.wait(timeout=3)
        except Exception:
            pass
        if _nt_proc_state(_rec) == "running":
            _how = "SIGKILL"
            try:
                try:
                    os.killpg(os.getpgid(_pid), _sig.SIGKILL)
                except Exception:
                    os.kill(_pid, _sig.SIGKILL)
            except Exception as _e:
                return {"ok": False, "err": "kill -9: %s" % str(_e)[:160]}
            try:
                if _p is not None:
                    _p.wait(timeout=3)
            except Exception:
                pass
        _rec["status"] = "killed"
        return {"ok": True, "pid": _pid, "signal": _how, "status": _nt_proc_state(_rec),
                "rc": _rec.get("rc"), "log": _rec.get("log")}
    if _a == "wait":
        _t0 = time.time()
        _p = _rec.get("proc")
        _timed = False
        try:
            if _p is not None:
                _p.wait(timeout=_tmo)
            else:
                _dl = _t0 + _tmo
                while time.time() < _dl and _nt_proc_state(_rec) == "running":
                    time.sleep(0.2)
        except subprocess.TimeoutExpired:
            _timed = True
        except Exception as _e:
            return {"ok": False, "err": "wait: %s" % str(_e)[:160]}
        _st = _nt_proc_state(_rec)
        if _timed or _st == "running":
            return {"ok": True, "pid": _pid, "status": "running", "timeout": True,
                    "waited_s": int(time.time() - _t0), "log": _rec.get("log")}
        _rc = _rec.get("rc")
        try:
            if _p is not None and _p.returncode is not None:
                _rc = _p.returncode
                _rec["rc"] = _rc
        except Exception:
            pass
        return {"ok": _rc == 0, "pid": _pid, "status": _st, "rc": _rc,
                "waited_s": int(time.time() - _t0), "log": _rec.get("log")}
    _log = _rec.get("log") or _nt_proc_log(_pid)
    if not os.path.exists(_log):
        return {"ok": False, "err": "no log for pid %d: %s" % (_pid, _log)}
    try:
        with open(_log, "r", encoding="utf-8", errors="replace") as _f:
            _lines = _f.read().splitlines()
    except Exception as _e:
        return {"ok": False, "err": "log read: %s" % str(_e)[:160]}
    _sel = _lines[-_tail:]
    return {"ok": True, "pid": _pid, "status": _nt_proc_state(_rec), "rc": _rec.get("rc"),
            "lines": len(_lines), "tail": "\n".join(_sel), "log": _log}


