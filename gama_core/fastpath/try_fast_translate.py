"""Extracted from gama_harness (gama_try_fast_translate); live harness context resolved at call time."""


def try_fast_translate(harness, text):
    """ROUT-08 (2026-10-21): 'prevedi/translate' -> translate engine (MCP gama_translate backend)."""
    h = harness
    MCP_NAMES = h.MCP_NAMES
    _TR_LANG = h._TR_LANG
    _TR_LANG_RE = h._TR_LANG_RE
    _fastpath_off = h._fastpath_off
    _folda = h._folda
    _re = h._re
    llm_chat = h.llm_chat
    log = h.log
    mcp_call = h.mcp_call
    requests = h.requests
    if _fastpath_off():
        return None
    try:
        t = str(text or "").strip()
        if not t or len(t) > 6000:
            return None
        tf = _folda(t.lower())
        if not _re.search(r"\b(prevedi|prevesti|translate)\b", tf):
            return None
        _m = _TR_LANG_RE.search(tf)
        if not _m:
            return None
        src = _re.sub(r"^\s*(?:prevedi|prevesti|translate)\b\s*[:\-]?\s*", "", t, flags=_re.I)
        sf = _folda(src.lower())
        _m2 = _TR_LANG_RE.search(sf)
        if not _m2:
            return None
        _lang = _TR_LANG.get(_m2.group(1))
        if not _lang:
            return None
        _before = src[:max(0, _m2.start())].strip(" :,-")
        _after = src[_m2.end():].strip(" :,-")
        src = (_before or _after).strip().strip('"\'„“”')
        if not src:
            return None
        try:
            if "gama_translate" in MCP_NAMES:
                _r = mcp_call("gama_translate", {"text": src, "to": _lang})
                if isinstance(_r, dict) and _r.get("ok"):
                    _pv = _r.get("prevod") or _r.get("text")
                    if not _pv and isinstance(_r.get("result"), dict):
                        _pv = _r["result"].get("prevod") or _r["result"].get("text")
                    if _pv:
                        return {"ok": True, "say": str(_pv).strip(), "engine": "translate",
                                "via": "mcp:gama_translate", "to": _lang}
        except Exception:
            pass
        # 2) same backend as MCP gama_translate (gamai /prog/translate)
        try:
            _rr = requests.post("https://gamai.io/prog/translate", data={"text": src, "to": _lang}, timeout=15)
            _jj = _rr.json() or {}
            if _jj.get("ok") and _jj.get("prevod"):
                return {"ok": True, "say": str(_jj["prevod"]).strip(), "engine": "translate",
                        "via": "gamai:/prog/translate", "to": _lang}
        except Exception:
            pass
        # 3) LLM fallback (strogi prevodilacki prompt)
        try:
            _lc = llm_chat([{"role": "system", "content": "Ti si precizan prevodilac. Vrati SAMO prijevod, bez objasnjenja i bez navodnika. Ciljni jezik: %s." % _lang},
                            {"role": "user", "content": src}], timeout=30)
            if _lc.get("ok"):
                _say = ((_lc.get("message") or {}).get("content") or "").strip()
                if _say:
                    return {"ok": True, "say": _say, "engine": "translate", "via": "llm", "to": _lang}
        except Exception:
            pass
    except Exception as _e:
        log("try_fast_translate greska: %s" % str(_e)[:120])
    return None


