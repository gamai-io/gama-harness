"""Extracted from gama_harness (_ms_recall_answer) into gama_core.memory.ms_recall_answer; live harness context resolved at call time."""


def _ms_recall_answer(harness, text, sid=""):
    """MEMORY_SERVICE_RECALL_V1: relevantan odgovor iz jedne tabele (scope+relevance+supersede+PII)."""
    _h = harness
    _re = _h._re
    try:
        import gama_memory_service as _MSr
        _q = str(text or "")
        _allow_pii = bool(_re.search(
            r"(?i)(email|e-?mail|mejl|telefon|tel\b|adresa|kontakt|kupac|klijent|ko je|kako se zove)", _q))
        hits = _MSr.recall(_q, sid=sid, k=5, allow_pii=_allow_pii)
        hits = [h for h in hits if h.get("type") in ("fact", "preference", "entity")][:4]
        if not hits:
            return None
        if len(hits) == 1:
            say = "Iz memorije: **%s**" % str(hits[0]["value"])[:400]
        else:
            say = "Iz memorije:\n" + "\n".join("- " + str(h["value"])[:400] for h in hits[:4])
        return {"ok": True, "verified": True, "engine": "memory", "steps": 1, "say": say,
                "trajectory": [{"tool": "memory_service", "args": {"q": _q[:80]}, "ok": True}],
                "shortcircuit": "recall_ms",
                "memory_sources": [{"id": h.get("id"), "scope": h.get("scope"),
                                    "source_ref": h.get("source_ref"), "score": h.get("score")}
                                   for h in hits]}
    except Exception:
        return None

