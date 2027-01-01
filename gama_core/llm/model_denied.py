"""Extracted from gama_harness (_model_denied) into gama_core.llm.model_denied; live harness context resolved at call time."""


def _model_denied(harness, m):
    h = harness
    _MODEL_DENY_DEFAULT = h._MODEL_DENY_DEFAULT
    os = h.os
    try:
        env = str(os.environ.get("GAMA_MODEL_DENY", _MODEL_DENY_DEFAULT) or "")
        deny = {x.strip().lower() for x in env.split(",") if x.strip()}
        return str(m or "").strip().lower() in deny
    except Exception:
        return False

