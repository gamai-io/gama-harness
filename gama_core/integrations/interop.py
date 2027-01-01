"""Extracted from gama_harness (_interop) into gama_core.integrations.interop; live harness context resolved at call time."""


def _interop(harness, args):
    h = harness
    _safe_mode_on = h._safe_mode_on
    a = args or {}
    if _safe_mode_on():
        return {"ok": False, "err": "safe mode: interop disabled"}
    try:
        import gama_interop as _io
        ctx = _io.import_instructions(str(a.get("root") or "."),
                                      max_chars=int(a.get("max_chars") or 20000))
        if a.get("prompt"):
            ctx = dict(ctx)
            ctx["system_prompt_flat"] = _io.to_prompt(ctx)
        return ctx
    except Exception as e:
        return {"ok": False, "err": "interop: %s" % str(e)[:200]}

