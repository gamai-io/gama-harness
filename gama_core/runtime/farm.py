"""Extracted from gama_harness (_farm) into gama_core.runtime.farm; live harness context resolved at call time."""


def _farm(harness, args):
    """FARM_TOOL_V1: action=list|run via gama_farm (20 personas)."""
    h = harness
    a = args if isinstance(args, dict) else {}
    action = str(a.get("action") or "list").strip().lower()
    try:
        import gama_farm as _gf
    except Exception as _e:
        return {"ok": False, "err": "gama_farm: %s" % str(_e)[:160], "action": action}
    if action == "list":
        try:
            items = _gf.list_personas()
            return {"ok": True, "action": "list", "count": len(items), "personas": items}
        except Exception as _e:
            return {"ok": False, "action": "list", "err": str(_e)[:200]}
    if action != "run":
        return {"ok": False, "action": action, "err": "Unknown action: %s (list|run)" % action[:40]}
    task = str(a.get("task") or "").strip()
    if not task:
        return {"ok": False, "action": "run", "err": "task je obavezan za action=run"}
    personas = a.get("personas")
    model = str(a.get("model") or "").strip()
    try:
        timeout = int(a.get("timeout") or 90)
    except Exception:
        timeout = 90
    timeout = max(5, min(300, timeout))
    try:
        if model:
            _orig = _gf.resolve_models

            def _override():
                out = dict(_orig())
                for _k in list(out.keys()):
                    out[_k] = model
                return out

            _gf.resolve_models = _override
            try:
                res = _gf.run(task, personas=personas, timeout=timeout)
            finally:
                _gf.resolve_models = _orig
        else:
            res = _gf.run(task, personas=personas, timeout=timeout)
    except Exception as _e:
        return {"ok": False, "action": "run", "err": "farm run: %s" % str(_e)[:200]}
    if isinstance(res, dict):
        res.setdefault("action", "run")
        return res
    return {"ok": False, "action": "run", "err": "Unexpected response from gama_farm"}

