"""Extracted from gama_harness (_hk_emit) into gama_core.hooks.hk_emit; live harness context resolved at call time."""


def _hk_emit(harness, event, payload):
    """Emit gama_hooks event; hook error never crashes the tool or /chat."""
    h = harness
    _HK = h._HK
    _HK_ROOT = h._HK_ROOT
    _hk_active = h._hk_active
    log = h.log
    if not _hk_active(event):
        return None
    try:
        return _HK.emit(event, payload, plugins_root=_HK_ROOT)
    except Exception as _e:
        try:
            log("AUTO_HOOKS_V1: %s emit greska: %s" % (event, str(_e)[:140]), "warn")
        except Exception:
            pass
        return None

