"""Extracted from gama_harness (gama_repeat_alternative); live harness context resolved at call time."""


def repeat_alternative(harness, name, args):
    """REPEAT_ALT_V2 (2026-10-21): deterministic alternative when the SAME call is repeated 4x.
    run/shell -> fs_read/fs_glob/fs_grep or code_mode (python); sql -> shorter query."""
    h = harness
    _external_profile = h._external_profile
    _re = h._re
    try:
        _n = str(name or "").lower()
        _a = args if isinstance(args, dict) else {}
        if _n in ("run", "shell", "bash", "exec", "gama_script", "gama_run"):
            _cmd = str(_a.get("cmd") or _a.get("command") or _a.get("script") or "").strip()
            if not _cmd:
                return None
            _m = _re.match(r'^(?:cat|head|tail|less|more)\s+(?:-[A-Za-z0-9]+\s+)*([~/\w.\-]+)\s*$', _cmd)
            if _m:
                return ("fs_read", {"path": _m.group(1)})
            _m = _re.match(r'^grep\s+(?:-[A-Za-z]+\s+)*["\']?([^"\']+?)["\']?\s+([~/\w.\-]+)\s*$', _cmd)
            if _m:
                return ("fs_grep", {"pattern": _m.group(1), "path": _m.group(2)})
            _m = _re.match(r'^(?:ls|dir|find)\s+(?:-[A-Za-z0-9]+\s+)*([~/\w.\-]*)\s*$', _cmd)
            if _m:
                return ("fs_glob", {"pattern": "*", "path": (_m.group(1) or ".")})
            if _external_profile():
                return None
            _code = ("import subprocess, sys\n"
                     "_r = subprocess.run(%r, shell=True, capture_output=True, text=True, timeout=60)\n"
                     "sys.stdout.write((_r.stdout or '')[:20000])\n"
                     "sys.stderr.write((_r.stderr or '')[:4000])\n") % _cmd
            return ("code_mode", {"code": _code, "timeout_s": 90})
        if _n == "sql":
            if _external_profile():
                return None
            _q = str(_a.get("query") or _a.get("q") or "").strip().rstrip(";")
            if not _q:
                return None
            _q2 = " ".join(_q.split())[:400]
            return ("sql", dict(_a, query=_q2))
        return None
    except Exception:
        return None


