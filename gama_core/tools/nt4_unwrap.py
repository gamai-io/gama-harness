"""Extracted from gama_harness (_nt4_unwrap) into gama_core.tools.nt4_unwrap; live harness context resolved at call time."""


def _nt4_unwrap(harness, r):
    h = harness
    if isinstance(r, dict) and r.get("out") is not None and ("node" in r or "via" in r):
        _o = r.get("out")
        if isinstance(_o, dict):
            _d = dict(_o)
            if r.get("err") and not _d.get("err"):
                _d["err"] = r.get("err")
            return _d
        return {"ok": bool(r.get("ok")), "out": _o, "err": r.get("err")}
    return r if isinstance(r, dict) else {"ok": False, "err": str(r)[:200]}

