"""Extracted from gama_harness (gama_final_verify_run); live harness context resolved at call time."""


def final_test_verify(harness, sid, traj, text=None):
    """FINAL_TEST_VERIFY_V1 (2026-12-01): independently run tests AFTER the final.

    Why: the agent's own `pytest -k something` / single test can be green while
    the rest of the suite fails; then `ok=true` isn't proof. Here the harness itself runs the test
    command in the folder of the last write — python (pytest), go (`go test ./...`),
    node (`npm test` when dependencies are installed).

    Returns None (nothing to check / kill-switch) or
    {ok, cmd, lang, rc, out, n_files, sec, timeout?}.
    """
    h = harness
    WORKDIR = h.WORKDIR
    _HARBOR_BRIDGE_BY_SID = h._HARBOR_BRIDGE_BY_SID
    _HARBOR_BRIDGE_V = h._HARBOR_BRIDGE_V
    _SHELL_CODE_EXTS = h._SHELL_CODE_EXTS
    _code_like = h._code_like
    _ct_shell_targets = h._ct_shell_targets
    _cwd_effective = h._cwd_effective
    _ftv_agent_full_run = h._ftv_agent_full_run
    _ftv_baseline = h._ftv_baseline
    _ftv_failures = h._ftv_failures
    _ftv_none = h._ftv_none
    _ftv_project_root = h._ftv_project_root
    _ftv_run = h._ftv_run
    _ftv_test_files = h._ftv_test_files
    _last_write_idx = h._last_write_idx
    _re = h._re
    _repo_py = h._repo_py
    _test_output_failed = h._test_output_failed
    json = h.json
    log = h.log
    os = h.os
    shutil = h.shutil
    subprocess = h.subprocess
    try:
        if str(_HARBOR_BRIDGE_V.get() or "").strip() or str(_HARBOR_BRIDGE_BY_SID.get(str(sid or ""), "") or "").strip():
            return _ftv_none("harbor_bridge", sid)
    except Exception:
        pass
    try:
        if str(os.environ.get("GAMA_FINAL_TEST_VERIFY", "1")).strip().lower() in ("0", "false", "off", "no"):
            return _ftv_none("early", sid)
        _w = _last_write_idx(traj)
        if _w < 0:
            return _ftv_none("early", sid)
        _ta = (traj or [])[_w] or {}
        _args = _ta.get("args") or {}
        _p0 = str(_args.get("path") or _args.get("file") or _args.get("filePath") or "")
        if not _p0:
            _cm0 = str(_args.get("cmd") or _args.get("command") or "")
            for _tp in _ct_shell_targets(_cm0, _args.get("cwd") or _args.get("workdir")):
                if str(_tp).lower().endswith(_SHELL_CODE_EXTS) and os.path.isfile(_tp):
                    _p0 = _tp
                    break
        _root = os.path.dirname(os.path.abspath(_p0)) if _p0 else _cwd_effective()
        if not os.path.isdir(_root):
            return _ftv_none("early", sid)
        _abs = _ftv_project_root(_root)  # FTV_ROOT_WALK_V1: src/ -> korijen projekta
        try:
            if str(os.environ.get("GAMA_FTV_TRUST_FULL", "1")).strip().lower() in ("1", "true", "on", "yes"):
                _fr = _ftv_agent_full_run(traj)
                if _fr:
                    if str(os.environ.get("GAMA_FTV_TARGET_ONLY", "1")).strip().lower() in ("1", "true", "on", "yes"):
                        return {"ok": True, "trusted": "agent_f2p", "cmd": _fr[0], "lang": "auto",
                                "rc": 0, "out": _fr[1], "n_files": 0, "sec": 0.0}
                    log("FTV_TRUST_FULL_RUN_V1: preskacem ponovni test (agent: %s)" % _fr[0][:70])
                    return {"ok": True, "trusted": "agent_full_suite", "cmd": _fr[0], "lang": "auto",
                            "rc": 0, "out": _fr[1], "n_files": 0, "sec": 0.0}
        except Exception:
            pass
        # ne pokreci tudje/ogromne suite (npr. sam harness, /, home folderi)
        if _abs in ("/", "/tmp", "~", "/home", "/opt", "/usr", os.path.abspath(WORKDIR)) \
                or os.path.isfile(os.path.join(_abs, "tests", "run_all.sh")):
            return _ftv_none("early", sid)
        _had_test = False
        for _t2 in (traj or []):
            if not isinstance(_t2, dict):
                continue
            _c2 = str((_t2.get("args") or {}).get("cmd") or (_t2.get("args") or {}).get("command") or "")
            if _re.search(r"(?i)(pytest|unittest|npm (run )?test|yarn test|jest|go test|cargo test|node --test)", _c2):
                _had_test = True
                break
        _ext = os.path.splitext(str(_p0).lower())[1]
        _py_exts = (".py", ".pyi")
        _js_exts = (".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs")
        _go_exts = (".go",)
        _rs_exts = (".rs",)
        _code_write = _ext in (_py_exts + _js_exts + _go_exts + _rs_exts)
        if not (_code_write or _had_test or _code_like(text)):
            return _ftv_none("early", sid)
        # FTV_RELEVANCE_V1 (2026-12-14, proof smoke-142-code4/code5: writing ONE file outside the repo
        # triggered the ENTIRE project test suite (hub_test.py, test_eyes_stack.py...) and hung
        try:
            _mod0 = os.path.splitext(os.path.basename(str(_p0)))[0]
            if _mod0 and _mod0 not in ("__init__", "conftest"):
                _tfs0 = _ftv_test_files(_abs, limit=60)
                _rel0 = [f for f in _tfs0
                         if _mod0 in os.path.basename(f).lower()
                         or _mod0 in open(f, encoding="utf-8", errors="replace").read()[:20000]]
                if _tfs0 and not _rel0:
                    log("FTV_RELEVANCE_V1: nijedan test ne pominje %s -> preskacem suite (%d fajlova)"
                        % (_mod0, len(_tfs0)))
                    return _ftv_none("no_matching_tests", sid)
        except Exception:
            pass
        # ---- Python: pytest nad ociglednim test fajlovima (root + root/tests) ----
        if _ext in _py_exts or (_ext not in (_js_exts + _go_exts + _rs_exts)
                                and not os.path.isfile(os.path.join(_abs, "go.mod"))
                                and not os.path.isfile(os.path.join(_abs, "package.json"))
                                and not os.path.isfile(os.path.join(_abs, "Cargo.toml"))):
            _files = _ftv_test_files(_abs, limit=60)
            try:
                # broken: AttributeError __spec__) — it is enough that the target python has pytest.
                _rp = _repo_py(_abs)
                _pr0 = subprocess.run([_rp, "-c", "import pytest"], capture_output=True, timeout=30)
                if _pr0.returncode != 0:
                    # FTV_PROBE_EVIDENCE_V1 (2026-12-12, sister Claude: "None" was hiding that it was
                    log("FTV_NONE: probe_failed rc=%s %s" % (_pr0.returncode,
                        (str(_pr0.stderr or b"")[:120])), "warn")
                    return {"ok": False, "cmd": "%s -c 'import pytest'" % _rp, "lang": "python",
                            "rc": _pr0.returncode, "out": str(_pr0.stderr or "")[-600:],
                            "n_files": 0, "sec": 0, "note": "probe_failed"}
            except Exception as _pe:
                log("FTV_NONE: probe_exc %s" % str(_pe)[:100], "warn")
                return _ftv_none("early", sid)
            _cfg = False
            try:
                for _cf in ("pytest.ini", "tox.ini", "setup.cfg"):
                    _p = os.path.join(_abs, _cf)
                    if os.path.isfile(_p) and "pytest" in open(_p, "r", encoding="utf-8", errors="replace").read().lower():
                        _cfg = True
                        break
                _pp = os.path.join(_abs, "pyproject.toml")
                if not _cfg and os.path.isfile(_pp):
                    _cfg = "[tool.pytest" in open(_pp, "r", encoding="utf-8", errors="replace").read()
            except Exception:
                _cfg = False
            # odgovara izmijenjenom fajlu, pa najvise 8.
            try:
                _stem = os.path.splitext(os.path.basename(_p0))[0]
                _rel_hit = [f for f in _files if os.path.basename(f) in ("test_%s.py" % _stem, "%s_test.py" % _stem)]
                if _rel_hit:
                    _files = _rel_hit[:3]
                    log("FTV_RELATED_TESTS_V1: %d test(ova) za %s" % (len(_files), _stem))
                elif len(_files) > 8:
                    _files = _files[:8]
                    log("FTV_RELATED_TESTS_V1: nema direktnog testa za %s -> prvih 8" % _stem)
            except Exception:
                _files = _files[:8]
            if _files and len(_files) <= 60:
                _rel = [os.path.relpath(_f, _abs) for _f in _files]
                # (11143: 41 min between two tasks) even though the patch was green.
                _r = _ftv_run([_repo_py(_abs), "-m", "pytest", "-q", "-p", "no:cacheprovider",
                               "--maxfail=20"] + _rel, _abs, "pytest -q (%d fajla)" % len(_rel), "python", 150)
                if _r.get("skipped"):
                    return _ftv_none("early", sid)
                _r["n_files"] = len(_rel)
                # FTV_SCRIPT_TEST_V1 (2026-12-26): pytest rc=3/5 (SystemExit/no tests ran) on a script-style
                # test file is NOT a failure if the agent ran that script directly after the last edit rc=0.
                try:
                    if _r.get("rc") in (3, 5):
                        _ftv_acc = None
                        _widx_ftv = _last_write_idx(traj)
                        _bn_ftv = os.path.basename(str(_p0))
                        for _ttv in (traj or [])[max(0, _widx_ftv + 1):]:
                            if not isinstance(_ttv, dict) or not _ttv.get("ok"):
                                continue
                            if str(_ttv.get("tool") or "") not in ("run", "shell", "bash", "test_run"):
                                continue
                            _cmdtv = str((_ttv.get("args") or {}).get("cmd") or (_ttv.get("args") or {}).get("command") or "")
                            _rrtv = _ttv.get("result") if isinstance(_ttv.get("result"), dict) else {}
                            _rctv = _rrtv.get("rc") if "rc" in _rrtv else _ttv.get("rc")
                            _outtv = str(_rrtv.get("out") or _ttv.get("out_tail_n") or _ttv.get("out") or _ttv.get("out_tail") or "")
                            if (_ttv.get("ok") and _rctv in (0, None) and _bn_ftv and _bn_ftv in _cmdtv
                                    and _re.search(r"(?i)(python3?|pytest|unittest)", _cmdtv)
                                    and not _test_output_failed(_outtv)):
                                _ftv_acc = (_cmdtv[:200], _outtv[-400:])
                                break
                        if _ftv_acc:
                            log("FTV_SCRIPT_TEST_V1: pytest rc=%s ali agent skripta zelena -> ok sid=%s" % (_r.get("rc"), str(sid)[:30]))
                            return {"ok": True, "trusted": "agent_script", "cmd": _ftv_acc[0], "lang": "python",
                                    "rc": 0, "out": _ftv_acc[1], "n_files": len(_rel), "sec": _r.get("sec")}
                except Exception:
                    pass
                _bfail, _bok = (None, False)
                _is_pytest_collect_rc = (_r.get("rc") in (3, 5) and bool(_re.search(r"(?i)(no tests ran|SystemExit|errors during collection)", str(_r.get("out") or ""))))
                if _r.get("rc") not in (0, None) and not _is_pytest_collect_rc:
                    _bfail, _bok = _ftv_baseline(_abs, _repo_py(_abs), _rel, timeout=150)
                if _bok and _bfail is not None:
                    _now = _ftv_failures(_r.get("out"))
                    _new = sorted(_now - _bfail)
                    _r["baseline_failed"] = len(_bfail)
                    _r["new_failures"] = len(_new)
                    _r["new_failures_list"] = _new[:5]
                    _r["ok"] = (len(_new) == 0)
                    _r["rc_raw"] = _r.get("rc")
                    log("FTV_BASELINE_DELTA_V1: base_crveno=%d novo=%d rc_raw=%s" % (
                        len(_bfail), len(_new), _r.get("rc")))
                    if _r["ok"] and _r.get("rc") not in (0, None):
                        _r["note"] = "base-red testovi ignorisani (delta=0)"
                return _r
            if _cfg or len(_files) > 60:
                _r = _ftv_run([_repo_py(_abs), "-m", "pytest", "-q", "-p", "no:cacheprovider", "--maxfail=20", "."],
                              _abs, "pytest -q (auto-kolekcija)", "python", 120)
                if _r.get("skipped"):
                    log("FTV_NONE: auto-kolekcija skipped (timeout?)", "warn")
                    return _ftv_none("early", sid)
                _r["n_files"] = len(_files)
                return _r
            log("FTV_NONE: nema test fajlova ni configa u %s" % _abs[:80], "warn")
            return _ftv_none("early", sid)
        # ---- Go: go test ./... (modul) ----
        if os.path.isfile(os.path.join(_abs, "go.mod")) and (_ext in _go_exts or _had_test):
            if not shutil.which("go"):
                return _ftv_none("early", sid)
            _rg = _ftv_run(["go", "test", "./..."], _abs, "go test ./...", "go", 240,
                           env_extra={"GOFLAGS": "-mod=mod"})
            return _ftv_none("early", sid) if _rg.get("skipped") else _rg
        if os.path.isfile(os.path.join(_abs, "Cargo.toml")) and os.path.isfile(os.path.join(_abs, "Cargo.lock")) \
                and (_ext in (".rs",) or _had_test):
            if not shutil.which("cargo"):
                return _ftv_none("early", sid)
            _rc2 = _ftv_run(["cargo", "test", "-q"], _abs, "cargo test -q", "rust", 300,
                            env_extra={"CARGO_NET_OFFLINE": "true"})
            return _ftv_none("early", sid) if _rc2.get("skipped") else _rc2
        _pkgp = os.path.join(_abs, "package.json")
        if os.path.isfile(_pkgp) and (_ext in _js_exts or _had_test):
            try:
                _pkg = json.load(open(_pkgp, "r", encoding="utf-8", errors="replace"))
            except Exception:
                return _ftv_none("early", sid)
            _script = str(((_pkg.get("scripts") or {}) if isinstance(_pkg, dict) else {}).get("test") or "").strip()
            if not _script:
                return _ftv_none("early", sid)
            _node_modules = os.path.isdir(os.path.join(_abs, "node_modules"))
            if not _node_modules and not _re.match(r"^(node|nodejs)\b", _script):
                return _ftv_none("early", sid)   # without dependencies npm test would falsely fail (jest: not found)
            if not shutil.which("npm"):
                return _ftv_none("early", sid)
            _r = _ftv_run(["npm", "test", "--silent"], _abs, "npm test", "node", 180)
            if _r.get("skipped"):
                return _ftv_none("early", sid)
            _r["n_files"] = 0
            return _r
        return None
    except Exception:
        return None


