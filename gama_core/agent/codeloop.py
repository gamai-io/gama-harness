"""Extracted from gama_harness (_codeloop) into gama_core.agent.codeloop; live harness context resolved at call time."""


def _codeloop(harness, args):
    h = harness
    a = args or {}
    act = str(a.get("action") or "diagnose").lower()
    pth = str(a.get("path") or "")
    try:
        import gama_codeloop as _cl
        if act == "diagnose":
            return _cl.diagnose(pth, timeout=float(a.get("timeout") or 15))
        if act == "autofix":
            return _cl.autofix(pth, timeout=float(a.get("timeout") or 30))
        if act == "loop":
            return _cl.loop(pth, iters=int(a.get("iters") or 2))
        if act == "check":
            return _cl.check(a.get("paths") or pth, ruff_only=bool(a.get("ruff_only")))
        return {"ok": False, "err": "unknown action: %s" % act}
    except PermissionError as e:
        return {"ok": False, "status": 403, "error": str(e)[:200]}
    except Exception as e:
        return {"ok": False, "err": "codeloop: %s" % str(e)[:200]}

