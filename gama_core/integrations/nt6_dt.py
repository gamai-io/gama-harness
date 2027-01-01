"""Extracted from gama_harness (_nt6_dt) into gama_core.integrations.nt6_dt; live harness context resolved at call time."""


def _nt6_dt(harness, s):
    h = harness
    from datetime import datetime, timezone
    _v = str(s or "").strip()
    if not _v:
        return None, None
    _d = None
    try:
        _d = datetime.fromisoformat(_v.replace("Z", "+00:00"))
    except Exception:
        for _f in ("%Y-%m-%d %H:%M", "%Y-%m-%d", "%d.%m.%Y %H:%M", "%d.%m.%Y", "%Y%m%dT%H%M%SZ"):
            try:
                _d = datetime.strptime(_v, _f)
                break
            except Exception:
                _d = None
    if _d is None:
        return None, None
    if _d.tzinfo is not None:
        _d = _d.astimezone(timezone.utc).replace(tzinfo=None)
    return _d, _d.strftime("%Y%m%dT%H%M%SZ")

