"""Extracted from gama_harness (_tavily) into gama_core.web.tavily; live harness context resolved at call time."""


def _tavily(harness, q, n=6):
    """Tavily search API (BYOK)."""
    h = harness
    _dead = h._dead
    _env_key = h._env_key
    _mark_dead = h._mark_dead
    requests = h.requests
    key = _env_key("TAVILY_API_KEY")
    if not key or requests is None or _dead("tavily"):
        return []
    try:
        r = requests.post("https://api.tavily.com/search",
                          json={"api_key": key, "query": q, "max_results": n, "search_depth": "basic"},
                          headers={"Content-Type": "application/json"}, timeout=12)
        if r.status_code in (401, 402, 403, 429, 432):
            _mark_dead("tavily", 600)
            return []
        d = r.json() or {}
        out = []
        for it in (d.get("results") or []):
            if not it.get("url"):
                continue
            out.append({"url": it.get("url"), "title": it.get("title") or "", "snippet": str(it.get("content") or "")[:300], "src": "tavily"})
        return out
    except Exception:
        return []

