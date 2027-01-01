"""Extracted from gama_harness (gama_fetch_page_text_ex); live harness context resolved at call time."""


def fetch_page_text_ex(harness, url, limit=3500):
    """WEB_FETCH_V2: follow redirects (re-validating SSRF per hop), accept HTML/text/JSON/PDF, report errors."""
    h = harness
    _decode_body = h._decode_body
    _html_to_text = h._html_to_text
    _pdf_bytes_to_text = h._pdf_bytes_to_text
    _read_limited_bytes = h._read_limited_bytes
    _ssrf_check = h._ssrf_check
    _ssrf_pinned_get = h._ssrf_pinned_get
    os = h.os
    requests = h.requests
    if requests is None:
        return "", "requests is not installed"
    from urllib.parse import urljoin
    cur = str(url or "").strip()
    if cur and not cur.startswith("http"):
        cur = "https://" + cur
    _hdr = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36",
            "Accept": "text/html,application/xhtml+xml,text/plain,application/json,application/pdf;q=0.9,*/*;q=0.5",
            "Accept-Language": "en-US,en;q=0.8,bs;q=0.7"}
    last_err = ""
    for _hop in range(6):
        _ok, _why, _ips = _ssrf_check(cur)
        if not _ok:
            return "", "SSRF_BLOCK: %s (%s)" % (_why, cur[:120])
        try:
            try:
                r = _ssrf_pinned_get(cur, _ips, headers=_hdr, stream=True,
                                     timeout=float(os.environ.get("GAMA_WEB_FETCH_TIMEOUT", "15")),
                                     allow_redirects=False)
            except Exception as _pin_e:
                # SSRF_NO_UNPINNED_FALLBACK_V1: never silently bypass DNS pinning
                return "", "pinned fetch failed: %s" % str(_pin_e)[:120]
        except Exception as e:
            last_err = "fetch error: %s" % str(e)[:180]
            break
        if r.status_code in (301, 302, 303, 307, 308):
            _loc = r.headers.get("Location") or r.headers.get("location") or ""
            try: r.close()
            except Exception: pass
            if not _loc:
                return "", "HTTP %s without Location" % r.status_code
            cur = urljoin(cur, _loc)
            continue
        if r.status_code >= 400:
            try: r.close()
            except Exception: pass
            return "", "HTTP %s" % r.status_code
        _ct = (r.headers.get("content-type") or "").lower()
        _pdf_hint = ("pdf" in _ct) or cur.lower().split("?", 1)[0].endswith(".pdf")
        try:
            _pdf_max = int(os.environ.get("GAMA_WEB_PDF_MAX_BYTES", str(8 * 1024 * 1024)) or 8 * 1024 * 1024)
        except Exception:
            _pdf_max = 8 * 1024 * 1024
        _max_read = _pdf_max if _pdf_hint else 600 * 1024
        _raw, _trunc = _read_limited_bytes(r, _max_read)
        try: r.close()
        except Exception: pass
        if _raw.startswith(b"%PDF") or _pdf_hint:
            if not _trunc:
                _ptxt = _pdf_bytes_to_text(_raw, limit=limit)
                if _ptxt:
                    return _ptxt, ""
                return "", "PDF text extraction failed"
            return "", "PDF truncated (max %d bytes)" % _max_read
        _body = _decode_body(_raw, _ct, truncated=_trunc)
        if ("text/html" in _ct) or ("<html" in _body[:600].lower()) or ("<article" in _body[:600].lower()) or ("<main" in _body[:600].lower()):
            txt = _html_to_text(_body)
        else:
            txt = _body.strip()
        if len(txt) < 40:
            return "", "page text too short (%d chars)" % len(txt)
        return txt[:limit], ""
    return "", last_err or "too many redirects"


