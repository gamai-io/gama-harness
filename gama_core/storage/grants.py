"""Extracted from gama_harness (gama_grants); live harness context resolved at call time."""


def grant_load(harness, ):
    """GRANT_STORE_V2 + GRANT_NONBLOCK_V1: file read/parse OUTSIDE _GRANT_LOCK, cache by (mtime,size) 5s."""
    h = harness
    _GRANT_CACHE = h._GRANT_CACHE
    _GRANT_D = h._GRANT_D
    _GRANT_FILE = h._GRANT_FILE
    _GRANT_GEN = h._GRANT_GEN
    _GRANT_LOCK = h._GRANT_LOCK
    json = h.json
    os = h.os
    time = h.time
    try:
        with _GRANT_LOCK:
            if _GRANT_D:
                return
            _gen0 = int(_GRANT_GEN.get("n") or 0)
        try:
            _st = os.stat(_GRANT_FILE)
            _sig = (int(_st.st_mtime_ns), int(_st.st_size))
        except Exception:
            _sig = ("missing", 0)
        _now = time.time()
        with _GRANT_LOCK:
            if _GRANT_CACHE.get("sig") == _sig and (_now - float(_GRANT_CACHE.get("ts") or 0.0)) < 5.0:
                return
        _d = None
        if _sig[0] != "missing":
            try:
                with open(_GRANT_FILE, "r", encoding="utf-8") as _f:
                    _d = json.load(_f) or {}
            except Exception:
                _d = {}
        _new = {}
        if isinstance(_d, dict):
            for _k, _v in _d.items():
                try:
                    if isinstance(_v, dict):
                        if float(_v.get("exp") or 0.0) > _now:
                            _new[str(_k)] = {"exp": float(_v.get("exp") or 0.0),
                                             "level": str(_v.get("level") or "full")}
                    else:
                        _e = float(_v)
                        if _e > _now:
                            _new[str(_k)] = _e
                except Exception:
                    continue
        with _GRANT_LOCK:
            if int(_GRANT_GEN.get("n") or 0) == _gen0:
                if not _GRANT_D:
                    _GRANT_D.update(_new)
                _GRANT_CACHE["sig"] = _sig
                _GRANT_CACHE["ts"] = time.time()
    except Exception:
        pass


def grant_save(harness, ):
    """GRANT_STORE_V2 + GRANT_NONBLOCK_V1: snapshot under lock, write+fsync+replace outside lock."""
    h = harness
    _GRANT_CACHE = h._GRANT_CACHE
    _GRANT_D = h._GRANT_D
    _GRANT_FILE = h._GRANT_FILE
    _GRANT_IO_LOCK = h._GRANT_IO_LOCK
    _GRANT_LOCK = h._GRANT_LOCK
    json = h.json
    os = h.os
    time = h.time
    try:
        os.makedirs(os.path.dirname(_GRANT_FILE), exist_ok=True)
        with _GRANT_LOCK:
            _snap = dict(_GRANT_D)
        with _GRANT_IO_LOCK:
            _tmp = "%s.tmp.%d.%d" % (_GRANT_FILE, os.getpid(), int(time.time() * 1000) % 100000)
            _fd = os.open(_tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(_fd, "w", encoding="utf-8") as _f:
                json.dump(_snap, _f)
                _f.flush()
                os.fsync(_f.fileno())
            os.replace(_tmp, _GRANT_FILE)
            try:
                os.chmod(_GRANT_FILE, 0o600)
            except Exception:
                pass
        with _GRANT_LOCK:
            _GRANT_CACHE["sig"] = None
            _GRANT_CACHE["ts"] = 0.0
        return True
    except Exception:
        return False


def grant_set(harness, sid, level="full", ttl=None):
    """SUPERADMIN_V1: level = full (existing without restrictions) | superadmin (nothing blocks it) | none (remove).
    GRANT_STORE_V2: never downgrades existing superadmin to full."""
    h = harness
    _GRANT_D = h._GRANT_D
    _GRANT_GEN = h._GRANT_GEN
    _GRANT_LOCK = h._GRANT_LOCK
    _GRANT_TTL = h._GRANT_TTL
    _grant_save = h._grant_save
    log = h.log
    time = h.time
    try:
        sid = str(sid or "")
        if not sid:
            return False
        level = str(level or "full").strip().lower()
        if level in ("none", "off", "revoke", "ukini", "0", "false"):
            with _GRANT_LOCK:
                _GRANT_D.pop(sid, None)
                _GRANT_GEN["n"] = int(_GRANT_GEN.get("n") or 0) + 1
            _grant_save()
            log("SUPERADMIN_V1: grant povucen za %s" % sid[:24])
            return True
        if level not in ("full", "superadmin", "admin"):
            level = "full"
        if level == "admin":
            level = "superadmin"
        _t = float(ttl) if ttl else float(_GRANT_TTL)
        _t = max(60.0, min(_t, 30 * 86400.0))
        with _GRANT_LOCK:
            _old = _GRANT_D.get(sid)
            _old_lvl = ""
            _old_exp = 0.0
            try:
                if isinstance(_old, dict):
                    _old_lvl = str(_old.get("level") or "full")
                    _old_exp = float(_old.get("exp") or 0.0)
                elif _old is not None:
                    _old_lvl = "full"
                    _old_exp = float(_old)
            except Exception:
                pass
            if (_old_exp > time.time() and _old_lvl == "superadmin" and level != "superadmin"):
                log("GRANT_STORE_V2: %-8s zadrzan (zahtjev %s ignorisan da se ne snizi)" % (sid[:24], level))
                return True
            _GRANT_D[sid] = {"exp": time.time() + _t, "level": level}
            _GRANT_GEN["n"] = int(_GRANT_GEN.get("n") or 0) + 1
        if not _grant_save():
            return False
        log("SESSION_GRANT_V1: sesija %s -> %s (%.1f h)" % (sid[:24], level, _t / 3600.0))
        return True
    except Exception:
        return False


def grant_info(harness, sid=None):
    """-> (active, level, expires_in_s) — prima stari float format i novi dict."""
    h = harness
    _GRANT_D = h._GRANT_D
    _GRANT_GEN = h._GRANT_GEN
    _GRANT_LOCK = h._GRANT_LOCK
    _cur_sid_any = h._cur_sid_any
    _grant_load = h._grant_load
    time = h.time
    try:
        _grant_load()
        _s = str(sid if sid is not None else "")
        if not _s:
            try:
                _s = _cur_sid_any()
            except Exception:
                _s = ""
        if not _s:
            return (False, "", 0.0)
        with _GRANT_LOCK:
            _v = _GRANT_D.get(_s)
            if _v is None:
                return (False, "", 0.0)
        if isinstance(_v, dict):
            _exp = float(_v.get("exp") or 0.0)
            _lvl = str(_v.get("level") or "full")
        else:
            _exp = float(_v); _lvl = "full"
        _rem = _exp - time.time()
        if _rem <= 0:
            try:
                with _GRANT_LOCK:
                    _GRANT_D.pop(_s, None)
                    _GRANT_GEN["n"] = int(_GRANT_GEN.get("n") or 0) + 1
            except Exception:
                pass
            return (False, "", 0.0)
        return (True, _lvl, _rem)
    except Exception:
        return (False, "", 0.0)


def grant_level(harness, sid=None):
    h = harness
    _grant_info = h._grant_info
    return _grant_info(sid)[1]


def grant_active(harness, sid=None):
    h = harness
    _grant_info = h._grant_info
    return _grant_info(sid)[0]


