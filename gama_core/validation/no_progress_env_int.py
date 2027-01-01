"""Extracted from gama_harness (_no_progress_env_int) into gama_core.validation.no_progress_env_int; live harness context resolved at call time."""


def _no_progress_env_int(harness, name, default):
    h = harness
    os = h.os
    try:
        v = int(str(os.environ.get(name, "")).strip())
        return v if v >= 2 else default
    except Exception:
        return default

