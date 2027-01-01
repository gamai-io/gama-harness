"""Extracted from gama_harness (_fix_until_green) into gama_core.validation.fix_until_green; live harness context resolved at call time."""


def _fix_until_green(harness, args):
    h = harness
    llm_chat = h.llm_chat
    a = args or {}
    model = str(a.get("model") or "").strip() or None

    def _call(prompt):
        try:
            r = llm_chat([{"role": "user", "content": prompt}], model=model, timeout=180)
            if isinstance(r, dict):
                if r.get("ok") is False:
                    return ""
                return str(r.get("content") or r.get("text") or "")
            return str(r or "")
        except Exception:
            return ""

    try:
        import gama_coding as _gc
        return _gc.fix_until_green(str(a.get("repo") or ""), test_cmd=a.get("test_cmd"),
                                   llm_call=_call, max_iters=int(a.get("max_iters") or 3),
                                   timeout=int(a.get("timeout") or 300))
    except Exception as e:
        return {"ok": False, "err": "fix_until_green: %s" % str(e)[:200]}

