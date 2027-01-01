"""Extracted from gama_harness (try_fast_resume_guard) into gama_core.fastpath.try_fast_resume_guard; live harness context resolved at call time."""


def try_fast_resume_guard(harness, text, sid=None):
    """RESUME_NONE_V1: 'continue' with no previous task -> say so clearly, don't make things up."""
    h = harness
    _RESUME_RE = h._RESUME_RE
    _prior_task_exists = h._prior_task_exists
    try:
        if not _RESUME_RE.match(str(text or "")):
            return None
    except Exception:
        return None
    if _prior_task_exists(sid):
        return None
    return {"ok": True, "say": "No previous task in this session — cannot continue."
                              "Reci šta da uradim.",
            "engine": "clarify", "fastpath": "resume_none", "steps": 0, "trajectory": []}

