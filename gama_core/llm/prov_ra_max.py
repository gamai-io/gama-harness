"""Extracted from gama_harness (_prov_ra_max) into gama_core.llm.prov_ra_max; live harness context resolved at call time."""


def _prov_ra_max(harness):
    h = harness
    _PROV_RETRY_AFTER_MAX = h._PROV_RETRY_AFTER_MAX
    os = h.os
    try:
        _v = os.environ.get("GAMA_RETRY_AFTER_MAX")
        if _v is None or str(_v).strip() == "":
            _v = os.environ.get("GAMA_PROV_RETRY_AFTER_MAX", str(_PROV_RETRY_AFTER_MAX))
        _v = float(_v)
    except Exception:
        _v = float(_PROV_RETRY_AFTER_MAX)
    return max(0.0, min(3600.0, _v))

