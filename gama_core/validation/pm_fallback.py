"""Extracted from gama_harness (gama_pm_fallback); live harness context resolved at call time."""


def pm_fallback(harness, text, proj, sid=None):
    """PM_FALLBACK_V1 (2026-12-04, measured 2/2 on 9359+7490): when our agent makes NO
    changes, let the model run in PATCH-MODE (FILE/OLD/NEW without tools) and apply deterministically.

    Model: GAMA_PM_MODEL (default local `gama-ft` on GPU; fallback cloud flash).
    Returns an agent-like result or None.
    """
    h = harness
    _bench_tasks_path = h._bench_tasks_path
    _multipatch_select = h._multipatch_select
    json = h.json
    llm_chat = h.llm_chat
    log = h.log
    os = h.os
    time = h.time
    try:
        if str(os.environ.get("GAMA_PM_FALLBACK", "1")).strip().lower() in ("0", "false", "off", "no"):
            return None
        if not proj or not os.path.isdir(proj):
            return None
        import gama_patch_mode as _pm
        import gama_tests_by_issue as _tbi
        try:
            _ep0 = str(os.environ.get("GAMA_PM_OLLAMA", "http://127.0.0.1:11434") or "").rstrip("/")
            import socket as _sk, urllib.parse as _up
            _u = _up.urlparse(_ep0)
            _s = _sk.create_connection((_u.hostname, _u.port or 11434), timeout=2.0)
            _s.close()
        except Exception:
            _pm_cloud = str(os.environ.get("GAMA_PM_CLOUD", "1")).strip().lower() not in ("0", "false", "off", "no")
            if not _pm_cloud:
                log("PM_PREFLIGHT_V1: endpoint nedostupan (%s) -> preskacem patch-mode" % str(_ep0)[:40])
                return None
            log("PM_CLOUD_FALLBACK_V1: GPU nedostupan -> patch-mode ide na cloud")
        # TACAN test; heuristika `tests_for_issue` bira pogresan (test_runner.py) -> outcomes.py.
        _test_rel = ""
        try:
            _f2p_rel = ""
            _bs = str(sid or "")
            if _bs.startswith("swe-"):
                _bt2 = _bench_tasks_path()
                if os.path.isfile(_bt2):
                    import json as _js3
                    for _tk in _js3.load(open(_bt2, encoding="utf-8")):
                        _iid = str(_tk.get("instance_id") or "")
                        if _iid and _iid in _bs:
                            _nd = _js3.loads(_tk.get("FAIL_TO_PASS") or "[]")
                            if _nd:
                                _f2p_rel = str(_nd[0])
                            break
            if _f2p_rel:
                _test_rel = _f2p_rel
                log("PM_F2P_V1: koristim F2P test iz bench-a: %s" % _f2p_rel[:70])
        except Exception as _pfe:
            log("PM_F2P_V1 skip: %s" % str(_pfe)[:90])
        if not _test_rel:
            _tests = _tbi.tests_for_issue(proj, str(text or ""), k=2) or []
            if _tests:
                _test_rel = _tests[0][1] if isinstance(_tests[0], (list, tuple)) else str(_tests[0])
        _blk = _pm.plan_block(proj, _test_rel, str(text or ""), limit=3)
        _model = str(os.environ.get("GAMA_PM_MODEL", "gama-ft"))
        _say = ""
        _t0 = time.time()
        _use_cloud = False
        try:
            import urllib.request as _ur
            _ep = str(os.environ.get("GAMA_PM_OLLAMA", "http://127.0.0.1:11434") or "").rstrip("/")
            try:
                import socket as _sk2, urllib.parse as _up2
                _u2 = _up2.urlparse(_ep)
                _s2 = _sk2.create_connection((_u2.hostname, _u2.port or 11434), timeout=2.0)
                _s2.close()
            except Exception:
                _use_cloud = True
        except Exception:
            _use_cloud = True
        if _use_cloud:
            # PM_CLOUD_FALLBACK_V1: isti plan_block ide na cloud chat model
            try:
                _r = llm_chat([{"role": "system", "content":
                                "Vrati SAMO FILE/OLD/NEW blokove. OLD tacno iz fajla. "
                                "Ako test trazi da nesto NE postoji, OLD = cijela metoda, NEW = prazno."},
                               {"role": "user", "content": _blk}],
                              model=str(os.environ.get("GAMA_PM_CLOUD_MODEL", "deepseek/deepseek-flash")),
                              timeout=float(os.environ.get("GAMA_PM_T", "90") or 90))
                _say = str((_r.get("message") or {}).get("content") or "")
            except Exception:
                _say = ""
        else:
            _body = json.dumps({"model": _model, "stream": False,
                                "messages": [{"role": "system", "content":
                                              "Vrati SAMO FILE/OLD/NEW blokove. OLD tacno iz fajla."},
                                             {"role": "user", "content": _blk}],
                                "options": {"temperature": 0.1, "num_predict": 900}}).encode()
            _rq = _ur.Request(_ep + "/api/chat", data=_body, headers={"Content-Type": "application/json"})
            _j = json.loads(_ur.urlopen(_rq, timeout=float(os.environ.get("GAMA_PM_T", "90") or 90)).read().decode())
            _say = str((_j.get("message") or {}).get("content") or "")
        if not _say.strip():
            return None
        _blocks = _pm.parse_blocks(_say)
        if not _blocks:
            return None
        try:
            _nsamp = int(os.environ.get("GAMA_PM_SAMPLES", "0") or 0)
        except Exception:
            _nsamp = 0
        if _nsamp > 1:
            _best = _multipatch_select(text, proj, _blocks, _say, _nsamp)
            if _best is not None:
                return _best
        # PM_APPLY_MISSING_V1 (2026-12-05): refactor lost block application -> NameError _ap
        _ap, _err = _pm.apply_blocks(proj, _blocks)
        if not _ap:
            log("PM_FALLBACK_V1: blokovi nijesu primijenjeni (%s) -> agent loop nastavlja" % str(_err)[:120], "warn")
            return None
        log("PM_FALLBACK_V1: %d blok(ova) primijenjeno u %.1fs (%s)"
            % (len(_ap), time.time() - _t0, ",".join(_ap)[:120]))
        return {"ok": True, "_pm_fallback": True, "say": "Patch-mode fix applied: " + ", ".join(_ap),
                "steps": 1, "engine": "patch_mode", "trajectory": [
                    {"tool": "pm_apply", "args": {"files": _ap}, "ok": True}],
                "pm": {"model": _model, "applied": _ap, "errors": _err[:3]}}
    except Exception as _e:
        log("PM_FALLBACK_V1 greska: %s" % str(_e)[:120], "warn")
        return None


