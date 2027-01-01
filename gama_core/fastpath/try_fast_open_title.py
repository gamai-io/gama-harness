"""Extracted from gama_harness (try_fast_open_title) into gama_core.fastpath.try_fast_open_title; live harness context resolved at call time."""


def try_fast_open_title(harness, text):
    """OPEN_TITLE_V1: 'open <url> and tell me the title' — cdp open + title, without LLM (~1s)."""
    h = harness
    _folda = h._folda
    _re = h._re
    sys = h.sys
    try:
        _u = _re.search(r'https?://[^\s,;]+', str(text or ""))
        if not _u:
            return None
        _t = _folda(str(text or "").lower())
        if not (_re.search(r'\b(naslov|title)\b', _t) and _re.search(r'\b(otvori|open)\b', _t)):
            return None
        import subprocess as _sp, json as _js
        _pr = _sp.run([sys.executable, "workspace/shared/gama_cdp.py",
                       _js.dumps({"action": "open", "url": _u.group(0)}, ensure_ascii=False)],
                      capture_output=True, text=True, timeout=60)
        _d = _js.loads((_pr.stdout or "").strip() or "{}")
        if _d.get("ok"):
            return {"ok": True, "say": "**Naslov: %s**\n\n%s" % (_d.get("title") or "?", _d.get("url") or ""),
                    "steps": 0, "fastpath": "open_title",
                    "evidence_sources": [_js.dumps(_d, ensure_ascii=False)]}
    except Exception:
        return None
    return None

