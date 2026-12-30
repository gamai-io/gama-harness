"""Extracted _agent_stop_check (AGENT_STOP_HOOK_V1); live harness context resolved at call time."""


def agent_stop_check(harness, out, text, sid):
    """AGENT_STOP_HOOK_V1 (2026-12-04, Kiro + Claude Code AgentStop): hook that can say
    'no, it's not done — continue, here's why'. Returns (block_reason or "").

    This is the only mechanism that prevents a FALSE 'done' (our rule #0): the hook sees the state
    (diff, tests) and returns a reason. If the hook blocks, the harness runs ONE MORE turn with that reason.
    """
    h = harness
    _UNC_TLS = h._UNC_TLS
    _harbor_bridge_active = h._harbor_bridge_active
    _re = h._re
    _repo_loop_repo_dir = h._repo_loop_repo_dir
    _run_hooks = h._run_hooks
    _test_output_failed = h._test_output_failed
    log = h.log
    os = h.os
    if _harbor_bridge_active(sid):
        return ""  # HARBOR_BRIDGE_V1: container state is in the task container; Harbor verifier decides
    try:
        _UNC_TLS.skip_bad = False
    except Exception:
        pass
    try:
        _tr0 = list((out or {}).get("trajectory") or [])
        _ed0 = [str((_t.get("args") or {}).get("path") or "") for _t in _tr0
                if isinstance(_t, dict) and _t.get("ok")
                and str(_t.get("tool") or "") in ("fs_write", "fs_edit", "apply_patch",
                                                   "write_file", "file_put", "multi_file_edit")]
        _ed0 = [p0 for p0 in dict.fromkeys(_ed0) if p0 and p0.endswith(".py")]
        _asks0 = bool(_re.search(r"(?i)(\btest\w*|pytest|provjeri|verifikuj|pokreni test|sa testom)", str(text or "")))
        if _ed0 and not _asks0 and not _repo_loop_repo_dir(text, _tr0):
            _okc0 = True
            for _p1 in _ed0[:8]:
                try:
                    if not (os.path.isfile(_p1) and os.path.getsize(_p1) > 0):
                        _okc0 = False
                        break
                    with open(_p1, "r", encoding="utf-8", errors="replace") as _f1:
                        compile(_f1.read(), _p1, "exec")
                except Exception:
                    _okc0 = False
                    break
            if _okc0:
                log("WRITE_ONLY_PROOF_V1: samostalni fajl(ovi) kompajliraju se -> bez stop-hoka")
                return ""
    except Exception:
        pass
    try:  # APP_BUILD_STOP_OK_V1: app build with written non-empty files + successful check after last edit is done
        import gama_turnplan as _TPsh
        _pls = _TPsh.classify(str(text or ""), sid=str(sid or ""))
        if _pls.get("artifact") == "app" and (out or {}).get("ok") is not False:
            _trs = [t for t in ((out or {}).get("trajectory") or []) if isinstance(t, dict)]
            _we = ("fs_write", "fs_edit", "multi_file_edit", "apply_patch", "file_put", "write_file")
            _li = -1
            _ps = []
            for _ii, _tt in enumerate(_trs):
                if _tt.get("ok") and str(_tt.get("tool") or "") in _we:
                    _li = _ii
                    _a = _tt.get("args") or {}
                    _p = str(_a.get("path") or _a.get("file") or "")
                    if _p:
                        _ps.append(_p)
            _hasf = False
            for _p in _ps[-8:]:
                try:
                    if os.path.isfile(_p) and os.path.getsize(_p) > 0:
                        _hasf = True
                        break
                except Exception:
                    pass
            _checked = any(_tt.get("ok") and str(_tt.get("tool") or "") in
                           ("run", "shell", "bash", "exec", "fs_read", "fs_glob", "fs_grep", "test_run")
                           for _tt in _trs[_li + 1:]) if _li >= 0 else False
            _webapp = any(str(_p).lower().endswith((".html", ".htm", ".css", ".js", ".jsx", ".ts", ".tsx", ".vue", ".svelte"))
                          for _p in _ps[-8:])
            if _hasf and (_checked or _webapp):
                log("APP_BUILD_STOP_OK_V1: %d non-empty fajl(a) + provjera/webapp -> bez stop-hoka" % len(_ps))
                return ""
    except Exception:
        pass
    try:  # DOC_DELIVERABLE_VERIFY_V1 (21.12.2026): .md/.txt/.csv/.json deliverables verified by
        # trazio pytest i pokretao 2. agentski krug + 3x CODE_WORK + PERSIST nudge).
        _trd2 = [t for t in ((out or {}).get("trajectory") or []) if isinstance(t, dict)]
        _we2 = ("fs_write", "fs_edit", "multi_file_edit", "apply_patch", "file_put", "write_file")
        _li2 = -1; _ps2 = []
        for _i2, _t2 in enumerate(_trd2):
            if _t2.get("ok") and str(_t2.get("tool") or "") in _we2:
                _li2 = _i2
                _a2 = _t2.get("args") or {}
                _p2 = str(_a2.get("path") or _a2.get("file") or "")
                if _p2: _ps2.append(_p2)
        _docs2 = [p2 for p2 in _ps2 if p2.lower().endswith((".md", ".txt", ".csv", ".json", ".yaml", ".yml", ".rst", ".log"))]
        if _docs2 and all(os.path.isfile(p2) and os.path.getsize(p2) > 0 for p2 in _docs2):
            _chk2 = any((t2.get("ok") and str(t2.get("tool") or "") in ("run", "shell", "bash", "exec", "fs_read", "fs_glob", "fs_grep", "test_run"))
                        for t2 in _trd2[_li2 + 1:]) if _li2 >= 0 else False
            if _chk2 or not _docs2:
                try: _UNC_TLS.skip_bad = True
                except Exception: pass
                log("DOC_DELIVERABLE_VERIFY_V1: non-code deliverable exists + checked -> bez NASTAVKA")
                return ""
    except Exception:
        pass
    try:
        if str(os.environ.get("GAMA_AGENT_STOP_HOOK", "1")).strip().lower() in ("0", "false", "off", "no"):
            return ""
        # CLAIM_VERIFY_V1 (LangChain PreCompletionChecklist): a 'resolved' claim must have
        try:
            import gama_claim_verify as _GCV
            _cv = _GCV.verify_claim(list((out or {}).get("trajectory") or []), ok=(out or {}).get("ok"))
            try:
                _trj = list((out or {}).get("trajectory") or [])
                _le = _cv.get("last_edit", -1)
                _lt = _cv.get("last_test", -1)
                if not _cv.get("verified") and _le >= 0 and _lt > _le and _cv.get("test_ok") is None:
                    _ltool = _trj[_lt] or {}
                    _lres = _ltool.get("result") if isinstance(_ltool.get("result"), dict) else {}
                    _lrc = _lres.get("rc") if "rc" in _lres else _ltool.get("rc")
                    _ltxt = _GCV._text_of(_ltool)
                    _lrc_ok = (_lrc is None or str(_lrc) == "0")
                    if _ltool.get("ok") is True and _lrc_ok and not _GCV._FAIL_RX.search(_ltxt):
                        _cv["verified"] = True
                        _cv["reason"] = "test_run ok=True poslije zadnje izmjene (strukturni signal)"
            except Exception:
                pass
            if (out or {}).get("ok") and not _cv.get("verified") and _cv.get("last_edit", -1) >= 0:
                try:
                    _txt0 = str(text or "")
                    _asks_test = bool(_re.search(r"(?i)(\btest\w*|pytest|provjeri|verifikuj|"
                                                 r"pokreni test|zelim test|sa testom)", _txt0))
                    _eds = [str(((_t or {}).get("args") or {}).get("path")
                                or ((_t or {}).get("args") or {}).get("file") or "")
                            for _t in (list((out or {}).get("trajectory") or []))
                            if str((_t or {}).get("tool") or "") in
                            ("fs_write", "fs_edit", "apply_patch", "write_file", "file_put", "multi_file_edit")
                            and (_t or {}).get("ok")]
                    _eds = [p for p in dict.fromkeys(_eds) if p]
                    _all_ok = bool(_eds)
                    for _p0 in _eds[:8]:
                        if not (os.path.isfile(_p0) and os.path.getsize(_p0) > 0):
                            _all_ok = False
                            break
                        if _p0.endswith(".py"):
                            try:
                                with open(_p0, "r", encoding="utf-8", errors="replace") as _pf0:
                                    compile(_pf0.read(), _p0, "exec")
                            except Exception:
                                _all_ok = False
                                break
                    if _all_ok and not _asks_test:
                        log("WRITE_ONLY_COMPILE_V1: izmjena kompajlira se, test nije trazen -> bez NASTAVKA")
                        # WRITE_ONLY_ALSO_UNCERTAINTY_V1: isti dokaz vazi i za UNCERTAINTY_GATE
                        try:
                            _UNC_TLS.skip_bad = True
                        except Exception:
                            pass
                        return ""
                except Exception as _woc:
                    log("WRITE_ONLY_COMPILE_V1 skip: %s" % str(_woc)[:80])
                try:  # CLAIM_VERIFY_SCRIPT_V1 (2026-12-26): agent ran a python/check command after last edit rc=0 -> verified
                    _le_cv = _cv.get("last_edit", -1)
                    _trj_cv = list((out or {}).get("trajectory") or [])
                    _chk_start = (_le_cv + 1) if isinstance(_le_cv, int) and _le_cv >= 0 else 0
                    for _tcv in _trj_cv[_chk_start:][::-1]:
                        if not isinstance(_tcv, dict) or not _tcv.get("ok"):
                            continue
                        if str(_tcv.get("tool") or "") not in ("run", "shell", "bash", "test_run"):
                            continue
                        _cmdcv = str((_tcv.get("args") or {}).get("cmd") or (_tcv.get("args") or {}).get("command") or "")
                        _rrcv = _tcv.get("result") if isinstance(_tcv.get("result"), dict) else {}
                        _rccv = _rrcv.get("rc") if "rc" in _rrcv else _tcv.get("rc")
                        _outcv = str(_rrcv.get("out") or _tcv.get("out_tail_n") or _tcv.get("out") or _tcv.get("out_tail") or "")
                        if _rccv is None and _tcv.get("ok") is True:
                            _rccv = 0
                        if (_rccv == 0 and _re.search(r"(?i)(python3?|pytest|unittest|node|npm|go\s+test|cargo)", _cmdcv)
                                and not _test_output_failed(_outcv)):
                            log("CLAIM_VERIFY_SCRIPT_V1: komanda poslije izmjene rc=0 -> verified")
                            return ""
                except Exception:
                    pass
                _why_cv = "CLAIM_VERIFY: " + str(_cv.get("reason") or "")
                log("CLAIM_VERIFY_V1: %s" % _why_cv[:140])
                return _why_cv
            try:
                if getattr(_UNC_TLS, "skip_bad", False):
                    log("UNCERTAINTY_GATE_V1: preskocen (samostalan fajl kompajlira se)")
                elif str(os.environ.get("GAMA_UNCERTAINTY_GATE", "1")).strip().lower() not in ("0", "false", "off", "no"):
                    import gama_uncertainty as _GU
                    _uv = _GU.verdict(list((out or {}).get("trajectory") or []), text=str(text or ""))
                    if _uv.get("level") == "bad":
                        log("UNCERTAINTY_GATE_V1: %s" % _uv["say"][:140])
                        return _uv["say"]
            except Exception as _ue:
                log("UNCERTAINTY_GATE_V1 skip: %s" % str(_ue)[:80])
        except Exception:
            pass
        log("GATE_PROBE: agent_stop_check ran sid=%s" % str(sid)[:40])
        _traj = list((out or {}).get("trajectory") or [])[-6:]
        _touched = []
        for _t in _traj:
            _a = (_t or {}).get("args") or {}
            _p = str(_a.get("path") or _a.get("file") or "")
            if _p:
                _touched.append(_p)
        _r = _run_hooks("AgentStop", {"event": "AgentStop", "sid": sid, "ok": bool((out or {}).get("ok")),
                                      "say": str((out or {}).get("say") or "")[:1500],
                                      "touched": _touched[:5],
                                      "tests": (out or {}).get("tests"),
                                      "cwd": os.getcwd()}, tool="")
        if (isinstance(_r, dict) and _r.get("blocked")):
            _why = str(_r.get("reason") or "").strip()
            if not _why and _r.get("context"):
                _why = " | ".join(_r["context"])[:800]
            if _why:
                log("AGENT_STOP_HOOK_V1: blokirano -> %s" % _why[:160])
                return _why
        return ""
    except Exception as _e:
        log("AGENT_STOP_HOOK_V1 skip: %s" % str(_e)[:90])
        return ""
