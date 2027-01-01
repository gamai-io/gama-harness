"""Extracted from gama_harness (_lsp_mgr) into gama_core.tools.lsp_mgr; live harness context resolved at call time."""


def _lsp_mgr(harness):
    """CORE_C_V1: lazy import gama_lsp_manager (hover/rename/servers, svi jezici)."""
    h = harness
    _LSP_MGR_MOD = h._LSP_MGR_MOD
    log = h.log
    if _LSP_MGR_MOD[0] is not None:
        return _LSP_MGR_MOD[0]
    try:
        import gama_lsp_manager as _M
        _LSP_MGR_MOD[0] = _M
    except Exception as _e:
        log("lsp_manager import greska: %s" % str(_e)[:160], "error")
        _LSP_MGR_MOD[0] = False
    return _LSP_MGR_MOD[0]

