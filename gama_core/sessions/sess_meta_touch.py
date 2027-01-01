"""Extracted from gama_harness (_sess_meta_touch) into gama_core.sessions.sess_meta_touch; live harness context resolved at call time."""


def _sess_meta_touch(harness, sid, ts=None, n=None, extra=None):
    """SESS_META_MERGE_V1: update counters without dropping name/plan/parent/fork metadata."""
    h = harness
    SESS_META = h.SESS_META
    _s = str(sid or "")
    if not _s:
        return None
    _m = dict(SESS_META.get(_s) or {})
    if ts is not None:
        try: _m["ts"] = int(ts)
        except Exception: pass
    if n is not None:
        try: _m["n"] = int(n)
        except Exception: pass
    for _k, _v in (extra or {}).items():
        if _v is not None:
            _m[str(_k)] = _v
    SESS_META[_s] = _m
    return _m

