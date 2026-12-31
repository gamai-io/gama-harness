"""Extracted from gama_harness (gama_fetch_pdf_text); live harness context resolved at call time."""


def fetch_pdf_text(harness, url, limit=6000):
    """WEB_PDF_V1: pinned fetch (bounded) + redirect SSRF checks + text extraction."""
    h = harness
    _pdf_bytes_to_text = h._pdf_bytes_to_text
    _read_limited_bytes = h._read_limited_bytes
    _ssrf_check = h._ssrf_check
    _ssrf_pinned_get = h._ssrf_pinned_get
    os = h.os
    requests = h.requests
    u = str(url or "").strip()
    if u and not u.startswith("http"):
        u = "https://" + u
    if requests is None or not u.startswith("http"):
        return ""
    from urllib.parse import urljoin
    try:
        _pdf_max = int(os.environ.get("GAMA_WEB_PDF_MAX_BYTES", str(8 * 1024 * 1024)) or 8 * 1024 * 1024)
    except Exception:
        _pdf_max = 8 * 1024 * 1024
    cur = u
    for _hop in range(6):
        _ok, _why, _ips = _ssrf_check(cur)
        if not _ok:
            return ""
        try:
            r = _ssrf_pinned_get(cur, _ips, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"},
                                 timeout=float(os.environ.get("GAMA_WEB_FETCH_TIMEOUT", "8")),
                                 allow_redirects=False, stream=True)
        except Exception:
            return ""
        if r.status_code in (301, 302, 303, 307, 308):
            _loc = r.headers.get("Location") or r.headers.get("location") or ""
            try: r.close()
            except Exception: pass
            if not _loc:
                return ""
            cur = urljoin(cur, _loc)
            continue
        if r.status_code >= 300:
            try: r.close()
            except Exception: pass
            return ""
        _ct = (r.headers.get("content-type") or "").lower()
        _raw, _trunc = _read_limited_bytes(r, _pdf_max)
        try: r.close()
        except Exception: pass
        if _trunc or not _raw:
            return ""
        if _raw[:4] != b"%PDF" and "pdf" not in _ct and not cur.lower().split("?", 1)[0].endswith(".pdf"):
            return ""
        return _pdf_bytes_to_text(_raw, limit=limit)
    return ""


