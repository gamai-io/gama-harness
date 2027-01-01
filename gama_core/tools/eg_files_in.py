"""Extracted from gama_harness (_eg_files_in) into gama_core.tools.eg_files_in; live harness context resolved at call time."""


def _eg_files_in(harness, path):
    """EVAL_GUARD_V1: file names (with extensions) from a folder on a Windows node."""
    h = harness
    _eg_hc_text = h._eg_hc_text
    _re = h._re
    p = str(path or "").strip().strip('"').strip("'")
    if not p:
        return [], ""
    cmd = 'shell cmd /c dir /b /a-d "%s"' % p.replace('"', '')
    errs = []
    for node in ("workstation", "server", "kuca"):
        out, err = _eg_hc_text(node, cmd, timeout=20)
        out = str(out or "").strip()
        if out and not _re.search(r"(sistem ne moze|system cannot find|file not found|nije pronaden|nema fajlova)", out, _re.I):
            lines = [x.strip() for x in out.replace("\r", "\n").split("\n") if x.strip()]
            files = [x for x in lines if _re.search(r"\.[A-Za-z0-9]{1,6}$", x)]
            if files:
                return files, node
        if err:
            errs.append("%s:%s" % (node, err[:60]))
    return [], "; ".join(errs)

