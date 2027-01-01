"""Extracted from gama_harness (_fc_record_writes) into gama_core.runtime.fc_record_writes; live harness context resolved at call time."""


def _fc_record_writes(harness, paths, checks=None, sid=None):
    """SWARM_FILE_CONFLICT_V1: after a successful write, remember writer+sha and return a warning string."""
    h = harness
    _fc_note_write = h._fc_note_write
    log = h.log
    _warn = []
    for _p in (paths or []):
        if not _p:
            continue
        _s = str(_p)
        try:
            _fc_note_write(sid, _s)
            _c = (checks or {}).get(_s) or {}
            _w = _c.get("warning")
            if _w and str(_w) not in _warn:
                _warn.append(str(_w))
                try:
                    log("FILE_CONFLICT_V1: %s %s" % (_s[:160], str(_w)[:240]), "warn")
                except Exception:
                    pass
        except Exception:
            pass
    return " | ".join(_warn) if _warn else None

