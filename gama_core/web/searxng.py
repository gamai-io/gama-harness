"""Extracted from gama_harness (_searxng) into gama_core.web.searxng; live harness context resolved at call time."""


def _searxng(harness, q, n=8, base=None, tag="searxng"):
    """SEARXNG_SEARCH_V1: local/self-hosted or public SearXNG JSON endpoint."""
    h = harness
    CONFIG = h.CONFIG
    _mark_dead = h._mark_dead
    os = h.os
    requests = h.requests
    out = []
    url = str(base or os.environ.get("HARNESS_SEARXNG_URL") or os.environ.get("GAMA_SEARXNG_URL")
              or CONFIG.get("searxng_url") or "http://127.0.0.1:8888").rstrip("/")
    if not url:
        return out
    try:
        r = requests.get(url + "/search", params={"q": q, "format": "json", "language": "auto"},
                         headers={"User-Agent": "Mozilla/5.0", "Accept": "application/json"}, timeout=8)
        if not r.ok or "json" not in (r.headers.get("content-type") or ""):
            _mark_dead(tag, 180)
            return out
        for it in ((r.json() or {}).get("results") or []):
            href = str(it.get("url") or "").strip()
            if not href.startswith("http"):
                continue
            out.append({"url": href, "title": str(it.get("title") or "").strip(),
                        "snippet": str(it.get("content") or "").strip(), "src": tag})
            if len(out) >= n:
                break
    except Exception:
        _mark_dead(tag, 180)
    return out

