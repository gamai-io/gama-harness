"""Extracted from gama_harness (_free_model_id) into gama_core.llm.free_model_id; live harness context resolved at call time."""


def _free_model_id(harness, mid):
    """Return the canonical (bare) free model id or None. Accepts prefixes
    'openrouter/' and 'openrouter_free/'."""
    h = harness
    _free_models = h._free_models
    m = str(mid or "").strip()
    if not m:
        return None
    free = _free_models()
    cands = []
    ml = m.lower()
    for pfx in ("openrouter_free/", "openrouter/"):
        if ml.startswith(pfx):
            cands.append(m[len(pfx):])
    cands.append(m)
    for c in cands:
        if c.lower() in free:
            return c
    for c in cands:
        if c.lower().endswith(":free") or c.lower().endswith("/free"):
            return c
    return None

