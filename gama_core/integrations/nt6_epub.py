"""Extracted from gama_harness (_nt6_epub) into gama_core.integrations.nt6_epub; live harness context resolved at call time."""


def _nt6_epub(harness, s):
    h = harness
    from datetime import datetime, timezone
    from email.utils import parsedate_to_datetime
    _v = str(s or "").strip()
    if not _v:
        return None
    try:
        _d = parsedate_to_datetime(_v)
        if _d is not None:
            return _d.astimezone(timezone.utc).replace(tzinfo=None) if _d.tzinfo else _d
    except Exception:
        pass
    try:
        _d = datetime.fromisoformat(_v.replace("Z", "+00:00"))
        return _d.astimezone(timezone.utc).replace(tzinfo=None) if _d.tzinfo else _d
    except Exception:
        return None

