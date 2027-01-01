"""Extracted from gama_harness (_bg_subs_save) into gama_core.runtime.bg_subs_save; live harness context resolved at call time."""


def _bg_subs_save(harness):
    """SUBAGENT_BG_DURABLE_V1: persist background subagent records (0600, atomic, cap 100)."""
    h = harness
    _BG_SUBS = h._BG_SUBS
    _BG_SUBS_FILE = h._BG_SUBS_FILE
    _BG_SUBS_LOCK = h._BG_SUBS_LOCK
    _BG_SUBS_SAVE_LOCK = h._BG_SUBS_SAVE_LOCK
    _threading = h._threading
    json = h.json
    os = h.os
    try:
        with _BG_SUBS_LOCK:
            _vals = sorted([dict(v) for v in _BG_SUBS.values()], key=lambda x: float(x.get("ts") or 0))
            _keep = _vals[-100:]
            _data = {str(x.get("id") or i): x for i, x in enumerate(_keep)}
        os.makedirs(os.path.dirname(_BG_SUBS_FILE) or ".", exist_ok=True)
        _tmp = _BG_SUBS_FILE + ".tmp.%d.%d" % (os.getpid(), _threading.get_ident())
        with _BG_SUBS_SAVE_LOCK:
            _fd = os.open(_tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            try:
                with os.fdopen(_fd, "w", encoding="utf-8") as _fh:
                    json.dump(_data, _fh, ensure_ascii=False, default=str)
                    try:
                        _fh.flush()
                        os.fsync(_fh.fileno())
                    except Exception:
                        pass
            except Exception:
                try:
                    os.close(_fd)
                except Exception:
                    pass
                raise
            os.replace(_tmp, _BG_SUBS_FILE)
    except Exception:
        pass

