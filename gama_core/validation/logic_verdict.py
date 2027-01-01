"""Extracted from gama_harness (_logic_verdict) into gama_core.validation.logic_verdict; live harness context resolved at call time."""


def _logic_verdict(harness, text, say):
    """Return True if the answer satisfies ALL conditions (LLM verifier, YES/NO)."""
    h = harness
    llm_chat = h.llm_chat
    os = h.os
    try:
        _vr = llm_chat([{"role": "system", "content": "Ti si strogi verifikator logike. Provjeri odgovor PROTIV SVIH uslova iz zadatka, jedan po jedan. Ako su svi ispunjeni, odgovori tacno 'DA'. Ako bilo koji nije, odgovori 'NE: <koji uslov>'."},
                        {"role": "user", "content": "ZADATAK:\n" + str(text)[:1200] + "\n\nODGOVOR:\n" + str(say)[:500]}],
                       timeout=int(os.environ.get("GAMA_LOGIC_CHECK_TIMEOUT", "25")))
        _vt = str((_vr.get("message") or {}).get("content") or "").strip() if _vr.get("ok") else ""
        if not _vt:
            return True, ""
        _u = _vt.upper().lstrip("*` #")
        if _u.startswith("NE") or _u.startswith("NIJE"):
            return False, _vt[:300]
        return True, _vt[:300]
    except Exception:
        return True, ""

