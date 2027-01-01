"""Public external-profile LLM-only overrides extracted from gama_harness.py (2027-01-01)."""


def apply_public_overrides(harness):
    ns = vars(harness)
    try:
        def _pub_none(*_a, **_k):
            return None
        def _pub_false(*_a, **_k):
            return False
        def _pub_empty(*_a, **_k):
            return ""
        def _pub_list(*_a, **_k):
            return []
        ns["_pub_none"] = _pub_none
        ns["_pub_false"] = _pub_false
        ns["_pub_empty"] = _pub_empty
        ns["_pub_list"] = _pub_list
        for _pn in ("self_answer", "_ms_recall_answer", "_global_fact_match", "_plan_guard_answer",
                    "_fast_winop", "_unknown_host_guard", "eval_intent_guard", "fastpath_unified",
                    "_route_v2", "_structured_shortcircuit", "try_eval_guard_v2", "_hc_news_answer",
                    "_ref_session_value", "_ref_global_newest", "_logic_verify", "_logic_solve",
                    "math_answer", "try_fast_context_calc", "try_fast_prose", "try_fast_multi_agent"):
            if callable(ns.get(_pn)):
                ns[_pn] = _pub_none
        for _pn in ("_logic_need_check", "_contract_guard"):
            if callable(ns.get(_pn)):
                ns[_pn] = _pub_false
        for _pn in ("_sid_fact_get",):
            if callable(ns.get(_pn)):
                ns[_pn] = _pub_list
        for _pn in ("_sid_fact_add", "_global_fact_add", "remember_scoped"):
            if callable(ns.get(_pn)):
                ns[_pn] = _pub_none
        for _pn in ("_brain_recall", "_fresh_mem_grep"):
            if callable(ns.get(_pn)):
                ns[_pn] = _pub_empty
        if callable(ns.get("_maybe_sql_refusal_fix")):
            ns["_maybe_sql_refusal_fix"] = lambda _text, _out=None, **_k: _out
    except Exception:
        pass
