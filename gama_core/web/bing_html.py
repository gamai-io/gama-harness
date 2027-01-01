"""Extracted from gama_harness (_bing_html) into gama_core.web.bing_html; live harness context resolved at call time."""


def _bing_html(harness, q, n=8):
    """BING_HTML_V2: decode /ck/a redirects, unescape entities, filter spam."""
    h = harness
    _clean_href = h._clean_href
    _query_terms = h._query_terms
    _re = h._re
    _relevant = h._relevant
    requests = h.requests
    out = []
    try:
        r = requests.get("https://www.bing.com/search", params={"q": q},
                         headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36",
                                  "Accept-Language": "en-US,en;q=0.8,bs;q=0.7"}, timeout=10)
        if not r.ok:
            return out
        import html as _htmlu
        blocks = _re.findall(r'<li class="b_algo".*?</li>', r.text, _re.S | _re.I)
        terms = _query_terms(q)
        for b in blocks:
            m = _re.search(r'<h2[^>]*>\s*<a[^>]+href="([^"]+)"[^>]*>(.*?)</a>', b, _re.S | _re.I)
            if not m:
                continue
            href = _clean_href(m.group(1))
            if not href.startswith("http") or "bing.com" in href or "go.microsoft.com" in href:
                continue
            title = _htmlu.unescape(_re.sub(r"<[^>]+>", "", m.group(2))).strip()
            sn = _re.search(r'<p[^>]*>(.*?)</p>', b, _re.S | _re.I)
            snippet = _htmlu.unescape(_re.sub(r"<[^>]+>", "", sn.group(1))).strip() if sn else ""
            it = {"url": href, "title": title, "snippet": snippet, "src": "bing"}
            if not _relevant(it, terms):
                continue
            out.append(it)
            if len(out) >= n:
                break
    except Exception:
        pass
    return out

