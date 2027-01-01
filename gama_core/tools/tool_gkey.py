"""Extracted from gama_harness (_tool_gkey) into gama_core.tools.tool_gkey; live harness context resolved at call time."""


def _tool_gkey(harness, name, args, sid):
    """Return the key for the global read-only cache or None if the tool is not safe."""
    h = harness
    _SAFE_RUN_RE = h._SAFE_RUN_RE
    _UNSAFE_CMD_RE = h._UNSAFE_CMD_RE
    json = h.json
    os = h.os
    try:
        nm = str(name or "")
        if nm in ("fs_read", "fs_glob", "fs_grep"):
            _cp = str((args or {}).get("path") or "")
            _cst = ""
            try:
                _crp = os.path.abspath(_cp) if _cp else ""
                if _crp and os.path.exists(_crp):
                    _cs = os.stat(_crp)
                    _cst = "%d:%d" % (int(_cs.st_mtime_ns), int(_cs.st_size))
            except Exception:
                _cst = ""
            return nm + "|" + json.dumps(args or {}, ensure_ascii=False, sort_keys=True)[:500] + "|" + _cst + "|s:" + str(sid or "")
        if nm in ("run", "shell", "gamashell"):
            _cmd = str((args or {}).get("cmd") or (args or {}).get("command") or "")
            if not _cmd or not _SAFE_RUN_RE.match(_cmd) or _UNSAFE_CMD_RE.search(_cmd) or len(_cmd) > 300:
                return None
            return nm + "|" + _cmd.strip() + "|s:" + str(sid or "")
    except Exception:
        return None
    return None

