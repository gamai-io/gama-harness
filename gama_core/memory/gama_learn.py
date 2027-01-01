"""Extracted from gama_harness (_gama_learn) into gama_core.memory.gama_learn; live harness context resolved at call time."""


def _gama_learn(harness, args):
    """GAMA_LEARN_TOOL_V1: read-only pristup GAMA Learn grafu (:8078)."""
    h = harness
    os = h.os
    requests = h.requests
    a = args or {}
    act = str(a.get("action") or "search").lower()
    base = str(os.environ.get("GAMA_LEARN_URL") or "http://127.0.0.1:8078").rstrip("/")
    try:
        if act == "search":
            q = str(a.get("q") or a.get("query") or "")
            if not q:
                return {"ok": False, "err": "no q"}
            r = requests.get(base + "/api/search", params={"q": q, "k": int(a.get("k") or 5)}, timeout=12)
        elif act == "lesson":
            ref = str(a.get("ref") or a.get("id") or "")
            if not ref:
                return {"ok": False, "err": "no ref"}
            r = requests.get(base + "/api/lesson", params={"ref": ref}, timeout=12)
        elif act == "digest":
            r = requests.get(base + "/api/digest", timeout=12)
        elif act == "health":
            r = requests.get(base + "/api/health", timeout=12)
        elif act == "bench":
            r = requests.get(base + "/api/bench", timeout=15)
        elif act == "graph":
            r = requests.get(base + "/api/graph", timeout=15)
        else:
            return {"ok": False, "err": "unknown action: %s" % act}
        try:
            data = r.json()
        except Exception:
            data = {"raw": r.text[:3000]}
        return {"ok": r.status_code == 200 and bool(data.get("ok", True)), "status": r.status_code,
                "action": act, "data": data}
    except Exception as e:
        return {"ok": False, "err": "gama_learn: %s" % str(e)[:200]}

