"""Extracted from gama_harness (_serper) into gama_core.web.serper; live harness context resolved at call time."""


def _serper(harness, q, n=6):
    """Serper.dev — Google rezultati (X-API-KEY)."""
    h = harness
    _dead = h._dead
    _env_key = h._env_key
    _mark_dead = h._mark_dead
    _re = h._re
    requests = h.requests
    key = _env_key("SERPER_API_KEY")
    if not key or requests is None or _dead("serper"):
        return []
    try:
        r = requests.post("https://google.serper.dev/search",
                          json=dict({"q": q, "num": max(1, int(n))}, **({"tbs": "qdr:d"} if _re.search(r"\b(danas|today|jutros|sada)\b", str(q).lower()) else {})),
                          headers={"X-API-KEY": key, "Content-Type": "application/json"}, timeout=12)
        if r.status_code in (400, 401, 402, 403, 429):
            _mark_dead("serper", 600)
            return []
        d = r.json() or {}
        out = []
        for it in (d.get("organic") or []):
            if not it.get("link"):
                continue
            out.append({"url": it.get("link"), "title": it.get("title") or "", "snippet": it.get("snippet") or "", "src": "serper"})
        return out
    except Exception:
        return []

