"""Extracted from gama_harness (try_fast_fetch) into gama_core.fastpath.try_fast_fetch; live harness context resolved at call time."""


def try_fast_fetch(harness, text):
    """FAST_FETCH_V1: 'fetch/check <url>' -> web_fetch immediately (~0.5-2s)."""
    h = harness
    _FETCH_ACT = h._FETCH_ACT
    _URL_RE = h._URL_RE
    web_fetch = h.web_fetch
    try:
        _m = _URL_RE.search(str(text or ""))
        if not _m or not _FETCH_ACT.search(str(text or "")):
            return None
        _r = web_fetch(_m.group(0), limit=4000)
        if _r.get("ok"):
            _tx = str(_r.get("text") or "")[:2500]
            return {"ok": True, "say": "**%s**\n```\n%s\n```" % (_m.group(0), _tx), "steps": 0, "fastpath": "fetch"}
        return {"ok": False, "say": "Cannot fetch %s: %s" % (_m.group(0), str(_r.get("err") or "")[:200]), "steps": 0, "fastpath": "fetch"}
    except Exception:
        return None

