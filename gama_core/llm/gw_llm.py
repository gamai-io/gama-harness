"""Extracted from gama_harness (gw_llm) into gama_core.llm.gw_llm; live harness context resolved at call time."""


def gw_llm(harness, prompt):
    _h = harness
    CONFIG = _h.CONFIG
    requests = _h.requests
    if requests is None:
        return {"ok": False, "err": "requests is not installed"}
    base = str(CONFIG.get("gateway_base") or "http://127.0.0.1:8070").rstrip("/")
    h = {"Content-Type": "application/json"}
    tok = str(CONFIG.get("gateway_token") or "")
    if tok:
        h["X-Gama-Token"] = tok
    try:
        r = requests.post(base + "/v1/llm", json={"prompt": prompt, "max_tokens": 800}, headers=h, timeout=90)
        r.raise_for_status()
        j = r.json() or {}
        return {"ok": True, "answer": j.get("reply") or j.get("answer") or "", "via": "gateway"}
    except Exception as e:
        return {"ok": False, "err": "gateway: %s" % e}

