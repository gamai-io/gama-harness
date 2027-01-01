"""Extracted from gama_harness (try_fast_shell) into gama_core.fastpath.try_fast_shell; live harness context resolved at call time."""


def try_fast_shell(harness, text):
    """FAST_SHELL_DIRECT_V1: 'shell: <command>' executes immediately on the host (~0.2s), without LLM."""
    h = harness
    _SHELL_DIRECT_RE = h._SHELL_DIRECT_RE
    exec_tool = h.exec_tool
    try:
        _m = _SHELL_DIRECT_RE.match(str(text or ""))
        if not _m:
            return None
        _c = _m.group(1).strip()
        if not _c or len(_c) > 4000:
            return None
        # FAST_SHELL_GATED_V1 (2026-12-15, deep audit): NE zvati _local_shell direktno;
        try:
            _r = exec_tool("run", {"cmd": _c, "timeout": 180})
        except Exception as _se:
            _r = {"ok": False, "rc": -1, "err": str(_se)[:200]}
        if _r.get("ok"):
            return {"ok": True, "say": "**Izvrseno (local):**\n```\n%s\n```" % str(_r.get("out") or "")[:3000],
                    "steps": 0, "fastpath": "shell_direct"}
        return {"ok": False, "say": "**Error (rc=%s):**\n```\n%s\n```" % (_r.get("rc"), str(_r.get("out") or _r.get("err") or "")[:2000]),
                "steps": 0, "fastpath": "shell_direct"}
    except Exception:
        return None

