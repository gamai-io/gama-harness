"""Extracted from gama_harness (_snapshot) into gama_core.storage.snapshot; live harness context resolved at call time."""


def _snapshot(harness, args):
    h = harness
    a = args or {}
    act = str(a.get("action") or "list").lower()
    try:
        import gama_snapshot as _sn
        if act == "take":
            return _sn.take(a.get("workdir"), str(a.get("label") or "snap"))
        if act == "list":
            return _sn.list()
        if act == "restore":
            return _sn.restore(str(a.get("label")), a.get("dest"),
                               force=bool(a.get("force")))
        if act == "fork":
            return _sn.fork(a.get("src"), a.get("dest"))
        if act == "prune":
            return _sn.prune(keep=int(a.get("keep") or 10),
                             max_total_mb=int(a.get("max_total_mb") or 500))
        return {"ok": False, "err": "unknown action: %s" % act}
    except Exception as e:
        return {"ok": False, "err": "snapshot: %s" % str(e)[:200]}

