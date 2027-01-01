"""Extracted from gama_harness (_approvals_hash) into gama_core.storage.approvals_hash; live harness context resolved at call time."""


def _approvals_hash(harness, tool, args):
    h = harness
    hashlib = h.hashlib
    json = h.json
    try:
        _p = json.dumps({"tool": str(tool or ""), "args": args if isinstance(args, dict) else {}},
                        sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)
    except Exception:
        _p = "%s|%r" % (tool, args)
    return hashlib.sha256(_p.encode("utf-8", "replace")).hexdigest()

