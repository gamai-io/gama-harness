"""Extracted from gama_harness (_auto_resume_wanted) into gama_core.runtime.auto_resume_wanted; live harness context resolved at call time."""


def _auto_resume_wanted(harness, sid, text):
    """AUTO_RESUME_V1: fresh checkpoint + clear resume word -> continue without manual resume:true.

    Returns checkpoint dict or None. Not touched when the text is a new task (long/no cue).
    """
    h = harness
    _AUTO_RESUME_CUE = h._AUTO_RESUME_CUE
    _ck_load = h._ck_load
    _product_desktop = h._product_desktop
    os = h.os
    time = h.time
    try:
        if _product_desktop():
            return None  # DESKTOP_OPEN_V1: a typed message is a normal message, never an injected resume
        _ck = _ck_load(sid)
        if not _ck:
            return None
        _age = time.time() - float(_ck.get("ts") or 0)
        if _age > float(os.environ.get("GAMA_AUTO_RESUME_S", "900")):
            return None
        _t = str(text or "").strip()
        if len(_t) <= 200 and _AUTO_RESUME_CUE.search(_t):
            return _ck
        return None
    except Exception:
        return None

