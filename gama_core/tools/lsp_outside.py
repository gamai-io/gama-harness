"""Extracted from gama_harness (_lsp_outside) into gama_core.tools.lsp_outside; live harness context resolved at call time."""


def _lsp_outside(harness, a):
    """True if absolute path is outside serena project."""
    h = harness
    _LSP_PROJ = h._LSP_PROJ
    os = h.os
    try:
        a = os.path.realpath(a or "")
    except Exception:
        return True
    return not (a == _LSP_PROJ or a.startswith(_LSP_PROJ + os.sep))

