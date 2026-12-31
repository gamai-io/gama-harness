"""Extracted from gama_harness (gama_ddg_html); live harness context resolved at call time."""


def ddg_html(harness, q, n=8):
    """DDG_HTML_V2: html + lite endpoints, detects 202 challenge and marks dead briefly."""
    h = harness
    _clean_href = h._clean_href
    _mark_dead = h._mark_dead
    _re = h._re
    requests = h.requests
    import html as _htmlu
    out = []
    ua = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36",
          "Content-Type": "application/x-www-form-urlencoded"}
    try:
        r = requests.post("https://html.duckduckgo.com/html/", data={"q": q}, headers=ua, timeout=10)
        if r.status_code == 202 or not r.ok:
            _mark_dead("ddg", 120)
        elif r.ok:
            for m in _re.finditer(r'class="result__a"[^>]*href="([^"]+)"[^>]*>(.*?)</a>', r.text, _re.S | _re.I):
                href = _clean_href(m.group(1))
                title = _htmlu.unescape(_re.sub(r"<[^>]+>", "", m.group(2))).strip()
                if not href.startswith("http") or "duckduckgo.com/y.js" in href:
                    continue
                out.append({"url": href, "title": title, "snippet": "", "src": "ddg"})
                if len(out) >= n:
                    break
            snips = [_htmlu.unescape(_re.sub(r"<[^>]+>", "", x)).strip()
                     for x in _re.findall(r'class="result__snippet"[^>]*>(.*?)</a>', r.text, _re.S | _re.I)]
            for k, it in enumerate(out):
                if k < len(snips):
                    it["snippet"] = snips[k]
    except Exception:
        _mark_dead("ddg", 120)
    if out:
        return out
    try:
        r = requests.post("https://lite.duckduckgo.com/lite/", data={"q": q}, headers=ua, timeout=10)
        if r.status_code == 202 or not r.ok:
            return out
        for m in _re.finditer(r'class="result-link"[^>]*href="([^"]+)"[^>]*>(.*?)</a>', r.text, _re.S | _re.I):
            href = _clean_href(m.group(1))
            title = _htmlu.unescape(_re.sub(r"<[^>]+>", "", m.group(2))).strip()
            if not href.startswith("http"):
                continue
            out.append({"url": href, "title": title, "snippet": "", "src": "ddg-lite"})
            if len(out) >= n:
                break
        snips = [_htmlu.unescape(_re.sub(r"<[^>]+>", "", x)).strip()
                 for x in _re.findall(r'class="result-snippet"[^>]*>(.*?)</td>', r.text, _re.S | _re.I)]
        for k, it in enumerate(out):
            if k < len(snips):
                it["snippet"] = snips[k]
    except Exception:
        pass
    return out


