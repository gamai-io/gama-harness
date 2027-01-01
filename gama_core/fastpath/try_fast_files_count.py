"""Extracted from gama_harness (try_fast_files_count) into gama_core.fastpath.try_fast_files_count; live harness context resolved at call time."""


def try_fast_files_count(harness, text):
    """FILES_COUNT_FP_V1: 'how many .py files in /dir' -> deterministic count (no LLM/agent)."""
    h = harness
    os = h.os
    try:
        import re as _rr
        t = str(text or "")
        if not _rr.search(r"(?i)\bkoliko\b.*\bfajl", t):
            return None
        _pm = _rr.search(r"(/[^\s?`'\"<>]+)", t)
        if not _pm:
            return None
        _dir = _pm.group(1).rstrip("/.,;")
        if not os.path.isdir(_dir):
            return None
        _em = _rr.search(r"\.([A-Za-z0-9]{1,6})\b", t)
        _ext = ("." + _em.group(1).lower()) if _em else ""
        _names = []
        for _root, _dirs, _fs in os.walk(_dir):
            _dirs[:] = [d for d in _dirs if d not in (".git", "node_modules", "__pycache__", ".venv", "venv")]
            for _f in _fs:
                if _ext and not _f.lower().endswith(_ext):
                    continue
                _names.append(os.path.join(_root, _f))
            if len(_names) > 5000:
                break
        _names.sort()
        _show = [os.path.basename(x) for x in _names[:8]]
        _say = "U `%s` ima **%d** fajlova%s." % (_dir, len(_names), (" sa `%s`" % _ext) if _ext else "")
        if _show:
            _say += "\n\n" + "\n".join("- `%s`" % x for x in _show) + ("\n- …" if len(_names) > 8 else "")
        return {"ok": True, "engine": "fast-files", "fastpath": "files_count", "steps": 1,
                "say": _say, "count": len(_names),
                "trajectory": [{"tool": "fs_count", "ok": True, "args": {"dir": _dir, "ext": _ext}}]}
    except Exception:
        return None

