"""Extracted from gama_harness (_models_map_target) into gama_core.llm.models_map_target; live harness context resolved at call time."""


def _models_map_target(harness, mid):
    """MODEL_OVERRIDE_MAP_V2: 'provider/model' -> actual endpoint/model from opencode config.
    Returns dict {base,key,model,provider,requested} or None."""
    h = harness
    resolve_model = h.resolve_model
    try:
        m = str(mid or "").strip()
        if not m or "/" not in m:
            return None
        rm = resolve_model(m)
        if not rm:
            return None
        return {"base": str(rm[0]), "key": rm[1], "model": str(rm[2]),
                "provider": m.split("/", 1)[0], "requested": m}
    except Exception:
        return None

