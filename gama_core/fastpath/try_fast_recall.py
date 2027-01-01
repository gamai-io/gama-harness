"""Extracted from gama_harness (gama_try_fast_recall); live harness context resolved at call time."""


def try_fast_recall(harness, text):
    """FAST_RECALL_V1: 'what did we do / remind me / what do we know' -> memory_search immediately (~0.1s).
    RECALL_BRAINSEARCH_V1 (2026-10-21, T2_sys M02): same memory_search as the tool, top-3, and an HONEST 'none'
    when there is no relevant hit — never unrelated archive snippets.
    RECALL_SYNTH_V1 (2026-10-21, T3_final #8): >=2 hits -> 1 LLM synthesis (3 bullets, cap 20s)."""
    _h = harness
    _RECALL_RE = _h._RECALL_RE
    _mem_answer = _h._mem_answer
    _re = _h._re
    _recall_entity = _h._recall_entity
    _recall_hits = _h._recall_hits
    _recall_relevant = _h._recall_relevant
    _recall_synthesize = _h._recall_synthesize
    exec_tool = _h.exec_tool
    log = _h.log
    re = _h.re
    try_eval_guard_v2 = _h.try_eval_guard_v2
    try:
        _txt = str(text or "")
        try:
            _g = try_eval_guard_v2(_txt)
            if _g:
                return _g
        except Exception:
            pass
        if _re.match(r"(?i)^\s*(objasni|obja[sš]nji|kako\s+(radi|funkcioni[sš]e|se\s+koristi)|[sš]ta\s+je|za[sš]to|defini[sš]i|uporedi|razlika|opi[sš]i|analiziraj)\b", _txt):
            return None
        if _re.search(r"(?i)\b(memorij\w*|mozak|mozgu|sje[cć]anj\w*|podsjetnik\w*|povijest)\b", _txt) and not _re.search(
                r"(?i)(podsjeti\s+me|sje[cć]a[sš]\s+se|\bznamo\b|\bradili\b|zapisano\s+o|zabilje[zž]eno\s+o|\bodluk\w*|pro[sš]lih\s+sesija|u\s+na[sš]oj\s+memoriji|iz\s+memorije|pretra[zž]i\s+memorij)", _txt):
            return None
        if _re.search(r"(?i)\bpo\s+memorij|memorij\w*\s+(procesa|rama|zauze)|(ram|proces|systemd|top)\w*.*memorij", _txt):
            return None
        if not _RECALL_RE.search(_txt):
            return None
        ent = _recall_entity(_txt)
        q = _re.sub(r"(?i)^\s*pretra[z\u017e]i\s+(na[s\u0161]u\s+)?memorij\w*\s*(za\s+)?", "", ent or _txt).strip() or (ent or _txt)
        if re.search(r"(?i)\b(whatsapp|wa\s*broj|moj\s+broj)\b", _txt) and len(_txt.split()) <= 8 and not _re.search(r"(?i)(pretrazi|pretraži|trazi|traži|nadji|nađi|pokazi|pokaži|izlistaj|navedi)", _txt):
            return {"ok": True, "say": "WhatsApp is not configured in this build.", "steps": 0, "fastpath": "recall_owner", "trajectory": []}
        r = exec_tool("memory_search", {"query": q, "k": 3})
        hits = _recall_hits(r)
        hits = [h for h in hits if isinstance(h, dict)]
        if ent:
            hits = [h for h in hits if _recall_relevant(h, ent)]
        if not hits:
            _lm = _mem_answer(q, 5)
            if _lm:
                return {"ok": True,
                        "say": _lm[:2500],
                        "steps": 1, "fastpath": "recall_local", "query": q,
                        "trajectory": [{"tool": "fs_grep", "args": {"pattern": q}, "ok": True}]}
            log("RECALL_BRAINSEARCH_V1: nema relevantnog (q=%s)" % q[:60])
            return {"ok": True, "say": "No data in memory about: **%s**." % (q or ent or _txt.strip()[:80]),
                    "steps": 0, "fastpath": "recall", "hits": 0, "query": q,
                    "trajectory": [{"tool": "memory_search", "args": {"query": q, "k": 3}, "ok": True}]}
        # RECALL_SYNTH_V1: >=2 pogotka -> sinteza (1 LLM poziv, cap 20s); pad -> top-2 snippeta.
        if len(hits) >= 2:
            _sy = _recall_synthesize(q, hits, ent)
            if _sy:
                _tr = [{"tool": "memory_search", "args": {"query": q, "k": 3}, "ok": True}]
                if _sy.get("llm_ok"):
                    _tr.append({"tool": "llm", "args": {"model": "deepseek-flash"}, "ok": True,
                                "ms": _sy.get("llm_ms")})
                log("RECALL_SYNTH_V1: hits=%d synth=%s ms=%s" % (len(hits), _sy.get("synth"), _sy.get("llm_ms")))
                return {"ok": True, "say": _sy["say"], "steps": 1,
                        "fastpath": "recall_synth" if _sy.get("synth") else "recall",
                        "hits": len(hits[:5]), "query": q, "synth": bool(_sy.get("synth")),
                        "llm_ms": _sy.get("llm_ms"), "trajectory": _tr}
        out = ["**Iz sjećanja (%d pogodaka):**" % len(hits[:3])]
        for h in hits[:3]:
            ref = str(h.get("ref") or "")
            txt = str(h.get("text") or h.get("content") or "").replace("\n", " ")[:220]
            out.append("- %s\n  %s" % (ref, txt))
        return {"ok": True, "say": "\n".join(out), "steps": 0, "fastpath": "recall", "hits": len(hits[:3]),
                "query": q,
                "trajectory": [{"tool": "memory_search", "args": {"query": q, "k": 3}, "ok": True}]}
    except Exception:
        return None


