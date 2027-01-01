"""Extracted from gama_harness (_llm_fix) into gama_core.llm.llm_fix; live harness context resolved at call time."""


def _llm_fix(harness, args):
    h = harness
    llm_chat = h.llm_chat
    a = args or {}

    def _call(prompt):
        # LLM_FIX_CALL_V1: harness llm_chat as fallback; no answer -> fix_file refuses to apply
        try:
            r = llm_chat([{"role": "user", "content": prompt}], timeout=60)
            if isinstance(r, dict):
                if r.get("ok") is False:
                    return ""
                return str(r.get("content") or r.get("text") or "")
            return str(r or "")
        except Exception:
            return ""

    try:
        import gama_llmfix as _lf
        return _lf.fix_file(str(a.get("path") or ""), a.get("errors"),
                            llm_call=_call, max_iters=int(a.get("max_iters") or 2))
    except Exception as e:
        return {"ok": False, "err": "llm_fix: %s" % str(e)[:200]}

