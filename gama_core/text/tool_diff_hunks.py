"""Extracted from gama_harness (_tool_diff_hunks) into gama_core.text.tool_diff_hunks; live harness context resolved at call time."""


def _tool_diff_hunks(harness, args):
    h = harness
    _udiff_hunks = h._udiff_hunks
    os = h.os
    a = args or {}
    patch = str(a.get("patch") or "")
    p = str(a.get("path") or "")
    if not patch and p:
        try:
            import subprocess as _sp
            d = os.path.dirname(p) or "."
            r = _sp.run(["git", "-C", d, "diff", "--", os.path.basename(p)],
                        capture_output=True, text=True, timeout=20)
            patch = r.stdout or ""
        except Exception:
            patch = ""
    hs = _udiff_hunks(patch)
    return {"ok": True, "count": len(hs), "hunks": hs, "patch_chars": len(patch)}

