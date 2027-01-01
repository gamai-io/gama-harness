"""Extracted from gama_harness (_ck_clear) into gama_core.sessions.ck_clear; live harness context resolved at call time."""


def _ck_clear(harness, sid):
    h = harness
    _ck_path = h._ck_path
    os = h.os
    try:
        _p = _ck_path(sid)
        if os.path.isfile(_p):
            os.remove(_p)
        return True
    except Exception:
        return False

