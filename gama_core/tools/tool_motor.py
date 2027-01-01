"""Extracted from gama_harness (tool_motor) into gama_core.tools.tool_motor; live harness context resolved at call time."""


def tool_motor(harness, q, model="gama-agent:latest"):
    """MOTOR_TOOL_V1 (UNIMOTOR): GAMA motor. remote1 :8000 is CANONICAL, Vast :8000 is fallback.
    Env GAMA_MOTOR_URLS = csv list; default 'remote1,vast'."""
    h = harness
    os = h.os
    import urllib.request as _u, json as _js
    q = str(q or "").strip()
    if not q:
        return {"ok": False, "err": "treba q"}
    urls = [x.strip() for x in str(os.environ.get(
        "GAMA_MOTOR_URLS", "http://127.0.0.1:8000,http://127.0.0.1:18090")).split(",") if x.strip()]
    last = ""
    for base in urls:
        try:
            body = _js.dumps({"model": model, "messages": [{"role": "user", "content": q}],
                              "stream": False, "think": False}).encode()
            req = _u.Request(base.rstrip("/") + "/v1/chat/completions", data=body,
                             headers={"Content-Type": "application/json"}, method="POST")
            d = _js.loads(_u.urlopen(req, timeout=120).read().decode())
            ans = ((d.get("choices") or [{}])[0].get("message") or {}).get("content", "").strip()
            if ans:
                return {"ok": True, "via": "motor:" + base, "answer": ans}
            last = "prazno (%s)" % base
        except Exception as e:
            last = "%s: %s" % (base, str(e)[:80])
    return {"ok": False, "err": "motor: %s" % last[:150]}

