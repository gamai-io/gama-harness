"""Extracted from gama_harness (_unwrap_bwrap_cmd) into gama_core.security.unwrap_bwrap_cmd; live harness context resolved at call time."""


def _unwrap_bwrap_cmd(harness, cmd):
    """CHAT_GATE_UNWRAP_V1: if the command is already bwrap-wrapped, check the original
    (bwrap mask args falsely looked like a write in read-only chat)."""
    h = harness
    try:
        _s = str(cmd or "")
        if not _s.startswith("bwrap "):
            return _s
        import shlex as _sx
        _t = _sx.split(_s)
        if "--" in _t:
            _i = _t.index("--")
            _rest = _t[_i + 1:]
            for _j, _x in enumerate(_rest):
                if _x in ("-c",) and _j + 1 < len(_rest):
                    return _rest[_j + 1]
        return _s
    except Exception:
        return str(cmd or "")

