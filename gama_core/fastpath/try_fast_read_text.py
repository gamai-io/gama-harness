"""Extracted from gama_harness (try_fast_read_text) into gama_core.fastpath.try_fast_read_text; live harness context resolved at call time."""


def try_fast_read_text(harness, text):
    """READ_FASTPATH_V1: deterministic safe file read for 'procitaj <path>'."""
    h = harness
    _fastpath_off = h._fastpath_off
    _fs_deny_name = h._fs_deny_name
    _nt_in_roots = h._nt_in_roots
    _re = h._re
    os = h.os
    if _fastpath_off(): return None
    t = str(text or "").strip()
    if len(t) > 240: return None
    m = _re.search(r"(?:procitaj|pro\u010ditaj|read|prika[z\u017e]i|prikazi|pregledaj)\s+[\"'`]?([~/][^\s\"'`]+)", t, _re.I)
    if not m: return None
    path = m.group(1).rstrip(".,;:)")
    path = os.path.realpath(os.path.expanduser(path))
    _safe = path in ("/etc/hostname", "/etc/os-release", "/etc/hosts")
    if not _safe and not _nt_in_roots(path): return None
    if _fs_deny_name(path): return None
    if not os.path.exists(path) or not os.path.isfile(path): return None
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            data = f.read(4000)
    except Exception as e:
        return {"ok": False, "say": "Cannot read %s: %s" % (path, str(e)[:160]), "steps": 0, "fastpath": "read_file"}
    return {"ok": True, "say": "%s:\n%s" % (path, data), "steps": 0, "fastpath": "read_file",
            "trajectory": [{"tool": "fs_read", "args": {"path": path}, "ok": True}]}

