"""Extracted from gama_harness (_clean_href) into gama_core.web.clean_href; live harness context resolved at call time."""


def _clean_href(harness, href):
    """WEB_LINK_DECODE_V1: html-unescape + decode Bing /ck/a?u=a1<base64url> + DDG uddg."""
    h = harness
    import base64 as _b64u, html as _htmlu
    from urllib.parse import urlparse as _up, parse_qs as _pq, unquote as _unq
    u = _htmlu.unescape(str(href or "").strip())
    if u.startswith("//"):
        u = "https:" + u
    try:
        p = _up(u)
        if "bing.com" in (p.netloc or "") and ("/ck/a" in (p.path or "") or "u=a1" in (p.query or "")):
            qs = _pq(p.query)
            raw = str((qs.get("u") or [""])[0])
            if raw.startswith("a1"):
                raw = raw[2:]
            if raw:
                u = _b64u.urlsafe_b64decode(raw + "=" * (-len(raw) % 4)).decode("utf-8", "replace")
        elif "uddg=" in (p.query or ""):
            qs = _pq(p.query)
            u = _unq(str((qs.get("uddg") or [""])[0]))
    except Exception:
        pass
    return _htmlu.unescape(u).strip()

