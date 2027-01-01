"""Extracted from gama_harness (gama_self_admin); live harness context resolved at call time."""


def self_admin(harness, args):
    """Owner-only self-administracija: status, restart, env_set/get, tool_disable/enable."""
    h = harness
    _env_file_set = h._env_file_set
    _owner_token_ok = h._owner_token_ok
    _profile = h._profile
    _re = h._re
    _schedule_self_restart = h._schedule_self_restart
    os = h.os
    a = args if isinstance(args, dict) else {}
    act = str(a.get("action") or "status").strip().lower()
    if not _owner_token_ok():
        return {"ok": False, "err": "self_admin trazi owner token (GAMA_OWNER_TOKEN)"}
    if act == "status":
        return {"ok": True, "owner": True, "pid": os.getpid(), "profile": _profile(),
                "service": os.popen("systemctl is-active gama-harness 2>/dev/null").read().strip(),
                "disabled_tools": [x for x in str(os.environ.get("GAMA_DISABLED_TOOLS") or "").split(",") if x.strip()]}
    if act == "restart":
        # NO_SELF_RESTART_BENCH_V1 (2026-12-05): in measurement, service restart killed 3 tasks
        if str(os.environ.get("GAMA_NO_SELF_RESTART", "0")).strip().lower() in ("1", "true", "on", "yes"):
            return {"ok": False, "err": "restart is forbidden while measuring (GAMA_NO_SELF_RESTART=1);"
                                       "config promijeni i javi korisniku da restartuje rucno"}
        try:
            _okr, _why = _schedule_self_restart(1.0)
            if not _okr:
                return {"ok": False, "err": _why}
            return {"ok": True, "restart": "scheduled", "via": _why or "local",
                    "note": "servis se restartuje za ~1s"}
        except Exception as e:
            return {"ok": False, "err": str(e)[:160]}
    if act in ("env_set", "env_get"):
        k = str(a.get("key") or "").strip()
        if not _re.match(r"^[A-Z_][A-Z0-9_]{2,60}$", k):
            return {"ok": False, "err": "neispravan kljuc (A-Z_0-9)"}
        if act == "env_get":
            v = str(os.environ.get(k) or "")
            if _re.search(r"TOKEN|SECRET|PASS|KEY", k) and v:
                v = "[skriveno]"
            return {"ok": True, "key": k, "value": v}
        v = str(a.get("value") or "")
        _env_file_set(k, v)
        os.environ[k] = v
        return {"ok": True, "key": k, "note": "upisano u /etc/gama-harness.env; restart za trajno"}
    if act in ("tool_disable", "tool_enable"):
        nm = str(a.get("name") or "").strip()
        if not nm:
            return {"ok": False, "err": "missing name"}
        cur = [x for x in str(os.environ.get("GAMA_DISABLED_TOOLS") or "").split(",") if x.strip()]
        if act == "tool_disable":
            if nm not in cur:
                cur.append(nm)
        else:
            cur = [x for x in cur if x != nm]
        _env_file_set("GAMA_DISABLED_TOOLS", ",".join(cur))
        os.environ["GAMA_DISABLED_TOOLS"] = ",".join(cur)
        return {"ok": True, "disabled": cur}
    return {"ok": False, "err": "Unknown action (status|restart|env_set|env_get|tool_disable|tool_enable)"}


