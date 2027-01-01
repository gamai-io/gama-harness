"""Extracted from gama_harness (_wikipedia) into gama_core.web.wikipedia; live harness context resolved at call time."""


def _wikipedia(harness, q, n=8):
    """WIKIPEDIA_SEARCH_V1: keyless factual encyclopedia fallback."""
    h = harness
    _mark_dead = h._mark_dead
    _re = h._re
    requests = h.requests
    out = []
    try:
        r = requests.get("https://en.wikipedia.org/w/api.php",
                         params={"action": "query", "list": "search", "srsearch": q, "format": "json", "srlimit": max(1, int(n))},
                         headers={"User-Agent": "GAMACODE/1.66 (+https://gamai.io)"}, timeout=8)
        if r.status_code in (403, 429):
            _mark_dead("wikipedia", 300)
            return out
        if not r.ok:
            return out
        for it in ((r.json() or {}).get("query") or {}).get("search") or []:
            title = str(it.get("title") or "")
            if not title:
                continue
            out.append({"url": "https://en.wikipedia.org/wiki/" + _re.sub(r"\s+", "_", title),
                        "title": title,
                        "snippet": _re.sub(r"<[^>]+>", "", str(it.get("snippet") or "")),
                        "src": "wikipedia"})
    except Exception:
        pass
    return out

