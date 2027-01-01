"""Extracted from gama_harness (_mem_files) into gama_core.memory.mem_files; live harness context resolved at call time."""


def _mem_files(harness, root, ttl=60.0):
    """List of .md files for recall (without bulk archives), cached MEM_LIST_TTL seconds."""
    h = harness
    _MEM_LIST_CACHE = h._MEM_LIST_CACHE
    _MEM_SKIP_DIRS = h._MEM_SKIP_DIRS
    time = h.time
    try:
        _now = time.time()
        if _MEM_LIST_CACHE["root"] == root and (_now - _MEM_LIST_CACHE["ts"] < ttl):
            return _MEM_LIST_CACHE["files"]
        import glob as _gl
        _out = []
        for _fp in _gl.glob(root + "/**/*.md", recursive=True):
            _rel = _fp[len(root):].lstrip("/")
            _parts = _rel.split("/")
            if len(_parts) > 1 and any(_p.startswith(_MEM_SKIP_DIRS) for _p in _parts[:-1]):
                continue
            _out.append(_fp)
        _MEM_LIST_CACHE.update({"ts": _now, "root": root, "files": _out})
        return _out
    except Exception:
        return []

