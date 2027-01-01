"""Extracted from gama_harness (_cua_mod) into gama_core.integrations.cua_mod; live harness context resolved at call time."""


def _cua_mod(harness):
    h = harness
    _GAMAOS_DIR = h._GAMAOS_DIR
    sys = h.sys
    try:
        if _GAMAOS_DIR not in sys.path:
            sys.path.insert(0, _GAMAOS_DIR)
        import gama_cua as _g
        return _g
    except Exception:
        return None

