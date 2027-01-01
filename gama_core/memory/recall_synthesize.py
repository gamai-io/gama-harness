"""Extracted from gama_harness (gama_recall_synthesize); live harness context resolved at call time."""


def recall_synthesize(harness, q, hits, ent=None):
    """RECALL_SYNTH_V1 (2026-10-21, T3_final #8): >=2 hits -> 1 LLM call (LiteLLM deepseek), cap 20s.
    LLM failure -> top-2 snippets with source; never fabrication."""
    _h = harness
    _nt_llm = _h._nt_llm
    _re = _h._re
    _recall_snippets = _h._recall_snippets
    log = _h.log
    time = _h.time
    _sn = []
    for h in hits[:5]:
        _ref = str(h.get("ref") or "?")
        _tx = str(h.get("text") or h.get("content") or "").replace("\n", " ").strip()[:400]
        if _tx:
            _sn.append("[%s] %s" % (_ref, _tx))
    if not _sn:
        return None
    _prompt = (
        "Sažmi u TAČNO 3 bulleta šta znamo o: %s\n"
        "PRAVILA: koristi SAMO podatke iz odlomaka ispod; ne izmišljaj brojeve, imena ni datume; "
        "ako odlomci ne daju dovoljno za odgovor, vrati TAČNO: NEMA PODATKA\n\n"
        "ODLOMCI:\n%s" % (ent or q, "\n".join(_sn))
    )
    _t0 = time.time()
    try:
        _r = _nt_llm(_prompt, timeout=20.0, max_tokens=380, temperature=0.1)
    except Exception as _e:
        _r = {"ok": False, "err": str(_e)[:150]}
    _ms = int((time.time() - _t0) * 1000)
    _t = str((_r or {}).get("text") or "").strip() if (_r or {}).get("ok") else ""
    if not _t:
        log("RECALL_SYNTH_V1: LLM pao (%s) -> top-2 snippeta" % str((_r or {}).get("err") or "")[:120])
        _fb = _recall_snippets(hits, 2)
        if not _fb:
            return None
        return {"ok": True, "say": "**Iz sjećanja (bez sinteze):**\n%s" % _fb,
                "synth": False, "llm_ms": _ms, "llm_ok": False}
    if "NEMA PODATKA" in _t.upper():
        return {"ok": True, "say": "NO DATA — memory has insufficient information about: **%s**." % (ent or q[:80]),
                "synth": True, "llm_ms": _ms, "llm_ok": True}
    _lines = [x.strip(" \t•*") for x in _t.splitlines() if x.strip()]
    _bul = [x for x in _lines if x.startswith("- ")]
    if not _bul:
        # model returned prose -> take up to 3 sentences and convert to bullets
        _sent = [s.strip() for s in _re.split(r"(?<=[.!?])\s+", " ".join(_lines)) if s.strip()]
        _bul = ["- " + s for s in _sent[:3]]
    else:
        _bul = _bul[:3]
    if not _bul:
        _fb = _recall_snippets(hits, 2)
        return {"ok": True, "say": "**Iz sjećanja (bez sinteze):**\n%s" % _fb,
                "synth": False, "llm_ms": _ms, "llm_ok": True} if _fb else None
    _refs = []
    for h in hits[:5]:
        _rf = str(h.get("ref") or "").strip()
        if _rf and _rf not in ("memory_search", "?") and _rf not in _refs:
            _refs.append(_rf)
    _refs_txt = ("\n_Izvori: %s_" % ", ".join(_refs[:3])) if _refs else ""
    return {"ok": True, "say": "**Šta znamo o %s:**\n%s%s" % (ent or q[:60], "\n".join(_bul), _refs_txt),
            "synth": True, "llm_ms": _ms, "llm_ok": True}


