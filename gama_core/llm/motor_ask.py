"""Extracted from gama_harness (motor_ask) into gama_core.llm.motor_ask; live harness context resolved at call time."""


def motor_ask(harness, q):
    h = harness
    CONFIG = h.CONFIG
    os = h.os
    requests = h.requests
    if requests is None:
        return {"ok": False, "err": "requests is not installed"}
    try:
        r = requests.post(str(CONFIG.get("motor_ask") or "http://127.0.0.1:7200/ask"),
                          json={"q": q, "model": "agent", "tok": str(os.environ.get("GAMA_HC_TOKEN") or CONFIG.get("hc_tok") or "")},
                          headers={"X-Token": str(os.environ.get("GAMA_HC_TOKEN") or CONFIG.get("hc_tok") or "")}, timeout=20)
        r.raise_for_status()
        return {"ok": True, "answer": (r.json() or {}).get("answer", ""), "via": "motor"}
    except Exception as e:
        return {"ok": False, "err": "motor: %s" % e}

