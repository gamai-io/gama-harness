"""Extracted from gama_harness (gama_nt_apply_patch); live harness context resolved at call time."""


def nt_apply_patch(harness, args):
    """APPLY_PATCH_TOOL_V1: git apply --check then git apply (unified diff via stdin)."""
    h = harness
    _GAMA_REPOS_DIR = h._GAMA_REPOS_DIR
    _ct_begin = h._ct_begin
    _ct_end = h._ct_end
    _ct_patch_paths = h._ct_patch_paths
    _fc_checks_for_paths = h._fc_checks_for_paths
    _fc_record_writes = h._fc_record_writes
    _nt_in_roots = h._nt_in_roots
    _re = h._re
    _udiff_filter = h._udiff_filter
    _udiff_hunks = h._udiff_hunks
    _udiff_repair = h._udiff_repair
    os = h.os
    subprocess = h.subprocess
    time = h.time
    def _fmt_changed(paths, res):
        """FORMAT_ON_EDIT: call harness formatter hook for patched files (safe/additive)."""
        _fmt = getattr(h, "_fmt_after_write", None)
        if not callable(_fmt):
            return res
        _out = []
        for _p in (paths or []):
            try:
                _fr = _fmt(_p)
            except Exception:
                _fr = None
            if _fr is not None:
                if isinstance(_fr, dict):
                    _item = {"path": _p}
                    _item.update(_fr)
                else:
                    _item = {"path": _p, "result": _fr}
                _out.append(_item)
        if _out and isinstance(res, dict):
            res["format"] = _out
        return res

    _repo = str(args.get("repo") or "workspace").strip()
    if not os.path.isabs(_repo):
        _repo = os.path.join(_GAMA_REPOS_DIR, _repo)
    repo = _nt_in_roots(_repo)
    if not repo or not os.path.isdir(repo):
        return {"ok": False, "code": 403, "err": "repo path not allowed: %s" % _repo}
    patch = str(args.get("patch") or "")
    if not os.path.exists(os.path.join(repo, ".git")):
        if not patch.strip():
            return {"ok": True, "applied": False, "empty": True, "mode": "fuzzy",
                    "check_only": bool(args.get("check_only") or args.get("dry_run")), "repo": repo}
        _apply_now = not bool(args.get("check_only") or args.get("dry_run"))
        _ap_paths = _ct_patch_paths(patch, repo)
        _fc_chk = _fc_checks_for_paths(_ap_paths) if _apply_now else {}
        try:
            _rf = _udiff_repair(patch, repo, apply=_apply_now)
            _rf["repo"] = repo
            _rf.setdefault("mode", "fuzzy")
            if _apply_now and _rf.get("ok"):
                _fc_warn = _fc_record_writes(_ap_paths, _fc_chk)
                if _fc_warn:
                    _rf["file_conflict"] = _fc_warn
                _fmt_changed(_ap_paths, _rf)
            return _rf
        except Exception as _ae:
            return {"ok": False, "err": "apply_patch fuzzy: %s" % str(_ae)[:200], "repo": repo}
    _only = args.get("only") or args.get("hunks")
    _dry = bool(args.get("dry_run"))
    if _only:
        try:
            _idxs = [int(x) for x in (_only if isinstance(_only, (list, tuple)) else [_only]) if str(x).strip().isdigit()]
        except Exception:
            _idxs = []
        if len(_re.findall(r"(?m)^diff --git ", patch)) > 1:
            return {"ok": False, "err": "only/hunks is supported only for a single file", "hunks": len(_udiff_hunks(patch))}
        _np = _udiff_filter(patch, _idxs)
        if _np is None:
            return {"ok": False, "err": "neispravan izbor hunkova", "hunks": len(_udiff_hunks(patch))}
        patch = _np
    check_only = bool(args.get("check_only") or _dry)
    if not patch.strip():
        return {"ok": True, "applied": False, "empty": True, "check_only": check_only,
                "rc": 0, "stderr": "", "repo": repo}
    _ap_paths = _ct_patch_paths(patch, repo)
    _env = dict(os.environ)
    _env["GIT_TERMINAL_PROMPT"] = "0"
    _env["GIT_PAGER"] = "cat"

    def _apply(extra):
        _argv = ["git", "-C", repo, "apply"] + extra + ["--whitespace=nowarn", "-"]
        _t0 = time.time()
        try:
            _p = subprocess.run(_argv, input=patch, capture_output=True, text=True,
                                timeout=60, cwd=repo, env=_env)
            _err = ((_p.stderr or "") + (("\n" + _p.stdout) if _p.stdout else "")).strip()
            return {"rc": _p.returncode, "ok": _p.returncode == 0, "stderr": _err[-2000:],
                    "ms": int((time.time() - _t0) * 1000)}
        except subprocess.TimeoutExpired:
            return {"rc": None, "ok": False, "stderr": "timeout 60s", "ms": 60000}
        except Exception as _e:
            return {"rc": None, "ok": False, "stderr": str(_e)[:200], "ms": 0}

    # PATCH_MIN_HUNK_V1 (2026-10-21): minimal hunk (e.g. @@ -1,2 +1,2 @@ without trailing context)
    _mode = []
    _chk = _apply(["--check"])
    _chk2 = None
    if not _chk.get("ok"):
        _chk2 = _apply(["--check", "--unidiff-zero", "--recount"])
        if _chk2.get("ok"):
            _mode = ["--unidiff-zero", "--recount"]
        else:
            _msg = "git apply --check pao: %s" % (_chk.get("stderr") or "(bez stderr)")
            if _chk2.get("stderr") and _chk2.get("stderr") != _chk.get("stderr"):
                _msg += " | unidiff-zero fallback: %s" % _chk2["stderr"]
            # UDIFF_REPAIR_V1: git apply odbio -> primijeni hunkove sami (fuzzy kontekst)
            _fc_chk_rep = _fc_checks_for_paths(_ap_paths) if not check_only else {}
            _rep = _udiff_repair(patch, repo, apply=not check_only)
            if _rep.get("ok"):
                _rep["fallback_from"] = "git apply"
                _rep["git_apply_err"] = _msg[:1000]
                if not check_only:
                    _fc_warn = _fc_record_writes(_ap_paths, _fc_chk_rep)
                    if _fc_warn:
                        _rep["file_conflict"] = _fc_warn
                    _fmt_changed(_ap_paths, _rep)
                return _rep
            return {"ok": False, "applied": False, "check_only": check_only, "repo": repo,
                    "rc": _chk2.get("rc"), "rc_plain": _chk.get("rc"),
                    "stderr": _msg[:2500], "phase": "check", "mode": "plain+unidiff-zero",
                    "ms": int(_chk.get("ms") or 0) + int(_chk2.get("ms") or 0),
                    "repair": {"err": _rep.get("err"), "errors": (_rep.get("errors") or [])[:5]},
                    "err": "patch does not apply (even with --unidiff-zero --recount); send more context in the hunk"}
    if check_only:
        return {"ok": True, "applied": False, "check_only": True, "repo": repo, "rc": 0,
                "stderr": (_chk2 or _chk).get("stderr") or "", "phase": "check",
                "mode": ("unidiff-zero" if _mode else "plain"), "ms": (_chk2 or _chk).get("ms"),
                "hunks": _udiff_hunks(patch)}
    _fc_chk = _fc_checks_for_paths(_ap_paths)  # SWARM_FILE_CONFLICT_V1
    _ctch = _ct_begin("apply_patch", _ap_paths)  # CHANGES_V1
    _ap = _apply(_mode)
    _ctman = _ct_end(_ctch, bool(_ap.get("ok")))
    _ap_res = {"ok": bool(_ap.get("ok")), "applied": bool(_ap.get("ok")), "check_only": False,
               "repo": repo, "rc": _ap.get("rc"), "stderr": _ap.get("stderr") or "",
               "phase": "apply", "mode": ("unidiff-zero" if _mode else "plain"), "ms": _ap.get("ms"),
               "change_id": (_ctman or {}).get("id")}
    if _ap.get("ok"):
        _fc_warn = _fc_record_writes(_ap_paths, _fc_chk)
        if _fc_warn:
            _ap_res["file_conflict"] = _fc_warn
        _fmt_changed(_ap_paths, _ap_res)
    return _ap_res


