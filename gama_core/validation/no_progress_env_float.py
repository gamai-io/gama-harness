"""Extracted from gama_harness (_no_progress_env_float) into gama_core.validation.no_progress_env_float; live harness context resolved at call time."""


def _no_progress_env_float(harness, name, default):
    h = harness
    os = h.os
    try:
        v = float(str(os.environ.get(name, "")).strip())
        return v if 0.0 < v <= 1.0 else default
    except Exception:
        return default

