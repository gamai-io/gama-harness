"""Extracted from gama_harness (_brave) into gama_core.web.brave; live harness context resolved at call time."""


def _brave(harness, q, n=6):
    """Brave Search API (BYOK BRAVE_API_KEY)."""
    h = harness
    _dead = h._dead
    _env_key = h._env_key
    _mark_dead = h._mark_dead
    requests = h.requests
    key = _env_key("BRAVE_API_KEY")
    if not key or requests is None or _dead("brave"):
        return []
    try:
        r = requests.get("https://api.search.brave.com/res/v1/web/search",
                         params={"q": q, "count": max(1, int(n))},
                         headers={"X-Subscription-Token": key, "Accept": "application/json"}, timeout=12)
        if r.status_code in (401, 402, 403, 429):
            _mark_dead("brave", 600)
            return []
        out = []
        for it in (((r.json() or {}).get("web") or {}).get("results") or []):
            if not it.get("url"):
                continue
            out.append({"url": it.get("url"), "title": it.get("title") or "",
                        "snippet": it.get("description") or "", "src": "brave"})
        return out
    except Exception:
        return []

