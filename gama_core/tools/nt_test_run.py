"""Extracted from gama_harness (gama_nt_test_run); live harness context resolved at call time."""


def nt_test_run(harness, args):
    """TEST_RUN_V1: run tests in repo (command allowlist, auto-detection if no cmd)."""
    h = harness
    _CUR_SID_V = h._CUR_SID_V
    _LAST_WRITE = h._LAST_WRITE
    _NT_CMD_ALLOW = h._NT_CMD_ALLOW
    _NT_DESTR = h._NT_DESTR
    _NT_SHELL_META = h._NT_SHELL_META
    _WT_TLS = h._WT_TLS
    _default_tool_cwd = h._default_tool_cwd
    _external_profile = h._external_profile
    _fs_ok = h._fs_ok
    _ftv_test_files = h._ftv_test_files
    _nt_in_roots = h._nt_in_roots
    _nt_purge_pycache = h._nt_purge_pycache
    _nt_stream = h._nt_stream
    _nt_tests_ran = h._nt_tests_ran
    _owner_active = h._owner_active
    _repo_py = h._repo_py
    log = h.log
    os = h.os
    shutil = h.shutil
    time = h.time
    import shlex as _nsh
    _cwd_in = str(args.get("cwd") or getattr(_WT_TLS, "dir", None) or _default_tool_cwd()).strip()
    if _owner_active():  # OWNER_FS_BYPASS_V1
        cwd = os.path.realpath(_cwd_in) if os.path.isdir(_cwd_in) else None
    elif _external_profile():
        cwd = _fs_ok(_cwd_in) if os.path.isdir(_cwd_in) else None
    else:
        cwd = _nt_in_roots(_cwd_in)
    if not cwd or not os.path.isdir(cwd):
        return {"ok": False, "code": 403, "err": "cwd not allowed or does not exist: %s" % _cwd_in}
    try:
        tmo = max(5, min(int(os.environ.get("GAMA_TEST_RUN_TIMEOUT", "900") or 900), int(args.get("timeout") or 300)))
    except Exception:
        tmo = 120
    _purged = _nt_purge_pycache(cwd)
    _nt_run_real = h._nt_run

    def _nt_run(argv, cwd, timeout, env_extra=None, bg=False):  # STREAM_RUN_V1
        if args.get("stream") and not bg:
            return _nt_stream(argv, cwd, env_extra, persistent=bool(args.get("persistent")))
        return _nt_run_real(argv, cwd, timeout, env_extra=env_extra, bg=bg)

    cmd = str(args.get("cmd") or "").strip()
    if cmd:
        _own = _owner_active()
        if (not _own) and any(_m in cmd for _m in _NT_SHELL_META):
            return {"ok": False, "code": 403, "err": "shell operatori nisu dozvoljeni (bez | & ; > < ` $( )"}
        if _NT_DESTR.search(cmd) and not _owner_active():
            return {"ok": False, "code": 403, "err": "destructive command blocked"}
        try:
            argv = _nsh.split(cmd)
        except Exception as _e:
            return {"ok": False, "err": "cmd parse: %s" % str(_e)[:150]}
        if not argv:
            return {"ok": False, "err": "empty command"}
        _base = os.path.basename(argv[0])
        if (not _own) and _base not in _NT_CMD_ALLOW:
            return {"ok": False, "code": 403,
                    "err": "command not in allowlist (%s): %s" % ("|".join(_NT_CMD_ALLOW), _base)}
        if (not _own) and _base in ("python3", "python") and "-c" in argv[1:]:
            return {"ok": False, "code": 403, "err": "-c not allowed in test_run (use file/test)"}
        if (not _own) and _base in ("bash", "sh") and "-c" in argv[1:]:
            return {"ok": False, "code": 403, "err": "-c is not allowed in test_run (use a script)"}
        if (not _own) and _base == "node" and "-e" in argv[1:]:
            return {"ok": False, "code": 403, "err": "-e is not allowed in test_run"}
        _r = _nt_run(argv, cwd, tmo)
        _r["pycache_purged"] = _purged
        try:
            _r["tests_ran"] = _nt_tests_ran(cmd, (_r.get("out") or "") + "\n" + str(_r.get("err") or ""))
        except Exception:
            _r["tests_ran"] = False
        # TEST_RUN_AUTOFALLBACK_V1 (2026-10-24): the model often requests `npm test` in a TS repo without
        # package.json -> umjesto slijepe greske, padni na auto-detekciju (tsc/go/cargo/py_compile).
        if (not _r.get("ok")) and _base == "npm" and not os.path.exists(os.path.join(cwd, "package.json")):
            log("TEST_RUN_AUTOFALLBACK_V1: npm bez package.json -> auto-detekcija")
        else:
            return _r
    # TEST_RUN_RELEVANCE_V1 (2026-12-14, proof ideal-1/id-3: writing a single file -> `test_run`
    try:
        _lw = _LAST_WRITE.get(str(_CUR_SID_V.get() or ""))
        if _lw and _lw.endswith(".py") and os.path.isfile(_lw):
            _modn = os.path.splitext(os.path.basename(_lw))[0]
            _tfs = _ftv_test_files(cwd, limit=60) if _modn not in ("__init__", "conftest") else []
            _hit = [f for f in _tfs if _modn in os.path.basename(f).lower()
                    or _modn in open(f, encoding="utf-8", errors="replace").read()[:20000]]
            if _tfs and _hit:
                log("TEST_RUN_RELEVANCE_V1: %d test(ova) pominje %s -> samo ti" % (len(_hit), _modn))
                _rh = _nt_run([_repo_py(cwd), "-m", "pytest", "-q"] + _hit[:4], cwd, tmo)
                _rh["pycache_purged"] = _purged
                try:
                    _rh["tests_ran"] = _nt_tests_ran("pytest (%d fajla za %s)" % (min(len(_hit), 4), _modn), (_rh.get("out") or "") + "\n" + str(_rh.get("err") or ""))
                except Exception:
                    _rh["tests_ran"] = False
                return _rh
            if _tfs and not _hit:
                log("TEST_RUN_RELEVANCE_V1: nijedan test ne pominje %s -> py_compile" % _modn)
                _r = _nt_run([_repo_py(cwd), "-m", "py_compile", _lw], cwd, tmo)
                _r["pycache_purged"] = _purged
                try:
                    _r["tests_ran"] = _nt_tests_ran("py_compile", (_r.get("out") or "") + str(_r.get("err") or ""))
                except Exception:
                    _r["tests_ran"] = False
                return _r
    except Exception:
        pass
    # AUTO_DETECT_V1: pytest -> go -> cargo -> npm -> tsc -> py_compile -> bash -n
    def _has(*names):
        return any(os.path.exists(os.path.join(cwd, n)) for n in names)

    def _mark(_r, _cmd):
        try:
            _r["tests_ran"] = _nt_tests_ran(_cmd, (_r.get("out") or "") + "\n" + str(_r.get("err") or ""))
        except Exception:
            _r["tests_ran"] = False
        return _r

    try:
        _lw = _LAST_WRITE.get(str(_CUR_SID_V.get() or ""))
        if _lw and _lw.endswith(".py") and os.path.isfile(_lw):
            _modn = os.path.splitext(os.path.basename(_lw))[0]
            _tfs = _ftv_test_files(cwd, limit=60) if _modn not in ("__init__", "conftest") else []
            _hit = [f for f in _tfs if _modn in os.path.basename(f).lower()
                    or _modn in open(f, encoding="utf-8", errors="replace").read()[:20000]]
            if _tfs and _hit:
                log("TEST_RUN_RELEVANCE_V1: %d test(ova) pominje %s -> samo ti" % (len(_hit), _modn))
                _rh = _nt_run([_repo_py(cwd), "-m", "pytest", "-q"] + _hit[:4], cwd, tmo)
                _rh["pycache_purged"] = _purged
                return _mark(_rh, "pytest (%d fajla za %s)" % (min(len(_hit), 4), _modn))
            if _tfs and not _hit:
                log("TEST_RUN_RELEVANCE_V1: nijedan test ne pominje %s -> py_compile" % _modn)
                _r0 = _nt_run([_repo_py(cwd), "-m", "py_compile", _lw], cwd, tmo)
                _r0["pycache_purged"] = _purged
                try:
                    _r0["tests_ran"] = _nt_tests_ran("py_compile", (_r0.get("out") or "") + str(_r0.get("err") or ""))
                except Exception:
                    _r0["tests_ran"] = False
                return _r0
    except Exception:
        pass
    if os.path.isdir(os.path.join(cwd, "tests")):
        _r = _nt_run([_repo_py(cwd), "-m", "pytest", "-q", "tests/"], cwd, tmo)  # TEST_RUN_TESTS_DIR_V1 + REPO_PY_V1
        _r["pycache_purged"] = _purged
        return _mark(_r, "pytest tests/")
    if _has("pytest.ini", "pyproject.toml", "setup.cfg", "tox.ini"):
        _r = _nt_run([_repo_py(cwd), "-m", "pytest", "-q"], cwd, tmo)
        _r["pycache_purged"] = _purged
        _ptxt = (str(_r.get("out") or "") + str(_r.get("err") or "")).lower()
        if _r.get("ok") or not ("no tests ran" in _ptxt or _r.get("rc") == 5):
            return _mark(_r, "pytest")
        # nastavi na compile detekciju (py_compile) da test_run i dalje bude koristan signal.
    try:  # PYTEST_BARE_TESTS_V1 (2026-11-27): test_*.py in root without pytest.ini/ tests/
        _tf = False
        for _root, _dirs, _files in os.walk(cwd):
            _dirs[:] = [d for d in _dirs if d not in (".git", "node_modules", "__pycache__", "venv", ".venv")]
            if _root.count(os.sep) - cwd.count(os.sep) > 2:
                break
            for _f in _files:
                if _f.endswith(".py") and (_f.startswith("test_") or _f.endswith("_test.py")):
                    _tf = True
                    break
            if _tf:
                break
        if _tf:
            _r = _nt_run([_repo_py(cwd), "-m", "pytest", "-q"], cwd, tmo)
            _r["pycache_purged"] = _purged
            return _mark(_r, "pytest")
    except Exception:
        pass
    if _has("go.mod"):  # TEST_RUN_GO_V1
        _r = _nt_run(["go", "test", "./..."], cwd, tmo)
        _r["pycache_purged"] = _purged
        return _mark(_r, "go test ./...")
    if _has("Cargo.toml"):  # TEST_RUN_RUST_V1
        _cmdc = "cargo test --quiet --offline"
        _r = _nt_run(["cargo", "test", "--quiet", "--offline"], cwd, tmo)
        if not _r.get("ok"):
            _rtxt = (str(_r.get("out") or "") + str(_r.get("err") or "")).lower()
            if any(k in _rtxt for k in ("no matching package", "failed to load source", "failed to download",
                                        "registry index", "network", "unable to update registry",
                                        "attempting to make an http request")):
                _r2 = _nt_run(["cargo", "check", "--quiet", "--offline"], cwd, tmo)
                if _r2.get("ok"):
                    _r = _r2
                    _cmdc = "cargo check --quiet --offline"
        _r["pycache_purged"] = _purged
        return _mark(_r, _cmdc)
    if _has("package.json"):
        _r = _nt_run(["npm", "test", "--silent"], cwd, tmo)
        _ntxt = (str(_r.get("out") or "") + str(_r.get("err") or "")).lower()
        if _r.get("ok") or "no test specified" not in _ntxt:
            return _mark(_r, "npm test")
        if _has("tsconfig.json") and shutil.which("tsc"):
            return _mark(_nt_run(["tsc", "--noEmit", "-p", "."], cwd, tmo), "tsc --noEmit")
        return _mark(_r, "npm test")
    if _has("tsconfig.json"):
        if shutil.which("tsc"):
            return _mark(_nt_run(["tsc", "--noEmit", "-p", "."], cwd, tmo), "tsc --noEmit")
    _py, _sh = [], []
    for _dp, _dn, _fn in os.walk(cwd):
        _dn[:] = [d for d in _dn if d not in (".git", "node_modules", "__pycache__", ".venv", "venv")]
        for _f in _fn:
            if _f.endswith(".py"):
                _py.append(os.path.join(_dp, _f))
            elif _f.endswith(".sh"):
                _sh.append(os.path.join(_dp, _f))
        if len(_py) + len(_sh) >= 200:
            break
    if _py:
        _r = _nt_run(["python3", "-m", "py_compile"] + _py[:200], cwd, tmo)
        _r["tests_ran"] = False
        return _r
    if _sh:
        _r = {"ok": True, "cmd": "bash -n (%d fajlova)" % len(_sh[:50]), "rc": 0, "ms": 0, "out": ""}
        _t0 = time.time()
        for _f in _sh[:50]:
            _x = _nt_run(["bash", "-n", _f], cwd, tmo)
            if not _x.get("ok"):
                _r["ok"] = False
                _r["rc"] = _x.get("rc")
                _r["out"] = (_r["out"] + "\n" + str(_x.get("out") or _x.get("err") or ""))[-4000:]
        _r["ms"] = int((time.time() - _t0) * 1000)
        _r["tests_ran"] = False  # bash -n = syntax check
        return _r
    return {"ok": False, "err": "nothing to test in %s (no pytest/go/cargo/package.json/tsconfig/*.py/*.sh)" % cwd}


