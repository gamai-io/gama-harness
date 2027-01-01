"""Extracted from gama_harness (tool_vertex) into gama_core.tools.tool_vertex; live harness context resolved at call time."""


def tool_vertex(harness, q, model="google/gemini-3.8-flash"):
    """VERTEX_TOOL_V1: Google Vertex AI (GCP) via gama-vertex :8084."""
    h = harness
    import urllib.request as _u, json as _js
    q = str(q or "").strip()
    if not q:
        return {"ok": False, "err": "treba q"}
    try:
        body = _js.dumps({"model": model, "messages": [{"role": "user", "content": q}], "stream": False}).encode()
        req = _u.Request("http://127.0.0.1:8084/v1/chat/completions", data=body,
                         headers={"Content-Type": "application/json"}, method="POST")
        d = _js.loads(_u.urlopen(req, timeout=60).read().decode())
        return {"ok": True, "via": "vertex/" + model,
                "answer": ((d.get("choices") or [{}])[0].get("message") or {}).get("content", "").strip()}
    except Exception as e:
        return {"ok": False, "err": "vertex: %s" % str(e)[:150]}

