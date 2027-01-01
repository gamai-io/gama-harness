"""Extracted from gama_harness (_lsp_servers) into gama_core.tools.lsp_servers; live harness context resolved at call time."""


def _lsp_servers(harness, args):
    """CORE_C_V1: lista dostupnih LSP servera po jeziku."""
    h = harness
    _lsp_mgr = h._lsp_mgr
    _M = _lsp_mgr()
    if not _M:
        return {"ok": False, "err": "gama_lsp_manager is not available"}
    try:
        return {"ok": True, "servers": _M.servers(), "via": getattr(_M, "VERSION", "")}
    except Exception as _e:
        return {"ok": False, "err": "lsp_servers: %s" % str(_e)[:200]}

