"""Extracted from gama_harness (_slash_memory_impl) into gama_core.memory.slash_memory_impl; live harness context resolved at call time."""


def _slash_memory_impl(harness, q=""):
    h = harness
    exec_tool_core = h.exec_tool_core
    json = h.json
    try:
        _q = str(q or "").strip()
        if not _q:
            return {"ok": False, "say": "Usage: /memory <query>"}
        _r = exec_tool_core("memory_search", {"query": _q, "k": 5})
        if not isinstance(_r, dict):
            return {"ok": False, "say": "memory search failed"}
        if _r.get("ok") is False:
            return {"ok": False, "say": str(_r.get("err") or "memory search failed")[:300]}
        _txt = str(_r.get("text") or _r.get("say") or "")
        if not _txt:
            try:
                _txt = json.dumps(_r.get("hits") or _r.get("result") or _r, ensure_ascii=False)[:4000]
            except Exception:
                _txt = str(_r)[:4000]
        return {"ok": True, "say": _txt[:4000], "result": _r}
    except Exception as _e:
        return {"ok": False, "say": "memory error: %s" % str(_e)[:160]}

