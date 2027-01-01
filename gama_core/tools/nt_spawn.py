"""Extracted from gama_harness (gama_nt_spawn); live harness context resolved at call time."""


def nt_spawn(harness, argv=None, cmd=None, cwd=None, env_extra=None, env_clean=False, persistent=False):
    """NATIVE_TOOLS_2_V1: start process in background (argv without shell; cmd shell only for run)."""
    h = harness
    _CUR_SID = h._CUR_SID
    _CUR_SID_V = h._CUR_SID_V
    _PROCS = h._PROCS
    _PROCS_LOCK = h._PROCS_LOCK
    _nt_iso = h._nt_iso
    _nt_out_dir = h._nt_out_dir
    _nt_proc_log = h._nt_proc_log
    _nt_proc_pump = h._nt_proc_pump
    _nt_proc_trim = h._nt_proc_trim
    _shell_env_scrub = h._shell_env_scrub
    os = h.os
    subprocess = h.subprocess
    threading = h.threading
    time = h.time
    _cwd = cwd or _nt_out_dir()
    try:
        os.makedirs(_cwd, exist_ok=True)
    except Exception:
        _cwd = _nt_out_dir()
    if env_clean or cmd:
        _env = _shell_env_scrub(False)  # BG_SPAWN_ENV_SCRUB_V1
        _env["PYTHONDONTWRITEBYTECODE"] = "1"
    else:
        _env = dict(os.environ)
    _env.setdefault("GIT_TERMINAL_PROMPT", "0")
    if env_extra:
        _env.update(env_extra)
    try:
        if argv:
            _argv = [str(x) for x in argv]
            p = subprocess.Popen(_argv, cwd=_cwd, env=_env, shell=False,
                                 stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                 stderr=subprocess.STDOUT, text=True, bufsize=1,
                                 start_new_session=True)
            _cmd = " ".join(_argv)
        else:
            _cmd = str(cmd or "")
            if not _cmd.strip():
                return {"ok": False, "err": "empty command"}
            p = subprocess.Popen(_cmd, cwd=_cwd, env=_env, shell=True,
                                 stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                 stderr=subprocess.STDOUT, text=True, bufsize=1,
                                 start_new_session=True)
    except Exception as _e:
        return {"ok": False, "err": "spawn: %s" % str(_e)[:200]}
    _log = _nt_proc_log(p.pid)
    try:
        _own_sid = str(_CUR_SID_V.get() or getattr(_CUR_SID, "v", "") or "")
    except Exception:
        _own_sid = ""
    _rec = {"pid": p.pid, "cmd": _cmd[:500], "start": _nt_iso(), "t0": time.time(),
            "status": "running", "rc": None, "log": _log, "proc": p, "shell": bool(cmd),
            "sid": _own_sid, "persistent": bool(persistent)}
    with _PROCS_LOCK:
        _PROCS[p.pid] = _rec
    try:
        threading.Thread(target=_nt_proc_pump, args=(p, _log, _rec), daemon=True).start()
    except Exception:
        pass
    _nt_proc_trim()
    return {"ok": True, "pid": p.pid, "cmd": _cmd[:500], "log": _log,
            "status": "running", "start": _rec["start"]}


