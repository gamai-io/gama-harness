"""Extracted from gama_harness (_sandbox_level_gate) into gama_core.security.sandbox_level_gate; live harness context resolved at call time."""


def _sandbox_level_gate(harness, name, args):
    """SANDBOX_LADDER_V1 (SPLIT faza 2): logika u gama_sandbox_policy.level_gate."""
    h = harness
    _MUTATING = h._MUTATING
    _MUTATING_SHELL = h._MUTATING_SHELL
    _sandbox_level = h._sandbox_level
    _shell_policy = h._shell_policy
    os = h.os
    try:
        from gama_sandbox_policy import level_gate as _lgx
        _c = str((args or {}).get("cmd") or (args or {}).get("command") or (args or {}).get("script") or "")
        return _lgx(name, _sandbox_level(), mutating=_MUTATING, mutating_shell=_MUTATING_SHELL, cmd=_c)
    except Exception:
        pass
    try:
        _lvl = _sandbox_level()
        _n = str(name or "")
        if _lvl == "full":
            return None
        if _n in _MUTATING_SHELL:
            _allow_d = str(os.environ.get("GAMA_ALLOW_DESTRUCTIVE", "0")).strip().lower() in ("1", "true", "yes", "on")
            if not _allow_d:
                _c = str((args or {}).get("cmd") or (args or {}).get("command") or (args or {}).get("script") or "")
                _sp = _shell_policy(_c)
                if _sp:
                    return _sp
        if _lvl == "read_only":
            _mut = set(_MUTATING) | set(_MUTATING_SHELL)
            if _n in _mut:
                return {"ok": False, "blocked": "sandbox_level", "tool": _n,
                        "err": "SANDBOX_LADDER: nivo 'read_only' ne dozvoljava '%s' (mijenja stanje). "
                               "Podigni GAMA_SANDBOX_LEVEL=workspace ili full." % _n}
        return None
    except Exception:
        return None

