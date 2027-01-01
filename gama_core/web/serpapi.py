"""Extracted from gama_harness (_serpapi) into gama_core.web.serpapi; live harness context resolved at call time."""


def _serpapi(harness, q, n=6):
    """SerpAPI — Google rezultati (BYOK)."""
    h = harness
    _dead = h._dead
    _env_key = h._env_key
    _mark_dead = h._mark_dead
    requests = h.requests
    key = _env_key("SERPAPI_API_KEY")
    if not key or requests is None or _dead("serpapi"):
        return []
    try:
        r = requests.get("https://serpapi.com/search.json",
                         params={"q": q, "api_key": key, "engine": "google", "num": n}, timeout=12)
        if r.status_code in (400, 401, 402, 403, 429):
            _mark_dead("serpapi", 600)
            return []
        d = r.json() or {}
        out = []
        for it in (d.get("organic_results") or []):
            if not it.get("link"):
                continue
            out.append({"url": it.get("link"), "title": it.get("title") or "", "snippet": it.get("snippet") or "", "src": "serpapi"})
        return out
    except Exception:
        return []

