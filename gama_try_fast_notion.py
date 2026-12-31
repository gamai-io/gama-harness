"""Extracted from gama_harness (gama_try_fast_notion); live harness context resolved at call time."""


def try_fast_notion(harness, text):
    """NOTION_FP_V1 (2026-11-23): 'pretraži/pročitaj Notion ...' -> direct gama-notion (no web search)."""
    h = harness
    _re = h._re
    os = h.os
    try:
        t = str(text or "")
        tl = t.lower()
        if "notion" not in tl or len(t) > 400:
            return None
        import subprocess as _spn
        _bin = "/usr/local/bin/gama-notion"
        if _re.search(r"(?i)\b(pretra|search|nadji|nađi|traži)", tl):
            _q = _re.sub(r"(?i).*?notion\s*(?:za|o|po)?\s*", "", t).strip(" ?.:") or "GAMA"
            _q = _re.sub(r"(?i)\s+i\s+(reci|navedi|pokazi|pokaži|izlistaj|lista|vrati).*$", "", _q).strip(" ?.:,") or "GAMA"
            _pr = _spn.run([_bin, "search", _q, "5"], capture_output=True, text=True, timeout=40)
            _out = ((_pr.stdout or "") + ("\n" + _pr.stderr if _pr.stderr else "")).strip()
            if not _out:
                return None
            return {"ok": True, "say": "Notion — rezultati za \"%s\":\n%s" % (_q, _out[:2500]),
                    "verified": True, "engine": "notion", "fastpath": "notion_search",
                    "trajectory": [{"tool": "notion_search", "args": {"q": _q}, "ok": True}]}
        if _re.search(r"(?i)\b(procitaj|pročitaj|read|sadrzaj|sadržaj)", tl):
            _m = _re.search(r"([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}|[0-9a-f]{32})", tl)
            _pid = _m.group(1) if _m else os.environ.get("NOTION_HUB_PAGE_ID", "41d9b192-07b6-8104-81b1-e11f0dd4ea6a")
            _pr = _spn.run([_bin, "read", _pid], capture_output=True, text=True, timeout=40)
            _out = ((_pr.stdout or "") + ("\n" + _pr.stderr if _pr.stderr else "")).strip()
            if not _out:
                return None
            return {"ok": True, "say": "Notion stranica %s:\n%s" % (_pid, _out[:4000]),
                    "verified": True, "engine": "notion", "fastpath": "notion_read",
                    "trajectory": [{"tool": "notion_read", "args": {"id": _pid}, "ok": True}]}
        if _re.search(r"(?i)\b(dodaj|append|upisi|upiši|dopisi)", tl):
            _txt = _re.sub(r"(?i)^.*?(?:dodaj|append|upisi|upiši|dopisi)\s*(?:u\s*notion)?\s*[:\-]?\s*", "", t).strip()
            if len(_txt) < 4:
                return None
            _pid = os.environ.get("NOTION_HUB_PAGE_ID", "41d9b192-07b6-8104-81b1-e11f0dd4ea6a")
            _pr = _spn.run([_bin, "append", _pid, _txt[:1500]], capture_output=True, text=True, timeout=40)
            _ok = _pr.returncode == 0
            return {"ok": _ok, "say": ("Dodano u Notion hub: %s" % _txt[:160]) if _ok else ("Notion append greska: %s" % (_pr.stderr or _pr.stdout)[:160]),
                    "verified": _ok, "engine": "notion", "fastpath": "notion_append",
                    "trajectory": [{"tool": "notion_append", "args": {"text": _txt[:60]}, "ok": _ok}]}
    except Exception:
        return None
    return None


