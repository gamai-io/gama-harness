"""Extracted from gama_harness (gama_admin_system_action); live harness context resolved at call time."""


def admin_system_action(harness, action, tok=None):
    """ADMIN_SYSTEM_ACTION_V1 (owner-only): update (git ff-only), restart, doctor."""
    h = harness
    _owner_token_ok = h._owner_token_ok
    _schedule_self_restart = h._schedule_self_restart
    log = h.log
    os = h.os
    subprocess = h.subprocess
    try:
        if not _owner_token_ok(tok):
            return {"ok": False, "err": "potreban owner token"}
        act = str(action or "").strip().lower()
        base = "workspace"
        if act == "update":
            try:
                st = subprocess.run(["git", "status", "--porcelain"], cwd=base, capture_output=True, text=True, timeout=15)
                dirty = [x for x in (st.stdout or "").splitlines() if x.strip()]
                if dirty:
                    return {"ok": False, "err": "working directory is not clean (%d changes); commit/stash first" % len(dirty),
                            "dirty": dirty[:10]}
                r = subprocess.run(["git", "pull", "--ff-only", "local", "master"], cwd=base,
                                   capture_output=True, text=True, timeout=90)
                _out = ((r.stdout or "") + "\n" + (r.stderr or "")).strip()
                log("ADMIN_SYSTEM_UPDATE_V1: rc=%s %s" % (r.returncode, _out[:120]))
                return {"ok": r.returncode == 0, "rc": r.returncode, "out": _out[-3000:],
                        "note": "update primijenjen; restart potreban za novi kod" if r.returncode == 0 else "update nije uspio"}
            except Exception as _ue:
                return {"ok": False, "err": str(_ue)[:200]}
        if act == "restart":
            if str(os.environ.get("GAMA_NO_SELF_RESTART", "0")).strip().lower() in ("1", "true", "on", "yes"):
                return {"ok": False, "err": "restart is disabled (GAMA_NO_SELF_RESTART=1)"}
            try:
                _okr, _why = _schedule_self_restart(1.0)
                if not _okr:
                    return {"ok": False, "err": _why}
                log("ADMIN_SYSTEM_RESTART_V1: zakazan restart (%s)" % (_why or "local"))
                return {"ok": True, "restart": "scheduled", "via": _why or "local",
                        "note": "servis se restartuje za ~1s"}
            except Exception as _re:
                return {"ok": False, "err": str(_re)[:200]}
        if act == "doctor":
            try:
                r = subprocess.run(["/usr/local/bin/gama", "doctor"], capture_output=True, text=True, timeout=75)
                return {"ok": True, "rc": r.returncode,
                        "out": (((r.stdout or "") + "\n" + (r.stderr or ""))[-4000:])}
            except Exception as _de:
                return {"ok": False, "err": str(_de)[:200]}
        return {"ok": False, "err": "unknown action (update|restart|doctor)"}
    except Exception as _e:
        return {"ok": False, "err": str(_e)[:200]}


