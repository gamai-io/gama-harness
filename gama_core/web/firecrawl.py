"""Extracted from gama_harness (_firecrawl) into gama_core.web.firecrawl; live harness context resolved at call time."""


def _firecrawl(harness, q, n=6):
    """Firecrawl v2 (high-quality web search + scrape)."""
    h = harness
    _dead = h._dead
    _env_key = h._env_key
    _mark_dead = h._mark_dead
    requests = h.requests
    key = _env_key("FIRECRAWL_API_KEY")
    if not key or requests is None or _dead("firecrawl"):
        return []
    try:
        r = requests.post("https://api.firecrawl.dev/v2/search",
                          json={"query": q, "limit": n},
                          headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"}, timeout=12)
        if r.status_code in (401, 402, 403, 429):
            _mark_dead("firecrawl", 600)
            return []
        j = r.json() or {}
        d = j.get("data")
        arr = d.get("web") if isinstance(d, dict) else d
        arr = arr or []
        out = []
        for it in arr:
            if not isinstance(it, dict) or not it.get("url"):
                continue
            desc = it.get("description") or it.get("markdown") or ""
            out.append({"url": it.get("url"), "title": it.get("title") or "", "snippet": str(desc)[:300], "src": "firecrawl"})
        return out
    except Exception:
        return []

