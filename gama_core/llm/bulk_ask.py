"""Extracted from gama_harness (bulk_ask) into gama_core.llm.bulk_ask; live harness context resolved at call time."""


def bulk_ask(harness, messages, base, model, timeout=60):
    """RESOURCE_ROUTE_V1: direct bulk call to a specific endpoint (Vast vLLM / ollama),
    without going through llm_chat fallback list."""
    h = harness
    RES = h.RES
    _collapse_system_messages = h._collapse_system_messages
    os = h.os
    requests = h.requests
    if requests is None:
        return {"ok": False, "err": "requests is not installed"}
    try:
        if RES is not None:
            _b = str(base or "")
            if _b.startswith(RES.VLLM_URL):
                _scope = "vast"
            elif _b.startswith(RES.OLLAMA_URL):
                _scope = "control"
            else:
                _scope = "all"
            _ov = RES.overloaded(scope=_scope)
            if _ov.get("over"):
                return {"ok": False, "err": "sistem pod opterecenjem [%s] (%s)" % (_scope, "; ".join(_ov.get("why") or [])[:140])}
    except Exception:
        pass
    url = str(base or "").rstrip("/") + "/chat/completions"
    _bm_eff, _bm_col = _collapse_system_messages(messages, base=str(base or ""), model=str(model or ""))
    body = {"model": model, "messages": _bm_eff, "temperature": 0.2}
    try:
        try:
            timeout = min(float(timeout or 65), float(os.environ.get("GAMA_LLM_MAX_TIMEOUT", "300")))
        except Exception:
            timeout = 45
        r = requests.post(url, json=body, headers={"Content-Type": "application/json"}, timeout=timeout)
        r.raise_for_status()
        choices = (r.json() or {}).get("choices") or []
        if not choices:
            return {"ok": False, "err": "no choices (%s)" % model}
        return {"ok": True, "message": choices[0].get("message") or {}, "via": model}
    except Exception as e:
        return {"ok": False, "err": "bulk %s: %s" % (model, str(e)[:120])}

