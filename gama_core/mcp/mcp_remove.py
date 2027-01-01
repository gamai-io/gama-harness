"""Extracted from gama_harness (_mcp_remove) into gama_core.mcp.mcp_remove; live harness context resolved at call time."""


def _mcp_remove(harness, args):
    h = harness
    args = args or {}
    try:
        import gama_mcp_native as _MN
        return _MN.remove(args.get("name"), path=args.get("path"))
    except Exception as e:
        return {"ok": False, "err": "mcp_remove: %s" % str(e)[:200]}

