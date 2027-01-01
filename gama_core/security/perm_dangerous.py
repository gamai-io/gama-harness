"""Extracted from gama_harness (_perm_dangerous) into gama_core.security.perm_dangerous; live harness context resolved at call time."""


def _perm_dangerous(harness, tool, glob):
    """True if the pattern covers a catastrophic command (never allowed)."""
    h = harness
    _PERM_DENY_GLOBS = h._PERM_DENY_GLOBS
    _re = h._re
    fnmatch = h.fnmatch
    os = h.os
    try:
        _t = str(tool or "").lower()
        _g = " ".join(str(glob or "").strip().lower().split())
        if _t not in ("shell", "run", "bash", "exec", "gamashell", "super_sh"):
            if _t in ("fs_write", "write", "fs_edit", "edit"):
                _probe = _g.replace("**", "").replace("*", "").replace("?", "")
                _rp = os.path.normpath(_probe or "/")
                return _rp in ("/", "/etc", "/dev", "/boot", "/usr", "/bin", "/sbin")
            return False
        if not _g:
            return False
        for d in _PERM_DENY_GLOBS:
            if fnmatch.fnmatchcase(_g, d) or fnmatch.fnmatchcase(d, _g):
                return True
        if _re.match(r"^(rm|mkfs|dd|shutdown|reboot|wipefs|chmod|chown|mv)\b", _g) and any(
                c in _g for c in "*?["):
            _tail = _g.split()[-1] if _g.split() else ""
            if _tail in ("*", "/*", "/", "~", "~/*") or _tail.startswith("/") or _tail.startswith("~"):
                return True
        return False
    except Exception:
        return True

