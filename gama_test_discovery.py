"""Extracted from gama_harness (gama_test_discovery); live harness context resolved at call time."""


def repo_loop_state(harness, traj):
    """(idx, rc, tail) of the last test command in the trajectory."""
    h = harness
    _RE_TEST_CMD = h._RE_TEST_CMD
    _i, _rc, _tail = -1, None, ""
    for _k, _t in enumerate(traj or []):
        if not isinstance(_t, dict):
            continue
        _tn = str(_t.get("tool") or "")
        if _tn not in ("run", "shell", "bash", "exec", "gamashell", "sandbox_shell", "test_run"):
            continue
        _a = _t.get("args") or {}
        _c = str(_a.get("cmd") or _a.get("command") or "")
        if _tn == "test_run" or _RE_TEST_CMD.search(_c):
            _i = _k
            _rc = _t.get("rc")
            _tail = str(_t.get("out_tail_n") or _t.get("out_tail") or "")
    return _i, _rc, _tail


def tests_for_path(harness, repo, path, limit=3):
    """REGRESSION_GUARD_V1 (2026-12-02): visible test files for ONE modified file."""
    h = harness
    os = h.os
    try:
        if not repo or not path:
            return []
        _stem = os.path.basename(str(path))[:-3] if str(path).endswith(".py") else ""
        if not _stem:
            return []
        _d = os.path.dirname(os.path.relpath(path, repo)) if os.path.isabs(path) else os.path.dirname(str(path))
        _out = []
        for _c in ("%s/test_%s.py" % (_d, _stem), "%s/tests/test_%s.py" % (_d, _stem),
                   "tests/test_%s.py" % _stem, "testing/test_%s.py" % _stem,
                   "test/test_%s.py" % _stem):
            _rel = _c.lstrip("./")
            if os.path.isfile(os.path.join(repo, _rel)) and _rel not in _out:
                _out.append(_rel)
        try:
            _skipd = {".git", ".hg", ".venv", "venv", "node_modules", "__pycache__", "build",
                      "dist", "dist_sync", "research", "_changes", ".mypy_cache", ".tox",
                      "site-packages", "target", "vendor",
                      # TESTS_GLOB_ORDER_V2: dokumentacija/primjeri nisu regresioni testovi —
                      "doc", "docs", "examples", "example"}
            _want = ("test_%s" % _stem).lower()
            _hits, _seen = [], 0
            for _root, _dirs, _files in os.walk(repo):
                _depth = _root[len(repo):].count(os.sep)
                if _depth >= 4:
                    _dirs[:] = []
                _dirs[:] = [d for d in _dirs if d not in _skipd and not d.startswith(".")]
                for _fn in _files:
                    if _want in _fn.lower() and _fn.endswith(".py"):
                        _hits.append(os.path.join(_root, _fn))
                        if len(_hits) >= 20:
                            break
                    _seen += 1
                    if _seen > 4000:
                        break
                if len(_hits) >= 20 or _seen > 4000:
                    break
            def _pref(_h):
                _r = os.path.relpath(_h, repo).replace(os.sep, "/").lower()
                if _r.startswith(("doc/", "docs/", "examples/", "example/")):
                    return 2
                if "/testing/" in _r or _r.startswith("testing/") or "/tests/" in _r or _r.startswith("tests/"):
                    return 0
                return 1
            _hits.sort(key=_pref)
            for _hit in _hits[:2]:
                _rel = os.path.relpath(_hit, repo)
                if _rel not in _out:
                    _out.append(_rel)
        except Exception:
            pass
        try:
            _rp = os.path.relpath(path, repo) if os.path.isabs(path) else str(path)
            _parts = [x for x in os.path.dirname(_rp).split(os.sep) if x and x not in ("src", "lib")]
            _mod = ".".join(_parts + [_stem]) if _parts else _stem
            _names = {_mod, "%s.%s" % (_parts[0], _stem) if _parts else _stem}
            _gl_hits = []
            try:
                import time as _tt_g
                _tg0 = _tt_g.time()
                _gseen = 0
                _skipg = {".git", ".hg", ".venv", "venv", "node_modules", "__pycache__", "build",
                          "dist", "dist_sync", "research", "_changes", ".mypy_cache", ".tox",
                          "site-packages", "target", "vendor", "doc", "docs", "examples", "example"}
                for _gr, _gd, _gf in os.walk(repo):
                    if (_tt_g.time() - _tg0) > 1.5 or _gseen > 4000 or len(_gl_hits) >= 4000:
                        break
                    if _gr[len(repo):].count(os.sep) >= 4:
                        _gd[:] = []
                    _gd[:] = [d for d in _gd if d not in _skipg and not d.startswith(".")]
                    for _fn in _gf:
                        _gseen += 1
                        if _fn.startswith("test_") and _fn.endswith(".py"):
                            _gl_hits.append(os.path.join(_gr, _fn))
            except Exception:
                _gl_hits = []
            for _t in _gl_hits[:4000]:
                _rel = os.path.relpath(_t, repo)
                if _rel in _out:
                    continue
                try:
                    _txt = open(_t, encoding="utf-8", errors="replace").read()
                except Exception:
                    continue
                if any(("import " + _n) in _txt or ("from " + _n) in _txt for _n in _names):
                    _out.append(_rel)
                if len(_out) >= limit:
                    break
        except Exception:
            pass
        return _out[:limit]
    except Exception:
        return []


def pytest_failures(harness, repo, files, timeout=90):
    """Run pytest over the given files; return (rc, [FAILED ...], tail)."""
    h = harness
    os = h.os
    subprocess = h.subprocess
    sys = h.sys
    try:
        _mark = os.path.join("/tmp/swebench", "meta", os.path.basename(os.path.abspath(repo)) + ".py")
        _py = ""
        if os.path.isfile(_mark):
            try:
                _py = open(_mark, encoding="utf-8").read().strip()
            except Exception:
                _py = ""
        if not _py or not os.path.isfile(_py):
            _py = os.environ.get("GAMA_REGRESSION_PY") or sys.executable
        _cmd = [_py, "-m", "pytest", "-q", "--tb=no", "-rf", "-p", "no:cacheprovider"] + list(files)
        _env = dict(os.environ)
        _env["PYTHONPATH"] = os.pathsep.join([repo] + ([os.path.join(repo, "src")] if os.path.isdir(os.path.join(repo, "src")) else []) + ([_env["PYTHONPATH"]] if _env.get("PYTHONPATH") else []))
        _env["PYTHONDONTWRITEBYTECODE"] = "1"
        _pr = subprocess.run(_cmd, cwd=repo, capture_output=True, text=True, timeout=timeout, env=_env)
        _out = (_pr.stdout or "") + "\n" + (_pr.stderr or "")
        _fails = []
        for _ln in _out.splitlines():
            _ln = _ln.strip()
            if _ln.startswith("FAILED ") or _ln.startswith("ERROR "):
                _fails.append(_ln[:160])
        _tail = "\n".join([x for x in _out.strip().splitlines() if x.strip()][-3:])[:300]
        return _pr.returncode, _fails[:8], _tail
    except Exception as _e:
        return -1, [], str(_e)[:160]


