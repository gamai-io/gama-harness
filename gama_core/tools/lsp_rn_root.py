"""Extracted from gama_harness (_lsp_rn_root) into gama_core.tools.lsp_rn_root; live harness context resolved at call time."""


def _lsp_rn_root(harness, p):
    """LSP_TOOLS_V1: allowed roots (native roots + /tmp), no pseudo-filesystems."""
    h = harness
    _LSP_DENY = h._LSP_DENY
    _LSP_RN_ROOTS = h._LSP_RN_ROOTS
    _lsp_abs = h._lsp_abs
    _a = _lsp_abs(p)
    if not _a:
        return None, "nema putanje"
    for _d in _LSP_DENY:
        if _a == _d or _a.startswith(_d + "/"):
            return None, "zabranjen root: %s" % _d
    for _root in _LSP_RN_ROOTS:
        _rr = _lsp_abs(_root)
        if _rr and (_a == _rr or _a.startswith(_rr.rstrip("/") + "/")):
            return _a, ""
    return None, "putanja van dozvoljenih rootova: %s" % _a

