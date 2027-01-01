"""Extracted from gama_harness (_fetch_page_text) into gama_core.web.fetch_page_text; live harness context resolved at call time."""


def _fetch_page_text(harness, url, limit=3500):
    """WEB_FETCH_V1 compat wrapper around _fetch_page_text_ex."""
    h = harness
    _crawl4ai_extract = h._crawl4ai_extract
    _fetch_page_text_ex = h._fetch_page_text_ex
    os = h.os
    requests = h.requests
    txt, _err = _fetch_page_text_ex(url, limit=limit)
    if txt:
        return txt
    if str(_err or "").startswith("SSRF_BLOCK"):  # CRAWL4AI_SSRF_FALLBACK_V1
        return ""
    try:
        _c4 = _crawl4ai_extract(url, limit)
        if _c4:
            return _c4
        if str(os.environ.get("GAMA_WEB_JINA_ALLOW", "0")).lower() in ("1", "true", "yes", "on") and requests is not None:
            r2 = requests.get("https://r.jina.ai/" + str(url),
                              headers={"User-Agent": "Mozilla/5.0", "Accept": "text/plain"}, timeout=12)
            if r2.ok and r2.text and len(r2.text) > 80:
                return r2.text[:limit]
    except Exception:
        pass
    return ""

