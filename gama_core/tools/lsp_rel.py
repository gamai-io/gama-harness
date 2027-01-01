"""Extracted from gama_harness (_lsp_rel) into gama_core.tools.lsp_rel; live harness context resolved at call time."""


def _lsp_rel(harness, p):
    """Serena expects path relative to project; outside project stays absolute."""
    h = harness
    _LSP_PROJ = h._LSP_PROJ
    _lsp_abs = h._lsp_abs
    os = h.os
    a = _lsp_abs(p)
    if not a:
        return ""
    try:
        if a == _LSP_PROJ or a.startswith(_LSP_PROJ + os.sep):
            return os.path.relpath(a, _LSP_PROJ)
    except Exception:
        pass
    return a

