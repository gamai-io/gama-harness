"""Extracted from gama_harness (gama_try_fast_code_file); live harness context resolved at call time."""


def try_fast_code_file(harness, text):
    h = harness
    _extract_file_code = h._extract_file_code
    _fastpath_explicit_off = h._fastpath_explicit_off
    _litellm_code = h._litellm_code
    _nt_run = h._nt_run
    _re = h._re
    _repo_py = h._repo_py
    log = h.log
    os = h.os
    time = h.time
    if _fastpath_explicit_off():
        return None

    """CODE_FILE_FAST_V1 (2026-10-22): one LLM call -> complete file -> pytest gate.
    Only when the task has ONE target .py and tests; if the test fails, return the original and None
    (the agent loop continues normally). This way we get speed without losing accuracy."""
    t = str(text or "")
    if len(t) > 2500:
        return None
    tl = t.lower()
    if any(k in tl for k in ("paket", "package", "vise fajlova", "više fajlova", "tri fajla", "3 fajla")):
        return None
    _named = _re.findall(r"\b[\w\-]+\.(?:py|md|txt|json|toml|cfg)\b", tl)
    if len(_named) >= 2:
        # allow explicit target + test_*.py pair; reject multi-file tasks
        _nontest = [x for x in _named if not x.lower().startswith("test_")]
        _testnames = [x for x in _named if x.lower().startswith("test_")]
        if not (len(_nontest) == 1 and _testnames):
            return None
    if ".py" not in tl or not any(k in tl for k in ("test", "pytest")):
        return None
    if not any(k in tl for k in ("napravi fajl", "napravi ", "ispravi", "popravi", "refaktorisi", "bug")):
        return None
    _paths = _re.findall(r"(/[^\s,;:`\"'()]+\.py)", t)
    _allpy = _re.findall(r"([A-Za-z0-9_\-]+\.py)", t)
    _tests = [x for x in _paths if os.path.basename(x).lower().startswith("test_")]
    _target = None
    if _paths:
        for _p in _paths:
            if not os.path.basename(_p).lower().startswith("test_"):
                _target = _p
                break
    if not _target:
        _m = _re.search(r"([A-Za-z0-9_\-]+\.py)", t)
        _dirs = [x for x in _re.findall(r"(/[^\s,;:`\"'()]+)", t) if os.path.isdir(x)]
        if _m and _dirs:
            _target = os.path.join(_dirs[0], _m.group(1))
    if not _target or not os.path.isdir(os.path.dirname(_target) or "."):
        try: log("CODE_FILE_FAST_SKIP reason=no_target target=%s" % str(_target)[:120])
        except Exception: pass
        return None
    _tf = list(_tests)
    _tdir = os.path.dirname(_target)
    if not _tf:
        for _n in _allpy:
            if _n.lower().startswith("test_"):
                _cand = os.path.join(_tdir, _n)
                if os.path.isfile(_cand):
                    _tf.append(_cand)
    if not _tf:  # test_*.py pored cilja (npr. app/test_calc.py)
        try:
            for _n in sorted(os.listdir(_tdir)):
                if _n.startswith("test_") and _n.endswith(".py"):
                    _tf.append(os.path.join(_tdir, _n))
        except Exception:
            pass
    if not _tf and os.path.isdir(os.path.join(_tdir, "tests")):
        _cdir = _tdir
    elif _tf:
        _cdir = os.path.dirname(_tf[0]) or _tdir
    else:
        try: log("CODE_FILE_FAST_SKIP reason=no_tests target=%s" % str(_target)[:120])
        except Exception: pass
        return None
    _old = None
    try:
        if os.path.isfile(_target):
            with open(_target, "r", encoding="utf-8", errors="replace") as _f:
                _old = _f.read(60000)
        _prompt = ("Ti si senior Python inzenjer. Vrati SAMO kompletan sadrzaj fajla %s, "
                   "bez markdowna i bez objasnjenja. Kod mora proci testove iz zadatka.\n\n"
                   "ZADATAK:\n%s" % (_target, t[:6000]))
        if _old:
            _prompt += "\n\nTRENUTNI SADRZAJ FAJLA:\n%s" % _old[:40000]
        try:
            _tfiles = list(_tf)
            if not _tfiles and os.path.isdir(os.path.join(_tdir, "tests")):
                _tfiles = [os.path.join(_tdir, "tests", x) for x in sorted(os.listdir(os.path.join(_tdir, "tests")))
                           if x.endswith(".py")][:6]
            _tblob = ""
            for _tp in _tfiles[:6]:
                try:
                    _tblob += "\n--- %s ---\n%s" % (_tp, open(_tp, "r", encoding="utf-8", errors="replace").read(12000))
                except Exception:
                    pass
            if _tblob:
                _prompt += "\n\nTESTOVI (moraju proci):\n%s" % _tblob[:30000]
        except Exception:
            pass
        _lr = _litellm_code(_prompt, timeout=float(os.environ.get("GAMA_FAST_FILE_TIMEOUT", "30")),
                            max_tokens=int(os.environ.get("GAMA_FAST_FILE_MAXTOK", "4000")),
                            max_prompt_chars=24000)
        if not isinstance(_lr, dict) or not _lr.get("ok") or not _lr.get("code"):
            try: log("CODE_FILE_FAST_SKIP reason=llm err=%s" % str((_lr or {}).get("err") or "")[:160])
            except Exception: pass
            return None
        _code = _extract_file_code(_lr.get("code"))
        if not _code or len(_code) < 15:
            try: log("CODE_FILE_FAST_SKIP reason=short_code len=%d" % len(_code or ""))
            except Exception: pass
            return None
        _ml = _re.search(r"(?:krac[ai]|manje|max(?:imum)?)\s+od\s+(\d+)\s+linij", tl)
        if _ml:
            try:
                if len(_code.splitlines()) > int(_ml.group(1)):
                    return None
            except Exception:
                pass
        _t0 = time.time()
        with open(_target, "w", encoding="utf-8") as _f:
            _f.write(_code)
        _penv = {"PYTHONPATH": _tdir + ((":" + os.environ["PYTHONPATH"]) if os.environ.get("PYTHONPATH") else "")}
        if _tf:
            _tr = _nt_run([_repo_py(_cdir), "-m", "pytest", "-q"] + _tf, _cdir, 120, env_extra=_penv)
        else:
            _tr = _nt_run([_repo_py(_cdir), "-m", "pytest", "-q"], _cdir, 120, env_extra=_penv)
        if _tr.get("ok"):
            return {"ok": True, "say": _code[:4000], "steps": 1, "engine": "fast",
                    "fastpath": "code_file", "file": _target,
                    "test": {"ok": True, "ms": _tr.get("ms"), "out": str(_tr.get("out") or "")[-800:]},
                    "ms": int((time.time() - _t0) * 1000) + int(_lr.get("ms") or 0)}
        try: log("CODE_FILE_FAST_SKIP reason=test_fail rc=%s out=%s" % (_tr.get("rc"), str(_tr.get("out") or "")[-300:]))
        except Exception: pass
        try:
            _rp = _prompt + ("\n\nPrethodni pokusaj NIJE prosao testove. Greske:\n%s\n"
                             "Vrati ISPRAVLJEN kompletan sadrzaj fajla %s (samo kod)." % (str(_tr.get("out") or "")[-3000:], _target))
            _lr2 = _litellm_code(_rp, timeout=float(os.environ.get("GAMA_FAST_FILE_TIMEOUT", "30")),
                                 max_tokens=int(os.environ.get("GAMA_FAST_FILE_MAXTOK", "4000")),
                                 max_prompt_chars=24000)
            if isinstance(_lr2, dict) and _lr2.get("ok") and _lr2.get("code"):
                _code2 = _extract_file_code(_lr2.get("code"))
                if _code2 and len(_code2) >= 15:
                    with open(_target, "w", encoding="utf-8") as _f:
                        _f.write(_code2)
                    _tr2 = _nt_run(([_repo_py(_cdir), "-m", "pytest", "-q"] + _tf) if _tf else [_repo_py(_cdir), "-m", "pytest", "-q"],
                                   _cdir, 120, env_extra=_penv)
                    if _tr2.get("ok"):
                        return {"ok": True, "say": _code2[:4000], "steps": 1, "engine": "fast",
                                "fastpath": "code_file", "file": _target,
                                "test": {"ok": True, "ms": _tr2.get("ms"), "out": str(_tr2.get("out") or "")[-800:]},
                                "ms": int((time.time() - _t0) * 1000) + int(_lr2.get("ms") or 0)}
        except Exception:
            pass
        try:
            if _old is None:
                os.remove(_target)
            else:
                with open(_target, "w", encoding="utf-8") as _f:
                    _f.write(_old)
        except Exception:
            pass
        return None
    except Exception:
        try:
            if _old is None and os.path.isfile(_target):
                os.remove(_target)
            elif _old is not None:
                with open(_target, "w", encoding="utf-8") as _f:
                    _f.write(_old)
        except Exception:
            pass
        return None


