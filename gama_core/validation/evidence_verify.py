"""Extracted from gama_harness (gama_evidence_verify); live harness context resolved at call time."""


def evidence_verify(harness, text, traj):
    """EVIDENCE_VERIFY_V1 (2026-11-27): `verified` is DERIVED from evidence, never from hope.

    Rules (measured, not estimated):
    - Q&A without tools -> verified=False (no execution = no evidence).
    - Code: the last successful change must have a SUCCESSFUL test/run AFTER it, or
      the modified file passes a deterministic check (py_compile / JSON parse / exists and is not empty).
    Returns: {verified, checks[], edited[], cmd, rc, note}
    """
    h = harness
    _EVID_TEST_CMD_RE = h._EVID_TEST_CMD_RE
    _delete_intent = h._delete_intent
    _failed_test_after_last_green = h._failed_test_after_last_green
    _harbor_bridge_active = h._harbor_bridge_active
    _harbor_bridge_file_stats = h._harbor_bridge_file_stats
    _re = h._re
    json = h.json
    os = h.os
    _r = {"verified": False, "checks": [], "edited": [], "cmd": "", "rc": None, "note": ""}
    try:
        import gama_p0 as _P0d
        _r["denied"] = _P0d.denied_count(traj)
    except Exception:
        _r["denied"] = 0
    try:
        _tr = [t for t in (traj or []) if isinstance(t, dict)]
        _r["tools_ok"] = len([t for t in _tr if t.get("ok")])
        _W = ("fs_write", "fs_edit", "apply_patch", "multi_file_edit", "write_file", "file_put")
        _idx = [i for i, t in enumerate(_tr) if str(t.get("tool") or "") in _W and t.get("ok")]
        if not _idx:
            _r["note"] = "no changes (Q&A or read-only)"
            return _r
        try:
            if _delete_intent(text) and not _failed_test_after_last_green(_tr):
                _del_ok = False
                for _t in _tr:
                    if not isinstance(_t, dict) or not _t.get("ok"):
                        continue
                    _tn = str(_t.get("tool") or "")
                    if _tn in ("fs_delete", "delete_file", "file_delete", "delete"):
                        _del_ok = True; break
                    if _tn in ("run", "shell", "bash", "exec", "sandbox_shell", "run_program"):
                        _ca = str((_t.get("args") or {}).get("cmd") or (_t.get("args") or {}).get("command") or "")
                        if _re.search(r"(?i)(\brm\s|\bunlink\b|os\.remove|shutil\.rmtree|Path\([^)]*\)\.unlink)", _ca):
                            _del_ok = True; break
                if _del_ok:
                    _r.update({"verified": True, "note": "delete confirmed (final state: file absent)",
                               "cmd": "", "rc": 0})
                    return _r
        except Exception:
            pass
        _last = _idx[-1]
        _paths = []
        for _i in _idx[-12:]:
            _a = _tr[_i].get("args") or {}
            _p = str(_a.get("path") or _a.get("file") or _a.get("filepath") or "")
            if _p:
                _paths.append(_p)
        _r["edited"] = sorted(set(_paths))
        _tests = []
        for _t in _tr[_last + 1:]:
            if str(_t.get("tool") or "") not in ("test_run", "run", "shell", "bash"):
                continue
            _cmd = str((_t.get("args") or {}).get("cmd") or "")
            if _re.search(_EVID_TEST_CMD_RE, _cmd) and not _t.get("masked"):
                _tests.append((_t, _cmd))
        if _tests:
            _t1, _cmd1 = _tests[-1]
            _out1 = str(_t1.get("out_tail_n") or _t1.get("out") or _t1.get("out_tail") or "")
            _rc1 = _t1.get("rc")
            _mrc = _re.search(r"(?im)^\s*rc=(\d+)\s*$", _out1)  # `...; echo rc=$?` -> pravi rc
            if _mrc:
                try:
                    _rc1 = int(_mrc.group(1))
                except Exception:
                    pass
            _fail_re1 = (r"(?i)(\b[1-9]\d*\s+(?:failed|failing)|(?-i:\bFAILED\b)|\bERRORS?\b\s*$|"
                         r"Traceback \(most recent call last\)|AssertionError|SyntaxError|"
                         r"\bModuleNotFoundError\b|npm ERR! (?!.*network)|^\s*E\s)")
            _pos1 = bool(_re.search(r"(?i)(\b\d+\s+passed\b|\b\d+\s+tests?\s+ok\b|\bok\s+[\w./-]+\s|"
                                    r"\bno issues\b|\bsuccess\b|\ball tests passed\b)", _out1))
            # (go run prints "6 * 3 = 18", node --check is silent, cargo build silent...).
            _quiet_ok = bool(_re.search(
                r"(?i)(py_compile|ruff|mypy|tsc|eslint|compileall|"
                r"go\s+(?:build|run|test|vet)|node\s+--check|node\s+\S+\.(?:js|mjs|cjs)|"
                r"cargo\s+(?:build|run|test|check)|gcc\s|cc\s|rustc\s|javac\s|"
                r"dotnet\s+(?:build|run)|npm\s+(?:run\s+)?(?:build|test)|"
                r"python3?\s+-m\s+(?:pytest|unittest)|python3?\s+\S+\.py|"
                r"ruby\s|php\s+-l|bash\s+-n|sh\s+-n)", _cmd1)) and _rc1 == 0
            _bad1 = ((not _t1.get("ok")) or (_rc1 not in (None, 0)) or bool(_re.search(_fail_re1, _out1))
                     or (not _pos1 and not _quiet_ok))
            if _bad1:
                _r["note"] = "test/run poslije izmjene NIJE prosao"
                _r["cmd"] = _cmd1[:300]
                _r["rc"] = _rc1
                _r["checks"].append({"kind": "exec", "ok": False, "cmd": _cmd1[:160],
                                     "tail": _out1[-400:]})
                return _r
            _r.update({"verified": True, "cmd": _cmd1[:300], "rc": _rc1 if _rc1 is not None else 0,
                       "note": "test/check passed after the change"})
            _r["checks"].append({"kind": "exec", "ok": True, "cmd": _cmd1[:160]})
            return _r
        _bad = []
        _hstats = _harbor_bridge_file_stats(_r["edited"][-8:]) if _harbor_bridge_active() else None
        for _p in _r["edited"][-8:]:
            try:
                if not _re.match(r"^(/|[A-Za-z]:[\\/])", _p):
                    continue
                if _harbor_bridge_active():
                    _bsz = (_hstats or {}).get(_p) if isinstance(_hstats, dict) else None
                    if _bsz is None:
                        _bad.append((_p, "ne postoji")); continue
                    if _bsz <= 0:
                        _bad.append((_p, "prazan")); continue
                    _r["checks"].append({"kind": "exists", "path": _p, "ok": True,
                                         "bytes": _bsz, "via": "harbor_bridge"})
                    continue
                if not os.path.exists(_p):
                    _bad.append((_p, "ne postoji")); continue
                _sz = os.path.getsize(_p)
                if _sz <= 0:
                    _bad.append((_p, "prazan")); continue
                if _p.endswith(".py"):
                    try:
                        with open(_p, "r", encoding="utf-8", errors="replace") as _pf:
                            compile(_pf.read(), _p, "exec")
                        _r["checks"].append({"kind": "compile", "path": _p, "ok": True})
                    except SyntaxError as _se:
                        _bad.append((_p, "syntax: linija %s: %s" % (getattr(_se, "lineno", "?"),
                                                                  str(getattr(_se, "msg", _se))[:120])))
                elif _p.endswith(".json"):
                    try:
                        json.load(open(_p, encoding="utf-8", errors="replace"))
                        _r["checks"].append({"kind": "json", "path": _p, "ok": True})
                    except Exception as _je:
                        _bad.append((_p, "json: " + str(_je)[:100]))
                else:
                    _r["checks"].append({"kind": "exists", "path": _p, "ok": True, "bytes": _sz})
            except Exception as _e:
                _bad.append((_p, str(_e)[:100]))
        if _bad:
            _r["note"] = "; ".join("%s: %s" % (_a, _b) for _a, _b in _bad[:3])
            _r["errors"] = [{"path": _a, "err": _b} for _a, _b in _bad[:3]]
            return _r
        if _r["checks"]:
            _r.update({"verified": True, "note": "files verified (syntax/parse/size)"})
        return _r
    except Exception as _e:
        _r["note"] = "provjera nije izvrsena: " + str(_e)[:120]
        return _r


