"""Extracted from gama_harness (_lsp_rn_module) into gama_core.tools.lsp_rn_module; live harness context resolved at call time."""


def _lsp_rn_module(harness):
    """Lazy import gama_lsp_rename (without touching module at startup)."""
    h = harness
    _LSP_RN_MOD = h._LSP_RN_MOD
    log = h.log
    if _LSP_RN_MOD[0] is not None:
        return _LSP_RN_MOD[0]
    try:
        import gama_lsp_rename as _R
        _LSP_RN_MOD[0] = _R
    except Exception as _e:
        log("lsp_rename import greska: %s" % str(_e)[:160], "error")
        _LSP_RN_MOD[0] = False
    return _LSP_RN_MOD[0]

