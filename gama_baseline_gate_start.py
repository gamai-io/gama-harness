"""Extracted from gama_harness (gama_baseline_gate_start); live harness context resolved at call time."""


def baseline_gate_start(harness, text, proj, sid=""):
    """BASELINE_GATE_V1 (2026-12-02): record green tests BEFORE the first change.

    Why: without a baseline you cannot distinguish "the test failed because of me" from "the test failed before"
    (and repos often have 1-2 red tests). Tests are selected via issue localization
    (M2+M3) + `gama_testsel` (import-graph, measured 21.7x faster than full suite).
    """
    h = harness
    _BASELINE_STATE = h._BASELINE_STATE
    _repo_py = h._repo_py
    log = h.log
    os = h.os
    time = h.time
    try:
        # BASELINE_GATE_OFF_V1 (2026-12-02): A/B na 17 zadataka — ON 7/17 uz 1885 s, OFF 7/17 uz
        # 570 s (3.3x slower, no gain). Default OFF; enable with GAMA_BASELINE_GATE=1.
        if str(os.environ.get("GAMA_BASELINE_GATE", "0")).strip().lower() in ("0", "false", "off", "no"):
            return None
        if not proj or not os.path.isdir(proj):
            return None
        import gama_testsel as _ts
        import gama_swe_regress as _rg
        _cands = []
        try:
            from locate_api import locate as _loc
            _r = _loc(proj, str(text or ""))
            _cands = [c.get("file") for c in (_r.get("candidates") or [])[:3] if c.get("file")]
        except Exception:
            _cands = []
        if not _cands:
            return None
        # CHEAP_GATE_V1 (2026-12-03, mjereno na P2): cap 3 + runs=1 daje 0/19 laznih uzbuna i 5/5
        # hits with median 13.5 s (wide gate is 570-1885 s with no gain).
        _sel = _ts.select(proj, _cands, cap=int(os.environ.get("GAMA_BASELINE_TESTS", "3") or 3))
        if str(_sel.get("tier") or "") != "import":
            try:
                import gama_testsel2 as _ts2
                _sel2b = _ts2.select2(proj, _cands, cap=3, budget_s=90)
                if (_sel2b.get("tests") or []):
                    _sel = _sel2b
            except Exception:
                pass
        _tests = _sel.get("tests") or []
        if not _tests:
            return None
        _py = _repo_py(proj)
        _snap = _rg.snapshot(proj, _tests, py=_py, runs=1,
                             timeout=float(os.environ.get("GAMA_BASELINE_T", "120") or 120))
        # BASELINE_SID_STATE_V1: stanje po SID-u, ne thread-local (radna nit != request nit)
        _st = {"repo": proj, "tests": list(_tests), "failing": list(_snap.get("failing") or []),
               "ok": bool(_snap.get("ok")), "ts": time.time()}
        _BASELINE_STATE[str(sid or "")] = _st
        log("BASELINE_GATE_V1: %d testova, %d crvenih prije izmjene, %.1fs tier=%s"
            % (len(_tests), len(_st["failing"]), float(_snap.get("sec") or 0), _sel.get("tier")))
        return _st
    except Exception as _e:
        log("BASELINE_GATE_V1 skip: %s" % str(_e)[:120])
        return None


