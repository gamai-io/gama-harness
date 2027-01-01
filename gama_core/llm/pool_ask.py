"""Extracted from gama_harness (pool_ask) into gama_core.llm.pool_ask; live harness context resolved at call time."""


def pool_ask(harness, text, group="mx", timeout=90):
    h = harness
    fleet_shell = h.fleet_shell
    import base64 as _b
    _t = _b.b64encode(str(text or "").encode("utf-8")).decode()
    cmd = "bash workspace/gama_pool_ask.sh \"$(echo %s | base64 -d)\" %s" % (_t, str(group or "mx"))
    r = fleet_shell("vast", cmd, timeout=timeout)
    out = (r.get("out") or "").strip()
    ok = bool(r.get("ok")) and bool(out) and not out.startswith("POOL_ERR")
    return {"ok": ok, "answer": out, "node": "vast", "pool": str(group or "mx"), "err": (r.get("err") or "")[:200] if not ok else ""}

