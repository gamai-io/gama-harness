"""Extracted from gama_harness (_mojeek_html) into gama_core.web.mojeek_html; live harness context resolved at call time."""


def _mojeek_html(harness, q, n=8):
    """MOJEEK_HTML_V1: keyless HTML engine, marked dead when challenge page."""
    h = harness
    _clean_href = h._clean_href
    _mark_dead = h._mark_dead
    _re = h._re
    requests = h.requests
    import html as _htmlu
    out = []
    try:
        r = requests.get("https://www.mojeek.com/search", params={"q": q},
                         headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0"}, timeout=10)
        if not r.ok:
            return out
        for m in _re.finditer(r'<a[^>]+class="title"[^>]+href="([^"]+)"[^>]*>(.*?)</a>', r.text, _re.S | _re.I):
            href = _clean_href(m.group(1))
            if not href.startswith("http"):
                continue
            out.append({"url": href, "title": _htmlu.unescape(_re.sub(r"<[^>]+>", "", m.group(2))).strip(), "snippet": "", "src": "mojeek"})
            if len(out) >= n:
                break
        if not out:
            _mark_dead("mojeek", 300)
    except Exception:
        pass
    return out

