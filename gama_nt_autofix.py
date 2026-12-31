"""Extracted from gama_harness (gama_nt_autofix); live harness context resolved at call time."""


def nt_autofix(harness, args):
    """AUTOFIX_LOOP_V1: {path|repo, test_cmd?, max_iters=2, lint=E4,E7,E9,F, timeout}
    Returns {ok, fixed, iters, final_rc, lint_rc, applied, evidence[]}. Never commit/push, no shell=True."""
    h = harness
    _NT_CMD_ALLOW = h._NT_CMD_ALLOW
    _af_argv = h._af_argv
    _af_ruff = h._af_ruff
    _fmt_after_write = h._fmt_after_write
    _fs_ok = h._fs_ok
    _fuzzy_apply = h._fuzzy_apply
    _mfe_backup_dir = h._mfe_backup_dir
    _mfe_ok = h._mfe_ok
    _nt4_first_json = h._nt4_first_json
    _nt_in_roots = h._nt_in_roots
    _nt_run = h._nt_run
    _nt_test_run = h._nt_test_run
    llm_chat = h.llm_chat
    os = h.os
    sys = h.sys
    time = h.time
    _a = args if isinstance(args, dict) else {}
    raw = str(_a.get("path") or _a.get("repo") or "").strip()
    if not raw:
        return {"ok": False, "err": "path ili repo je obavezan"}
    p = _mfe_ok(raw) or _nt_in_roots(raw)
    if not p or not os.path.exists(p):
        return {"ok": False, "code": 403, "err": "path not allowed or does not exist: %s" % raw}
    try:
        max_iters = max(1, min(3, int(_a.get("max_iters") or 2)))
    except Exception:
        max_iters = 2
    try:
        tmo = max(10, min(180, int(_a.get("timeout") or 120)))
    except Exception:
        tmo = 120
    is_file = os.path.isfile(p)
    root = os.path.dirname(p) if is_file else p
    test_cmd = str(_a.get("test_cmd") or "").strip()
    test_argv = None
    if test_cmd:
        test_cmd = test_cmd.replace("{path}", p).replace("{file}", p)
        test_argv = _af_argv(test_cmd)
        if not test_argv:
            return {"ok": False, "code": 403,
                    "err": "test_cmd not allowed (allowlist %s, no shell operators)" % "|".join(_NT_CMD_ALLOW)}
    _ruff = None if _a.get("no_lint") else _af_ruff()
    _sel = str(_a.get("lint") or "E4,E7,E9,F")
    lint_argv = None
    if _ruff:
        lint_argv = [_ruff, "check", "--select", _sel, "--output-format", "concise", "--no-cache"]
        lint_argv.append(p if is_file else root)

    def _run_test():
        if test_argv:
            return _nt_run(test_argv, root, tmo)
        if is_file and p.endswith(".py"):
            return _nt_run([sys.executable, "-m", "py_compile", p], root, min(tmo, 90))
        return _nt_test_run({"cwd": root, "timeout": tmo})

    _iters, _fixed, _evidence, _applied, _lint_rc, _final_rc = 0, False, [], 0, None, None
    _first_ok = False
    for _i in range(1, max_iters + 1):
        _iters = _i
        _lr = _nt_run(lint_argv, root, min(tmo, 90)) if lint_argv else {"ok": True, "rc": 0, "out": "", "skipped": True}
        _tr = _run_test()
        _lint_rc, _final_rc = _lr.get("rc"), _tr.get("rc")
        _ok = bool(_lr.get("ok")) and bool(_tr.get("ok"))
        _evidence.append({"iter": _i, "phase": "check", "lint_rc": _lr.get("rc"),
                          "test_rc": _tr.get("rc"), "ok": _ok,
                          "lint_tail": str(_lr.get("out") or "")[-1500:],
                          "test_tail": str(_tr.get("out") or "")[-1500:]})
        if _ok:
            _first_ok = (_i == 1)
            _fixed = bool(_applied) and _i > 1
            break
        _errs = ""
        if not _lr.get("ok") and not _lr.get("skipped"):
            _errs += "LINT (rc=%s):\n%s\n" % (_lr.get("rc"), str(_lr.get("out") or "")[-3000:])
        if not _tr.get("ok"):
            _errs += "TEST (rc=%s):\n%s\n" % (_tr.get("rc"), str(_tr.get("out") or _tr.get("err") or "")[-3000:])
        _prompt = ("Popravi greske u projektu. Vrati SAMO JSON, bez objasnjenja:\n"
                   '{"edits":[{"path":"<putanja>","old":"<tacan postojeci fragment>","new":"<zamjena>"}]}\n'
                   "Pravila: minimalna izmjena, max 3 edita, old mora postojati u fajlu, ne mijenjaj drugo.\n"
                   "FAJL/REPO: %s\n\nGRESKE:\n%s" % (p, _errs[-4500:]))
        _r = llm_chat([{"role": "user", "content": _prompt}], timeout=20)
        _txt = ""
        try:
            _txt = str(((_r or {}).get("message") or {}).get("content") or "")
        except Exception:
            _txt = ""
        _spec = _nt4_first_json(_txt) if _txt else None
        _edits = (_spec or {}).get("edits") if isinstance(_spec, dict) else None
        if not isinstance(_edits, list) or not _edits:
            _evidence.append({"iter": _i, "phase": "llm", "ok": False,
                              "err": ("model nije dao JSON edite" if _r.get("ok")
                                      else str(_r.get("err") or "LLM pao")[:200]),
                              "raw": _txt[:500]})
            break
        _bak = _mfe_backup_dir(time.strftime("%Y%m%d_%H%M%S") + "_it%d" % _i)
        _did = []
        for _e in _edits[:5]:
            if not isinstance(_e, dict):
                continue
            _ep = str(_e.get("path") or "").strip()
            _eo, _en = _e.get("old"), _e.get("new")
            if not _ep or _eo is None or _en is None:
                continue
            _fp = _ep if os.path.isabs(_ep) else os.path.join(root, _ep)
            _fp = _mfe_ok(_fp) or _fs_ok(_fp)
            if not _fp or not os.path.isfile(_fp):
                _did.append({"path": _ep, "ok": False, "err": "path not allowed/does not exist"})
                continue
            try:
                with open(_fp, "r", encoding="utf-8", errors="surrogateescape") as _f:
                    _t0 = _f.read()
            except Exception as _re_:
                _did.append({"path": _ep, "ok": False, "err": str(_re_)[:120]})
                continue
            _fr = _fuzzy_apply(_t0, str(_eo), str(_en), bool(_e.get("replace_all")))
            if not _fr.get("ok"):
                _did.append({"path": _ep, "ok": False, "err": _fr.get("err"),
                             "candidate": _fr.get("candidate")})
                continue
            _bp = os.path.join(_bak, os.path.basename(_fp) or "fajl")
            try:
                with open(_bp, "w", encoding="utf-8", errors="surrogateescape") as _f:
                    _f.write(_t0)
                with open(_fp, "w", encoding="utf-8", errors="surrogateescape") as _f:
                    _f.write(_fr["text"])
            except Exception as _we:
                _did.append({"path": _ep, "ok": False, "err": str(_we)[:120]})
                continue
            _applied += 1
            _did.append({"path": _fp, "ok": True, "match": _fr.get("match"), "score": _fr.get("score")})
            try:
                _fmt_after_write(_fp)
            except Exception:
                pass
        _evidence.append({"iter": _i, "phase": "patch", "ok": any(d.get("ok") for d in _did),
                          "edits": _did})
        if not any(d.get("ok") for d in _did):
            break
    return {"ok": True, "fixed": bool(_fixed), "already_ok": bool(_first_ok),
            "iters": _iters, "max_iters": max_iters, "final_rc": _final_rc, "lint_rc": _lint_rc,
            "applied": _applied, "target": p, "evidence": _evidence}


