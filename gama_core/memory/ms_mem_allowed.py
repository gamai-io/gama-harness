"""Extracted from gama_harness (_ms_mem_allowed) into gama_core.memory.ms_mem_allowed; live harness context resolved at call time."""


def _ms_mem_allowed(harness, text, sid=""):
    """MEMORY_SCOPE_GATE_V1: memory does not enter general/compare/research prompts without a signal."""
    h = harness
    _intent_get = h._intent_get
    _re = h._re
    try:
        _p = _intent_get(sid)
        _kind = (_p or {}).get("kind")
        _q = str(text or "")
        _explicit = bool(_re.search(
            r"(?i)(memorij|zapamti|zapisano|sjeti|sje[cć]a|sjecanj|prethodn|ranije|pro[sš]li put|"
            r"nastavi|kako se zove|koji je kod|koja je sifra|koja je adresa|ko je|kupac|klijent|pdv|ponud|faktur)", _q))
        if _explicit:
            return True
        if _kind in ("question", "compare", "research"):
            return False
        return True
    except Exception:
        return True

