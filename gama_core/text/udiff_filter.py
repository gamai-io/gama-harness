"""Extracted from gama_harness (_udiff_filter) into gama_core.text.udiff_filter; live harness context resolved at call time."""


def _udiff_filter(harness, patch, idxs):
    """DIFF_ONLY_V1: keep only the selected hunks (1-based) of a single file."""
    h = harness
    _re = h._re
    try:
        t = str(patch or "")
        parts = _re.split(r"(?m)^(?=@@ )", t)
        if len(parts) <= 1 or not idxs:
            return None
        head, hunks = parts[0], parts[1:]
        sel = []
        for i in idxs:
            if i < 1 or i > len(hunks):
                return None
            sel.append(hunks[i - 1])
        return head + "".join(sel)
    except Exception:
        return None

