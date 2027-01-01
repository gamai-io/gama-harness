"""Extracted from gama_harness (_lsp_abs) into gama_core.tools.lsp_abs; live harness context resolved at call time."""


def _lsp_abs(harness, p):
    """Absolute (realpath) path; relative resolved against WORKDIR."""
    h = harness
    WORKDIR = h.WORKDIR
    os = h.os
    p = str(p or "").strip()
    if not p:
        return ""
    try:
        return os.path.realpath(p if os.path.isabs(p) else os.path.join(WORKDIR, p))
    except Exception:
        return ""

