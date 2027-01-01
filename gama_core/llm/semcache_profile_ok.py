"""Extracted from gama_harness (_semcache_profile_ok) into gama_core.llm.semcache_profile_ok; live harness context resolved at call time."""


def _semcache_profile_ok(harness):
    """SEMCACHE_CODE_OFF_V1 (2026-10-22): in code profile semantic cache is pure waste —
    every bench task has a new sid (cache is sid-scoped), so HIT is not possible, and embedding
    costs ~3s per get + ~3s per put (and can hang). General profile is NOT changed.
    GAMA_SEMCACHE_CODE=1 brings it back for code too."""
    h = harness
    _external_profile = h._external_profile
    _profile = h._profile
    os = h.os
    if _external_profile():
        return False  # PUBLIC_LLM_ONLY_V1: no semantic cache answers in public/external chat
    if _profile() != "code":
        return True
    return str(os.environ.get("GAMA_SEMCACHE_CODE", "0")).strip().lower() in ("1", "true", "on", "yes")

