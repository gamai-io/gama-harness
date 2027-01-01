"""Extracted from gama_harness (_lsp_ret_path) into gama_core.tools.lsp_ret_path; live harness context resolved at call time."""


def _lsp_ret_path(harness, a):
    """Path for response: relative if in project, otherwise absolute (outside project)."""
    h = harness
    _LSP_PROJ = h._LSP_PROJ
    _lsp_outside = h._lsp_outside
    os = h.os
    try:
        a = os.path.realpath(a or "")
    except Exception:
        return str(a or "")
    if _lsp_outside(a):
        return a
    return os.path.relpath(a, _LSP_PROJ)

