"""Extracted from gama_harness (_resume_load) into gama_core.storage.resume_load; live harness context resolved at call time."""


def _resume_load(harness, sid):
    h = harness
    _RESUME_DIR = h._RESUME_DIR
    _safe_sid = h._safe_sid
    _sid_ok = h._sid_ok
    json = h.json
    os = h.os
    try:
        if not _sid_ok(str(sid or "")):
            return None
        pth = os.path.join(_RESUME_DIR, "%s.json" % _safe_sid(sid)[:80])
        if not os.path.isfile(pth):
            return None
        with open(pth, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None

