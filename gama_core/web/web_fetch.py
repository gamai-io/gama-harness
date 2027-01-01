"""Extracted from gama_harness (web_fetch) into gama_core.web.web_fetch; live harness context resolved at call time."""


def web_fetch(harness, url, limit=6000):
    """WEB_FETCH_V2: fetch URL -> readable text; reports a concrete error when it fails."""
    h = harness
    _crawl4ai_extract = h._crawl4ai_extract
    _crawl4ai_on = h._crawl4ai_on
    _fetch_page_text = h._fetch_page_text
    _fetch_page_text_ex = h._fetch_page_text_ex
    _ssrf_check = h._ssrf_check
    _ssrf_ok = h._ssrf_ok
    u = str(url or "").strip()
    if u and not u.startswith("http"):
        u = "https://" + u
    if not _ssrf_ok(u):
        _ok, _why, _ips = _ssrf_check(u)
        return {"ok": False, "err": "SSRF_BLOCK: %s" % (_why or "internal/local address not allowed"),
                "url": u, "text": "", "bytes": 0}
    _c4_ok = False
    if _crawl4ai_on():
        try:
            _c4_ok = bool(_ssrf_check(u)[0])
        except Exception:
            _c4_ok = False
    t = _crawl4ai_extract(u, limit) if _c4_ok else ""  # CRAWL4AI_SSRF_PRECHECK_V1
    err = ""
    if not t:
        t, err = _fetch_page_text_ex(u, limit=limit)
    if not t and not str(err or "").startswith(("SSRF_BLOCK", "PDF")):
        t = _fetch_page_text(u, limit=limit)
    if not t:
        return {"ok": False, "url": u, "text": "", "bytes": 0,
                "err": err or "fetch failed (empty content)"}
    return {"ok": True, "url": u, "text": t[:limit], "bytes": len(t)}

