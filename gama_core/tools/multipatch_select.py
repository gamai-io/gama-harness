"""Extracted from gama_harness (_multipatch_select) into gama_core.tools.multipatch_select; live harness context resolved at call time."""


def _multipatch_select(harness, text, proj, first_blocks, first_say, n):
    h = harness
    _repo_py = h._repo_py
    json = h.json
    log = h.log
    os = h.os
    time = h.time
    import tempfile as _tempfile_mp  # MULTIPATCH_TEMPFILE_V1
    """MULTIPATCH_V1: apply N candidates to fresh copies, run the test, return the winner.

    Evidence from literature (Agentless 2407.01489, SWE-bench Lite GPT-4o): majority vote 25.67%
    -> +regression 27.00% -> +repro/execution rerank 32.00%. Selection is the bottleneck, not generation.
    Risk: expensive (N LLM + N x test). Hence default OFF, enabled by GAMA_PM_SAMPLES>=2.
    """
    import shutil
    import subprocess as _sp
    try:
        import gama_patch_mode as _pm
        import gama_issue_parser as _ip
        _cands = [first_blocks]
        _model = str(os.environ.get("GAMA_PM_MODEL", "gama-ft"))
        _ep = str(os.environ.get("GAMA_PM_OLLAMA", "http://127.0.0.1:11434") or "").rstrip("/")
        _tests = _ip.tests_from_issue(proj, str(text or ""), limit=2) or []
        _node = ""
        if _tests:
            _node = _tests[0][0] + "::" + _tests[0][1] if _tests[0][1] else _tests[0][0]
        _t0 = time.time()
        for _i in range(1, n):
            _blk = _pm.plan_block(proj, _node, str(text or ""), limit=3)
            if not _blk:
                break
            _body = json.dumps({"model": _model, "stream": False,
                                "messages": [{"role": "system", "content":
                                              "Vrati SAMO FILE/OLD/NEW blokove. OLD tacno iz fajla. "
                                              "Predlozi DRUGACIJE rjesenje od ociglednog."},
                                             {"role": "user", "content": _blk}],
                                "options": {"temperature": 0.8, "num_predict": 900}}).encode()
            _rq = __import__("urllib.request", fromlist=["Request"]).Request(
                _ep + "/api/chat", data=_body, headers={"Content-Type": "application/json"})
            _j = json.loads(__import__("urllib.request", fromlist=["urlopen"]).urlopen(_rq, timeout=200).read().decode())
            _say = str((_j.get("message") or {}).get("content") or "")
            _b = _pm.parse_blocks(_say)
            if _b:
                _cands.append(_b)
        _results = []
        _py = _repo_py(proj) if "_repo_py" in vars(harness) else ""
        for _idx, _c in enumerate(_cands):
            _tmp = os.path.join(_tempfile_mp.gettempdir(), "mp_%d_%s" % (_idx, os.path.basename(proj)))
            try:
                shutil.rmtree(_tmp, ignore_errors=True)
                shutil.copytree(proj, _tmp, symlinks=True)
                _ap, _err = _pm.apply_blocks(_tmp, _c)
                if not _ap:
                    continue
                _ok = None
                _tail = ""
                if _node and _py:
                    _pr = _sp.run([_py, "-m", "pytest", "-q", "--tb=no", "-p", "no:cacheprovider", _node],
                                  cwd=_tmp, capture_output=True, text=True, timeout=300,
                                  env=dict(os.environ, PYTHONPATH=os.path.join(_tmp, "src")))
                    _ok = _pr.returncode == 0
                    _tail = ([x for x in (_pr.stdout or "").splitlines() if x.strip()] or [""])[-1][:60]
                _results.append({"idx": _idx, "blocks": _c, "applied": _ap, "ok": _ok, "tail": _tail})
            finally:
                shutil.rmtree(_tmp, ignore_errors=True)
        _pass = [r for r in _results if r["ok"] is True]
        _pick = _pass[0] if _pass else (_results[0] if _results else None)
        if not _pick:
            return None
        _ap2, _err2 = _pm.apply_blocks(proj, _pick["blocks"])
        if not _ap2:
            return None
        log("MULTIPATCH_V1: %d kandidata, %d zeleno -> izabran #%d (%s) u %.0fs"
            % (len(_cands), len(_pass), _pick["idx"], _pick.get("tail") or "-", time.time() - _t0))
        return {"ok": bool(_pass), "_pm_fallback": True, "_multipatch": {"n": len(_cands),
                "passing": len(_pass), "chosen": _pick["idx"], "tail": _pick.get("tail")},
                "say": "Multi-patch: %d candidates, %d passed tests -> selected #%d"
                       % (len(_cands), len(_pass), _pick["idx"]),
                "steps": 1, "engine": "multipatch", "trajectory": [
                    {"tool": "multipatch", "args": {"files": _ap2, "n": len(_cands)}, "ok": True}]}
    except Exception as _e:
        log("MULTIPATCH_V1 greska: %s" % str(_e)[:120], "warn")
        return None

