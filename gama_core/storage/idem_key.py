"""Extracted from gama_harness (_idem_key) into gama_core.storage.idem_key; live harness context resolved at call time."""


def _idem_key(harness, sid, tool, args):
    h = harness
    _IDEM_VOLATILE = h._IDEM_VOLATILE
    json = h.json
    try:
        _a = {k: v for k, v in (args or {}).items() if k not in _IDEM_VOLATILE}
        _blob = json.dumps({"sid": str(sid or ""), "tool": str(tool or ""), "args": _a},
                           ensure_ascii=False, sort_keys=True, default=str)
        return __import__("hashlib").sha256(_blob.encode("utf-8", "replace")).hexdigest()[:32]
    except Exception:
        return ""

