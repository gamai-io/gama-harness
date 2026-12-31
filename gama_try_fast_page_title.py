"""Extracted from gama_harness (gama_try_fast_page_title); live harness context resolved at call time."""


def try_fast_page_title(harness, text):
    """PAGE_TITLE_FAST_V1 (2026-11-27): "open <url> and tell me the title" -> fetch + <title>, without a browser.

    Before: the model opened a browser on the remote1 node (45-95 s) for a simple page title.
    """
    h = harness
    _re = h._re
    _ssrf_check = h._ssrf_check
    log = h.log
    time = h.time
    urllib = h.urllib
    try:
        t = str(text or "").strip()
        if not (8 <= len(t) <= 300):
            return None
        _mu = _re.search(r"https?://[^\s\"'<>]+", t)
        if not _mu:
            return None
        if not _re.search(r"(?i)(naslov|title|\u0161ta pi\u0161e|sta pise|sadr[z\u017e]aj|sadrzaj|procitaj|pro\u010ditaj|otvori)", t):
            return None
        if _re.search(r"(?i)(screenshot|snimak|slika|klikni|popuni|prijavi|login|forma|preuzmi|download)", t):
            return None
        if _re.search(r"(?i)(napisi|napi\u0161i|napravi|sacuvaj|sa\u010duvaj|spremi|kreiraj|upisi|upi\u0161i|"
                      r"\.py\b|\.json\b|\.txt\b|fajl|file|skript|program)", t):
            return None
        _url = _mu.group(0).rstrip(").,;")
        try:
            _ss_ok, _ss_why, _ss_ips = _ssrf_check(_url)
            if not _ss_ok:
                log("PAGE_TITLE_FAST_V1 ssrf_block %s (%s)" % (_url[:80], _ss_why))
                return None
        except Exception:
            return None
        _t0 = time.time()
        _html = ""
        _cur = _url
        for _hop in range(4):  # PAGE_TITLE_SSRF_V2: check every redirect hop
            _ok_h, _why_h, _ips_h = _ssrf_check(_cur)
            if not _ok_h:
                log("PAGE_TITLE_FAST_V1 redirect blocked %s (%s)" % (_cur[:80], _why_h))
                return None
            _req = urllib.request.Request(_cur, headers={"User-Agent": "Mozilla/5.0 (GAMA harness)"})
            class _NoRedirect(urllib.request.HTTPRedirectHandler):
                def redirect_request(self, req, fp, code, msg, headers, newurl):
                    return None
            _opener = urllib.request.build_opener(_NoRedirect)
            try:
                with _opener.open(_req, timeout=12) as _r:
                    _code = getattr(_r, "status", 200)
                    if _code in (301, 302, 303, 307, 308):
                        _loc = _r.headers.get("Location") or ""
                        if not _loc:
                            return None
                        _cur = urllib.parse.urljoin(_cur, _loc)
                        continue
                    _html = _r.read(300 * 1024).decode("utf-8", "replace")
                break
            except urllib.error.HTTPError as _he:
                if _he.code in (301, 302, 303, 307, 308):
                    _loc = _he.headers.get("Location") or ""
                    if not _loc:
                        return None
                    _cur = urllib.parse.urljoin(_cur, _loc)
                    continue
                return None
            except Exception:
                return None
        _mt = _re.search(r"(?is)<title[^>]*>(.*?)</title>", _html)
        _title = _re.sub(r"\s+", " ", _mt.group(1)).strip() if _mt else ""
        _body = _re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", _html)
        _body = _re.sub(r"(?s)<[^>]+>", " ", _body)
        _body = _re.sub(r"\s+", " ", _body).strip()[:400]
        if not _title and not _body:
            return None
        log("PAGE_TITLE_FAST_V1 %s status=%s ms=%d" % (_url, _code, int((time.time() - _t0) * 1000)))
        return {"ok": True, "engine": "web", "fastpath": "page_title", "steps": 1, "verified": True,
                "say": ("Stranica `%s` (HTTP %s):\n\n- **Naslov:** %s\n- **Tekst (početak):** %s"
                        % (_url, _code, ("**%s**" % _title) if _title else "(nema title taga)",
                           _body[:280] or "-")),
                "trajectory": [{"tool": "web_fetch", "args": {"url": _url}, "ok": True}]}
    except Exception as _pt:
        log("PAGE_TITLE_FAST_V1 greska: %s" % str(_pt)[:120])
    return None


