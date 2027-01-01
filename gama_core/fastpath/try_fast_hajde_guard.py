"""Extracted from gama_harness (try_fast_hajde_guard) into gama_core.fastpath.try_fast_hajde_guard; live harness context resolved at call time."""


def try_fast_hajde_guard(harness, text, sid=None):
    """HAJDE_CLARIFY_V1: 'hajde'/'kreni' with no history -> ask what, don't scan the system."""
    h = harness
    _HAJDE_RE = h._HAJDE_RE
    _prior_task_exists = h._prior_task_exists
    try:
        if not _HAJDE_RE.match(str(text or "")):
            return None
    except Exception:
        return None
    if _prior_task_exists(sid):
        return None
    return {"ok": True, "say": "Šta da uradim? Daj konkretan zadatak (npr. 'provjeri disk', "
                              "'gama who', 'pročitaj /etc/hostname').",
            "engine": "clarify", "fastpath": "hajde_clarify", "steps": 0, "trajectory": []}

