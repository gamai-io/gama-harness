"""Extracted from gama_harness (gama_nt_run); live harness context resolved at call time."""


def nt_run(harness, argv, cwd, timeout, env_extra=None, bg=False, env_clean=False):
    """NATIVE_TOOLS_1_V1: subprocess WITHOUT shell=True (argv list).
    NATIVE_TOOLS_2_V1: bg=True -> background process in registry (process tool)."""
    h = harness
    _nt_out_dir = h._nt_out_dir
    _nt_spawn = h._nt_spawn
    _stash_note = h._stash_note
    os = h.os
    subprocess = h.subprocess
    time = h.time
    try:  # STASH_GUARD_V1
        _stash_note(" ".join(str(x) for x in (argv or [])), cwd)
    except Exception:
        pass
    if bg:
        return _nt_spawn(argv=list(argv or []), cwd=cwd, env_extra=env_extra)
    if env_clean:
        _env = {}
        for _k in ("PATH", "HOME", "LANG", "LC_ALL", "TMPDIR", "PYTHONPATH", "PYTHONIOENCODING",
                   "PYTHONDONTWRITEBYTECODE", "VIRTUAL_ENV", "PIP_CACHE_DIR", "XDG_CACHE_HOME"):
            _v = os.environ.get(_k)
            if _v is not None:
                _env[_k] = _v
    else:
        _env = dict(os.environ)
    _env["GIT_TERMINAL_PROMPT"] = "0"
    _env["GIT_PAGER"] = "cat"
    # ("GOCACHE is not defined and neither $XDG_CACHE_HOME nor $HOME are defined").
    try:
        _home = str(_env.get("HOME") or "").strip()
        if not _home or _home == "~":
            _home = os.path.expanduser("~")
        if not _home or _home == "~":
            _home = "~"
        _env["HOME"] = _home
        _env.setdefault("XDG_CACHE_HOME", os.path.join(_home, ".cache"))
        _env.setdefault("GOCACHE", os.path.join(_home, ".cache", "go-build"))
        _env.setdefault("GOPATH", os.path.join(_home, "go"))
        _env.setdefault("CARGO_HOME", os.path.join(_home, ".cargo"))
        _env.setdefault("NPM_CONFIG_CACHE", os.path.join(_home, ".npm"))
    except Exception:
        pass
    _env["PYTHONDONTWRITEBYTECODE"] = "1"
    _env["PYTHONPYCACHEPREFIX"] = os.path.join(_nt_out_dir(), "pycache-%d-%d" % (os.getpid(), int(time.time() * 1000) % 1000000))
    if env_extra:
        _env.update(env_extra)
    _t0 = time.time()
    _cmd = " ".join(str(x) for x in argv)
    try:
        _p = subprocess.run(list(argv), capture_output=True, text=True,
                            timeout=max(5, int(timeout or 120)), cwd=cwd, env=_env)
        _out = (_p.stdout or "") + (("\n" + _p.stderr) if _p.stderr else "")
        return {"ok": _p.returncode == 0, "cmd": _cmd, "rc": _p.returncode,
                "ms": int((time.time() - _t0) * 1000), "out": _out[-4000:]}
    except subprocess.TimeoutExpired:
        return {"ok": False, "cmd": _cmd, "rc": None, "timeout": True,
                "ms": int((time.time() - _t0) * 1000), "out": "", "err": "timeout %ss" % timeout}
    except FileNotFoundError:
        return {"ok": False, "cmd": _cmd, "rc": 127, "ms": 0, "out": "",
                "err": "command not installed: %s" % (argv[0] if argv else "")}
    except Exception as _e:
        return {"ok": False, "cmd": _cmd, "rc": None, "ms": 0, "out": "", "err": str(_e)[:200]}


