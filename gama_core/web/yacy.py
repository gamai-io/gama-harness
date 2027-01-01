"""Extracted from gama_harness (_yacy) into gama_core.web.yacy; live harness context resolved at call time."""


def _yacy(harness, q, n=6):
    """YaCy — self-hosted P2P web search (no API key)."""
    h = harness
    _dead = h._dead
    _mark_dead = h._mark_dead
    os = h.os
    requests = h.requests
    base = os.environ.get("GAMA_YACY_URL", "http://127.0.0.1:8890").rstrip("/")
    if requests is None or _dead("yacy"):
        return []
    try:
        r = requests.get(base + "/yacysearch.json",
                         params={"query": q, "resource": "global", "maximumRecords": max(1, int(n))}, timeout=4)
        if not r.ok:
            if r.status_code in (401, 403, 429):
                _mark_dead("yacy")
            return []
        ch = (r.json().get("channels") or [{}])[0]
        out = []
        for it in (ch.get("items") or []):
            u = str(it.get("link") or "")
            if not u.startswith("http"):
                continue
            out.append({"url": u, "title": it.get("title") or "",
                        "snippet": str(it.get("description") or it.get("text") or "")[:300], "src": "yacy"})
        return out
    except Exception:
        _mark_dead("yacy", 300)
        return []

