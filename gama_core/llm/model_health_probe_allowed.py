"""Extracted from gama_harness (_model_health_probe_allowed) into gama_core.llm.model_health_probe_allowed; live harness context resolved at call time."""


def _model_health_probe_allowed(harness, provider, prov):
    """Local/cheap only: tier free/local, or deepseek/deepinfra."""
    h = harness
    try:
        _tier = str((prov or {}).get("tier") or "")
        if _tier in ("free", "local"):
            return True
        return str(provider or "") in ("deepseek", "deepinfra")
    except Exception:
        return False

