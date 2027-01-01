"""Extracted from gama_harness (_hunk_approve) into gama_core.tools.hunk_approve; live harness context resolved at call time."""


def _hunk_approve(harness, args):
    h = harness
    a = args or {}
    op = str(a.get("op") or "apply").lower()
    patch = str(a.get("patch") or "")
    sel = a.get("select")
    if isinstance(sel, str):
        try:
            sel = [int(x) for x in sel.replace(",", " ").split() if x.strip().isdigit()]
        except Exception:
            sel = None
    try:
        import gama_hunks as _gh
        if op == "preview":
            r = _gh.preview(patch, sel)
            if isinstance(r, dict) and r.get("ok") and not (r.get("hunks") or []):
                r["ok"] = False
                r["err"] = "no parsed hunks"
            return r
        r = _gh.apply(patch, sel, bool(a.get("dry_run")), a.get("backup", True))
        if isinstance(r, dict) and r.get("ok") and not (r.get("applied") or []):
            r["ok"] = False
            r["err"] = "nema primijenjenih hunkova"
        return r
    except PermissionError as e:
        return {"ok": False, "status": 403, "error": str(e)[:200]}
    except Exception as e:
        return {"ok": False, "err": "hunk_approve: %s" % str(e)[:200]}

