"""Extracted from gama_harness (gama_ck_save); live harness context resolved at call time."""


def ck_save(harness, sid, task=None, step=None, traj=None, extra=None):
    """Atomic state write (tmp + os.replace, 0600). Returns True/False."""
    h = harness
    _ck_load = h._ck_load
    _ck_path = h._ck_path
    _ck_prune = h._ck_prune
    _fh = h._fh
    _secret_scrub = h._secret_scrub
    _threading = h._threading
    _undo_open_write = h._undo_open_write
    _written_files = h._written_files
    json = h.json
    log = h.log
    os = h.os
    time = h.time
    try:
        _sid = str(sid or "")
        if not _sid:
            return False
        _p = _ck_path(_sid)
        _prev = _ck_load(_sid) or {}
        _rec = dict(_prev)
        _rec["sid"] = _sid
        _rec["ts"] = int(time.time())
        if task is not None:
            _tnew = str(task)
            try:
                _is_resume = _tnew.lstrip().startswith(("STANJE IZ PRETHODNOG TOKA", "NASTAVAK ISTOG ZADATKA"))
                _old_t = str(_prev.get("task") or "")
                if (not _is_resume) and _old_t and (_old_t[:200] != _tnew[:200]):
                    _keep_w = [x for x in (_prev.get("written") or [])
                               if os.path.isfile(str((x or {}).get("path") or ""))]
                    _rec["written"] = _keep_w
                    _rec.pop("last_tools", None)
            except Exception:
                pass
            _keep_task = bool(_tnew.lstrip().startswith(("STANJE IZ PRETHODNOG TOKA", "NASTAVAK ISTOG ZADATKA")) and _rec.get("task"))
            if _keep_task:
                pass
            elif "ORIGINALNI ZADATAK: " in _tnew:
                try:
                    _ot = _tnew.split("ORIGINALNI ZADATAK: ", 1)[1].split("\n", 1)[0].strip()
                    _rec["task"] = (_ot or _tnew)[:4000]
                except Exception:
                    _rec["task"] = _tnew[:4000]
            else:
                _rec["task"] = _tnew[:4000]
        if step is not None:
            _rec["step"] = int(step)
        if traj is not None:
            _wl, _seen = [], set()
            _oldmap = {str((x or {}).get("path") or ""): (x or {}) for x in (_rec.get("written") or [])}
            for _f in _written_files(traj)[:12]:
                try:
                    _sz = os.path.getsize(_f)
                    _mt = int(os.path.getmtime(_f))
                    _prevx = _oldmap.get(_f) or {}
                    if (_prevx.get("size") == _sz and _prevx.get("mtime") == _mt and _prevx.get("sha")):
                        _sha = _prevx.get("sha")
                    else:
                        _sha = _fh(_f)[:16] if _sz <= 8 * 1024 * 1024 else "size:%d" % _sz
                    _wl.append({"path": _f, "size": _sz, "mtime": _mt, "sha": _sha, "missing": False})
                    _seen.add(_f)
                except Exception:
                    continue
            for _x in (_rec.get("written") or []):
                _px = str((_x or {}).get("path") or "")
                if _px and _px not in _seen and len(_wl) < 16:
                    _nx = dict(_x)
                    _nx["missing"] = not os.path.isfile(_px)
                    _wl.append(_nx)
            _rec["written"] = _wl
            _tl = []
            for _t in (traj or [])[-6:]:
                if not isinstance(_t, dict):
                    continue
                _a = _t.get("args") or {}
                _tl.append({"tool": str(_t.get("tool") or ""), "ok": bool(_t.get("ok")),
                            "arg": str((_a.get("path") or _a.get("cmd") or ""))[:120]})
            _rec["last_tools"] = _tl
        if isinstance(extra, dict):
            _rec.update(extra)
        try:  # CK_REDACT_V1: tokens/URLs with passwords do not go into the plaintext checkpoint
            if _rec.get("task"):
                _rec["task"] = _secret_scrub(str(_rec["task"]))[:4000]
            for _lt in (_rec.get("last_tools") or []):
                if isinstance(_lt, dict) and _lt.get("arg"):
                    _lt["arg"] = _secret_scrub(str(_lt["arg"]))[:160]
        except Exception:
            pass
        try:  # CK_JSON_SAFE_V1: bytes/objects in extra must not silently kill the write
            _data = json.dumps(_rec, ensure_ascii=False)
        except Exception:
            _data = json.dumps(_rec, ensure_ascii=False, default=str)
        if len(_data) > 200000:   # CK_JSON_VALID_V1: string slicing produced invalid JSON
            _rec = {"sid": _rec.get("sid"), "ts": _rec.get("ts"),
                    "task": str(_rec.get("task") or "")[:2000],
                    "step": _rec.get("step"),
                    "written": [{"path": x.get("path"), "size": x.get("size"),
                                 "sha": x.get("sha"), "missing": x.get("missing")}
                                for x in (_rec.get("written") or [])[:8]]}
            try:
                _data = json.dumps(_rec, ensure_ascii=False)
            except Exception:
                _data = json.dumps(_rec, ensure_ascii=False, default=str)
        _tmp = _p + ".%d.%d.tmp" % (os.getpid(), _threading.get_ident())
        _undo_open_write(_tmp, _data)
        os.replace(_tmp, _p)
        _ck_prune()
        return True
    except Exception as _cke:
        try:
            log("CHECKPOINT_V1 save FAIL: %s" % str(_cke)[:120], "warn")
        except Exception:
            pass
        return False


