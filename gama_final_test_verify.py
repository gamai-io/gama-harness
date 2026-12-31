"""Extracted from gama_harness (gama_final_test_verify); live harness context resolved at call time."""


def ftv_test_files(harness, root, limit=60):
    """FINAL_TEST_VERIFY_V1: test files in root and root/tests|test (up to 2 levels deep)."""
    h = harness
    _FTV_TEST_RE = h._FTV_TEST_RE
    os = h.os
    _out = []
    try:
        _dirs = [root]
        for _sub in ("tests", "test", "testing"):
            _d = os.path.join(root, _sub)
            if os.path.isdir(_d):
                _dirs.append(_d)
        for _d in _dirs:
            try:
                for _f in sorted(os.listdir(_d)):
                    if _FTV_TEST_RE.match(_f) and os.path.isfile(os.path.join(_d, _f)):
                        _out.append(os.path.join(_d, _f))
            except Exception:
                continue
            if len(_out) > limit:
                return _out
        # FTV_DEEP_TESTS_V1: tests/unit/test_x.py, tests/api/test_y.py (dublje od roota)
        for _sub in ("tests", "test", "testing"):
            _base = os.path.join(root, _sub)
            if not os.path.isdir(_base):
                continue
            for _dir, _dirs, _files in os.walk(_base):
                _dirs[:] = [_x for _x in _dirs if _x not in ("__pycache__", ".venv", "venv", "node_modules", ".git")]
                if os.path.relpath(_dir, _base).count(os.sep) >= 2:
                    _dirs[:] = []
                for _f in _files:
                    if _FTV_TEST_RE.match(_f):
                        _out.append(os.path.join(_dir, _f))
                if len(_out) > limit:
                    return _out
        return _out
    except Exception:
        return _out


def ftv_run(harness, argv, cwd, label, lang, timeout, env_extra=None):
    """FINAL_TEST_VERIFY_V1: run the command and return the standard result (no exceptions)."""
    h = harness
    _re = h._re
    os = h.os
    subprocess = h.subprocess
    time = h.time
    _env = dict(os.environ)
    _env["PYTHONDONTWRITEBYTECODE"] = "1"
    _env["CI"] = "1"
    # FTV_ENV_V1 (2026-12-01): the service could run without HOME -> go was failing on "build cache
    # is required" (lazni test pad). Uvijek obezbijedi HOME/XDG_CACHE_HOME/GOCACHE.
    if not _env.get("HOME"):
        _env["HOME"] = os.path.expanduser("~") or "~"
    _env.setdefault("XDG_CACHE_HOME", os.path.join(_env["HOME"], ".cache"))
    if not _env.get("GOCACHE"):
        _env["GOCACHE"] = os.path.join("/tmp", "gocache-ftv")
    try:
        os.makedirs(_env["GOCACHE"], exist_ok=True)
    except Exception:
        pass
    _env.pop("PYTEST_ADDOPTS", None)
    if isinstance(env_extra, dict):
        _env.update({str(k): str(v) for k, v in env_extra.items()})
    _t0 = time.time()
    _pr = None
    try:
        _pr = subprocess.Popen(argv, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                               text=True, env=_env, start_new_session=True)
        try:
            _so, _se = _pr.communicate(timeout=int(timeout))
        except subprocess.TimeoutExpired:
            try:
                import signal as _sig
                os.killpg(os.getpgid(_pr.pid), _sig.SIGKILL)
            except Exception:
                try:
                    _pr.kill()
                except Exception:
                    pass
            try:
                _pr.communicate(timeout=5)
            except Exception:
                pass
            return {"ok": False, "timeout": True, "cmd": label, "lang": lang, "rc": None,
                    "out": "timeout %ds" % int(timeout), "n_files": 0, "sec": int(timeout)}
    except Exception as _e:
        return {"ok": False, "cmd": label, "lang": lang, "rc": None,
                "out": "greska: %s" % str(_e)[:200], "n_files": 0, "sec": round(time.time() - _t0, 2)}
    _out = ((_so or "") + (("\n" + _se) if _se else "")).strip()
    _rcv = int(_pr.returncode)
    _infra = bool(_re.search(r"(?i)(failed to download|no matching package|could not resolve host|"
                             r"network is unreachable|dial tcp|proxyconnect|ENOTFOUND|EAI_AGAIN|"
                             r"tls handshake|module lookup disabled|missing go\.sum entry|"
                             r"build cache is required|GOCACHE is not defined|"
                             r"go: downloading|npm ERR! (?:network|code E))", _out))
    if _rcv != 0 and _infra and not _re.search(r"(--- FAIL|\bFAILED\b|AssertionError)", _out):
        return {"ok": None, "skipped": "infra", "cmd": label, "lang": lang, "rc": _rcv,
                "out": _out[-600:], "n_files": 0, "sec": round(time.time() - _t0, 2)}
    _neg_hard = bool(_re.search(r"(?i)(--- FAIL|^\s*FAIL\b|panic:|not ok \d|errors during collection|"
                                r"no tests ran|\b[1-9]\d*\s+failed\b|^\s*[1-9]\d*\s+errors?\s*(?:,|$|in\b))", _out, _re.M))
    _neg_soft = bool(_re.search(r"(?i)(traceback \(most recent call last\)|AssertionError|SyntaxError)", _out))
    _okr = (_rcv == 0) and not _neg_hard and not (_rcv != 0 and _neg_soft)
    return {"ok": _okr, "cmd": label, "lang": lang, "rc": _rcv,
            "out": _out[-1200:], "n_files": 0, "sec": round(time.time() - _t0, 2)}


def ftv_failures(harness, out_text):
    """Izvuci skup palih testova iz pytest -q izlaza (FAILED/ERROR linije)."""
    h = harness
    _re = h._re
    _f = set()
    try:
        for _l in str(out_text or "").splitlines():
            _m = _re.match(r"^(FAILED|ERROR)\s+(\S+)", _l.strip())
            if _m:
                _f.add(_m.group(2))
    except Exception:
        pass
    return _f


def ftv_baseline(harness, abs_dir, py, rel_list, timeout=150):
    """FTV_BASELINE_DELTA_V1 (2026-12-12, proof pytest-5413: 8 arbitrary test files
    gave rc=1 because SOME FAIL ALREADY ON BASE -> the harness falsely reported "not fixed",
    even though the target test was green).

    Returns (set_of_failed_on_base, bool_success). Does git stash -> pytest -> stash pop.
    If stash isn't possible (dirty/conflict), returns (None, False) and touches nothing.
    """
    h = harness
    _ftv_failures = h._ftv_failures
    _ftv_run = h._ftv_run
    _re = h._re
    log = h.log
    os = h.os
    subprocess = h.subprocess
    try:
        _gd = os.path.join(abs_dir, ".git")
        if not os.path.isdir(_gd):
            return None, False
        _st = subprocess.run(["git", "stash", "push", "-u", "-q"], cwd=abs_dir,
                             capture_output=True, text=True, timeout=120)
        if _st.returncode != 0:
            return None, False
        try:
            _argv = [py, "-m", "pytest", "-q", "-p", "no:cacheprovider", "--maxfail=40"] + list(rel_list)
            _r = _ftv_run(_argv, abs_dir, "pytest baseline", "python", timeout)
            return _ftv_failures(_r.get("out")), True
        finally:
            try:
                _pop = subprocess.run(["git", "stash", "pop", "-q"], cwd=abs_dir,
                                      capture_output=True, text=True, timeout=120)
                if _pop.returncode != 0:
                    _ap = subprocess.run(["git", "stash", "apply", "-q"], cwd=abs_dir,
                                         capture_output=True, text=True, timeout=120)
                    log("FTV_STASH_RESTORE_V1: pop rc=%s -> apply rc=%s %s" % (
                        _pop.returncode, _ap.returncode, (str(_ap.stderr or ""))[:100]), "warn")
                    if _ap.returncode == 0:
                        subprocess.run(["git", "stash", "drop", "-q"], cwd=abs_dir,
                                       capture_output=True, text=True, timeout=60)
                    else:
                        log("FTV_STASH_RESTORE_V1: PATCH MOZDA NIJE VRACEN (git stash list!)", "error")
            except Exception as _re:
                log("FTV_STASH_RESTORE_V1 skip: %s" % str(_re)[:90], "warn")
    except Exception as _be:
        try:
            log("FTV_BASELINE_DELTA_V1 skip: %s" % str(_be)[:90], "warn")
        except Exception:
            pass
        return None, False


def ftv_project_root(harness, start):
    """FTV_ROOT_WALK_V1: iz src/ podigni se do korijena projekta (max 4 nivoa)."""
    h = harness
    os = h.os
    try:
        _d = os.path.abspath(str(start or "."))
        _markers = ("go.mod", "package.json", "Cargo.toml", "pyproject.toml", "setup.cfg",
                    "pytest.ini", "tox.ini", "setup.py", "requirements.txt", "Makefile")
        _s = _d
        for _ in range(4):
            if any(os.path.isfile(os.path.join(_s, _m)) for _m in _markers):
                return _s
            if os.path.isdir(os.path.join(_s, "tests")) or os.path.isdir(os.path.join(_s, "test")):
                return _s
            _up = os.path.dirname(_s)
            if _up == _s:
                break
            _s = _up
        return _d
    except Exception:
        return os.path.abspath(str(start or "."))


def ftv_agent_full_run(harness, traj):
    """FTV_TRUST_FULL_RUN_V1: the agent ran the ENTIRE suite after the last write and it's green.

    Returns (cmd, out) or None. Doesn't trust subsets (`-k`, `::`, a specific file) or masked.
    """
    h = harness
    _FTV_FULL_RUN_RE = h._FTV_FULL_RUN_RE
    _last_write_idx = h._last_write_idx
    _re = h._re
    try:
        _w = _last_write_idx(traj)
        if _w < 0:
            return None
        for _t in (traj or [])[_w + 1:]:
            if not isinstance(_t, dict) or not _t.get("ok"):
                continue
            _tn = str(_t.get("tool") or "")
            if _tn not in ("run", "shell", "bash", "test_run"):
                continue
            _c = str((_t.get("args") or {}).get("cmd") or (_t.get("args") or {}).get("command") or "").strip()
            # `test_run` without a command = project test runner (full suite)
            _is_full = (_tn == "test_run" and not _c)
            if not _is_full:
                if not _c or _re.search(r"(?:^|\s)(-k|::|--lf|--ff)\b", _c):
                    continue
                if not _FTV_FULL_RUN_RE.search(_c):
                    continue
            _o = str(_t.get("out_tail_n") or _t.get("out") or _t.get("out_tail") or "")
            _rc = _t.get("rc")
            _mrc = _re.search(r"(?im)^\s*rc=(\d+)\s*$", _o)
            if _mrc:
                try:
                    _rc = int(_mrc.group(1))
                except Exception:
                    pass
            if _rc not in (None, 0):
                continue
            if _re.search(r"(?i)(\b[1-9]\d*\s+failed\b|--- FAIL|^\s*FAIL\b|panic:|not ok \d|no tests ran)", _o, _re.M):
                continue
            if not _re.search(r"(?i)(\b\d+\s+passed\b|\bok\s+[\w./-]+\s|\ball tests passed\b|\bsuccess\b)", _o):
                continue
            return ((_c or "test_run")[:200], _o[-400:])
        return None
    except Exception:
        return None


def ftv_none(harness, reason, sid=None):
    """FTV_NONE_LOG_V1 (2026-12-12, audit V3: 21 silent `return None` in _final_test_verify;
    for 5413 no log at all -> it wasn't known why there was no verification)."""
    h = harness
    log = h.log
    try:
        log("FTV_NONE: %s sid=%s" % (str(reason)[:80], str(sid or "")[:30]), "warn")
    except Exception:
        pass
    return None


