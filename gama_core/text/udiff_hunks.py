"""Extracted from gama_harness (_udiff_hunks) into gama_core.text.udiff_hunks; live harness context resolved at call time."""


def _udiff_hunks(harness, patch):
    _h = harness
    _re = _h._re
    try:
        t = str(patch or "")
        parts = _re.split(r"(?m)^(?=@@ )", t)
        if len(parts) <= 1:
            return []
        _head = parts[0]
        _files = _re.findall(r"(?m)^\+\+\+ b/(.+)$", _head) or _re.findall(r"(?m)^--- a/(.+)$", _head)
        _f = _files[-1] if _files else ""
        out = []
        for i, h in enumerate(parts[1:], 1):
            hl = h.splitlines()
            out.append({"idx": i, "file": _f, "header": hl[0][:200] if hl else "",
                        "lines": len(hl), "preview": "\n".join(hl[:8])[:400]})
        return out
    except Exception:
        return []

