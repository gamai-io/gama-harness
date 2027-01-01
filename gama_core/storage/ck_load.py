"""Extracted from gama_harness (_ck_load) into gama_core.storage.ck_load; live harness context resolved at call time."""


def _ck_load(harness, sid):
    h = harness
    _CK_TTL = h._CK_TTL
    _ck_path = h._ck_path
    json = h.json
    os = h.os
    time = h.time
    try:
        _sid = str(sid or "")
        if not _sid:
            return None
        _p = _ck_path(_sid)
        if not os.path.isfile(_p) or os.path.islink(_p):
            return None
        with open(_p, "r", encoding="utf-8", errors="replace") as _f:
            _rec = json.load(_f)
        if not isinstance(_rec, dict) or str(_rec.get("sid") or "") != _sid:
            return None
        if (time.time() - float(_rec.get("ts") or 0)) > _CK_TTL:
            return None
        return _rec
    except Exception:
        return None

