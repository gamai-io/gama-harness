"""Extracted from gama_harness (_shell_policy) into gama_core.security.shell_policy; live harness context resolved at call time."""


def _shell_policy(harness, cmd):
    """SHELL_POLICY_V1 (SPLIT faza 2): logika u gama_sandbox_policy.shell_policy."""
    h = harness
    _SHELL_ALLOW_ROOTS = h._SHELL_ALLOW_ROOTS
    _SHELL_DESTRUCTIVE = h._SHELL_DESTRUCTIVE
    _re = h._re
    _sandbox_level = h._sandbox_level
    os = h.os
    try:
        from gama_sandbox_policy import shell_policy as _spx
        return _spx(cmd, level=_sandbox_level())
    except Exception:
        pass
    try:
        if str(os.environ.get("GAMA_SHELL_POLICY", "1")).strip().lower() in ("0", "false", "off", "no"):
            return None
        if str(os.environ.get("GAMA_SANDBOX_LEVEL", "workspace")).strip().lower() == "full":
            return None
        if str(os.environ.get("GAMA_ALLOW_DESTRUCTIVE", "0")).strip().lower() in ("1", "true", "yes", "on"):
            return None
        _c = str(cmd or "")
        if not _c.strip() or not _SHELL_DESTRUCTIVE.search(_c):
            return None
        _c_scan = _re.sub(r"(?i)[0-9]*>>?\s*/dev/(?:null|stdout|stderr|tty)\b", " ", _c)
        # SHELL_POLICY_URL_OK_V1 (21.12.2026): URL hostovi (http://127.0.0.1:8981/...) nisu FS mete
        _c_scan = _re.sub(r"(?i)\bhttps?://[^\s\"'<>|;]+", " ", _c_scan)
        _paths = _re.findall(r"(/[A-Za-z0-9_.\-/]+)", _c_scan)
        _paths = [p for p in _paths if p not in ("/dev/null", "/dev/stdout", "/dev/stderr", "/dev/tty")]
        _outside = [p for p in _paths if not any(p == r or p.startswith(r.rstrip("/") + "/") for r in _SHELL_ALLOW_ROOTS)]
        # rm -rf without any path (e.g. rm -rf *) outside the workspace is risky -> block
        if _outside or not _paths:
            return {"ok": False, "blocked": "shell_policy", "tool": "shell",
                    "err": "SHELL_POLICY_V1: destructive command outside allowed roots (%s)."
                           "Dozvoljeno: %s. Za namjerno: GAMA_ALLOW_DESTRUCTIVE=1." % (
                               ", ".join(_outside[:3]) or "bez putanje", ", ".join(_SHELL_ALLOW_ROOTS[:4])),
                    "cmd": _c[:200]}
        return None
    except Exception:
        return None

