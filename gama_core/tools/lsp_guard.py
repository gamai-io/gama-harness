"""Extracted from gama_harness (_lsp_guard) into gama_core.tools.lsp_guard; live harness context resolved at call time."""


def _lsp_guard(harness, p):
    """LSP_TOOLS_V1: read-only allowed roots (like fs_*): no pseudo-filesystems, file must exist."""
    h = harness
    _LSP_DENY = h._LSP_DENY
    _lsp_abs = h._lsp_abs
    os = h.os
    a = _lsp_abs(p)
    if not a:
        return None, "nema putanje"
    for _d in _LSP_DENY:
        if a == _d or a.startswith(_d + "/"):
            return None, "zabranjen root: %s" % _d
    if not os.path.exists(a):
        return None, "ne postoji: %s" % a
    return a, ""

