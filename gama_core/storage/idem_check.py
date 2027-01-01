"""Extracted from gama_harness (_idem_check) into gama_core.storage.idem_check; live harness context resolved at call time."""


def _idem_check(harness, sid, tool, args):
    """Return the cached result if the SAME side-effect was already executed successfully (TTL 24h)."""
    h = harness
    _IDEM_TOOLS = h._IDEM_TOOLS
    _IDEM_TTL = h._IDEM_TTL
    _idem_key = h._idem_key
    _idem_load = h._idem_load
    log = h.log
    os = h.os
    time = h.time
    try:
        if str(os.environ.get("GAMA_IDEM", "1")).strip().lower() in ("0", "false", "off", "no"):
            return None
        if str(tool) not in _IDEM_TOOLS or (isinstance(args, dict) and args.get("force")):
            return None
        _k = _idem_key(sid, tool, args)
        if not _k:
            return None
        _e = _idem_load(sid).get(_k)
        if not _e:
            return None
        if (time.time() - float(_e.get("ts") or 0)) > _IDEM_TTL:
            return None
        log("IDEM_DEDUP_V1: %s preskocen (vec izvrsen prije %ds)" % (
            str(tool)[:30], int(time.time() - float(_e.get("ts") or 0))), "warn")
        return {"ok": True, "dedup": True, "tool": str(tool),
                "note": "the same call already succeeded %d s ago; not repeated" % int(
                    time.time() - float(_e.get("ts") or 0)),
                "say": str(_e.get("summary") or ""), "already_done": True}
    except Exception:
        return None

