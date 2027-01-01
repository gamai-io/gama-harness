"""Extracted from gama_harness (_memory_http_sanitize) into gama_core.memory.memory_http_sanitize; live harness context resolved at call time."""


def _memory_http_sanitize(harness, res, listing=False):
    """MEMORY_HTTP_SANITIZE_V1: never expose local filesystem paths to clients."""
    h = harness
    if not isinstance(res, dict):
        return res
    _o = dict(res)
    if listing and isinstance(_o.get("topics"), list):
        _o["topics"] = [
            {k: v for k, v in t.items() if k not in ("file", "path", "dir")} if isinstance(t, dict) else t
            for t in _o["topics"]
        ]
    if _o.get("trashed_to"):
        _o["trashed"] = True
    for _k in ("file", "path", "trashed_to", "dir"):
        _o.pop(_k, None)
    return _o

