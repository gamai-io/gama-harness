"""Extracted from gama_harness (_evlog_append) into gama_core.storage.evlog_append; live harness context resolved at call time."""


def _evlog_append(harness, sid, d):
    """DURABLE_EVENT_LOG_V1: append compact, redacted critical stream events to _events/<sid>.jsonl."""
    h = harness
    _EV_LOG_DIR = h._EV_LOG_DIR
    _EV_LOG_LOCK = h._EV_LOG_LOCK
    _EV_LOG_TYPES = h._EV_LOG_TYPES
    _evlog_path = h._evlog_path
    _secret_scrub = h._secret_scrub
    _sid_ok = h._sid_ok
    _stream_strip = h._stream_strip
    json = h.json
    os = h.os
    time = h.time
    try:
        _sid = str(sid or "")
        if not _sid or not _sid_ok(_sid):
            return
        if not isinstance(d, dict):
            return
        _ty = str(d.get("type") or "")
        if _ty not in _EV_LOG_TYPES:
            return
        _rec = _stream_strip(d) or {}
        _rec = {k: v for k, v in _rec.items() if k != "sid"}
        _rec["type"] = _ty
        _rec["sid"] = _sid
        _rec["ts"] = int(time.time() * 1000)
        _js = _secret_scrub(json.dumps(_rec, ensure_ascii=False, default=str))
        if len(_js) > 12000:
            _js = _js[:12000]
        os.makedirs(_EV_LOG_DIR, mode=0o700, exist_ok=True)
        _fp = _evlog_path(_sid)
        with _EV_LOG_LOCK:
            with open(_fp, "a", encoding="utf-8") as _f:
                _f.write(_js + "\n")
            try:
                os.chmod(_fp, 0o600)
            except Exception:
                pass
            try:
                if os.path.getsize(_fp) > 2000000:
                    with open(_fp, "r", encoding="utf-8", errors="replace") as _f:
                        _lines = _f.read().splitlines()[-1500:]
                    _tmp = _fp + ".tmp.%d" % os.getpid()
                    with open(_tmp, "w", encoding="utf-8") as _tf:
                        _tf.write("\n".join(_lines) + "\n")
                    try:
                        os.chmod(_tmp, 0o600)
                    except Exception:
                        pass
                    os.replace(_tmp, _fp)
            except Exception:
                pass
    except Exception:
        pass

