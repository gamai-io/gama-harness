"""Extracted from gama_harness (gama_subagent_worktree); live harness context resolved at call time."""


def subwt_reg_path(harness, ):
    h = harness
    _SUBWT_BASE = h._SUBWT_BASE
    os = h.os
    return os.path.join(_SUBWT_BASE, "_registry.json")


def subwt_reg_load(harness, ):
    """SUBAGENT_WORKTREE_AUTH_V1: vlasnistvo worktree-a prezivi restart (mali JSON registar)."""
    h = harness
    _subwt_reg_path = h._subwt_reg_path
    json = h.json
    try:
        with open(_subwt_reg_path(), "r", encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def subwt_reg_save(harness, reg):
    h = harness
    _SUBWT_BASE = h._SUBWT_BASE
    _subwt_reg_path = h._subwt_reg_path
    json = h.json
    os = h.os
    time = h.time
    try:
        # clean up records whose worktree no longer exists (e.g. manually removed)
        reg = {k: v for k, v in dict(reg or {}).items() if os.path.isdir(k)}
        os.makedirs(_SUBWT_BASE, exist_ok=True)
        p = _subwt_reg_path()
        t = "%s.tmp-%d-%d" % (p, os.getpid(), int(time.time() * 1000) % 1000000)
        with open(t, "w", encoding="utf-8") as f:
            json.dump(reg, f, ensure_ascii=False, sort_keys=True)
        os.replace(t, p)
    except Exception:
        pass


def subwt_reg_get(harness, wt):
    h = harness
    _SUBWT_LOCK = h._SUBWT_LOCK
    _subwt_reg_load = h._subwt_reg_load
    os = h.os
    try:
        key = os.path.realpath(str(wt))
    except Exception:
        key = str(wt)
    with _SUBWT_LOCK:
        return _subwt_reg_load().get(key)


def subwt_reg_set(harness, wt, meta):
    h = harness
    _SUBWT_LOCK = h._SUBWT_LOCK
    _subwt_reg_load = h._subwt_reg_load
    _subwt_reg_save = h._subwt_reg_save
    os = h.os
    try:
        key = os.path.realpath(str(wt))
    except Exception:
        key = str(wt)
    with _SUBWT_LOCK:
        reg = _subwt_reg_load()
        reg[key] = meta
        _subwt_reg_save(reg)


def subwt_reg_del(harness, wt):
    h = harness
    _SUBWT_LOCK = h._SUBWT_LOCK
    _subwt_reg_load = h._subwt_reg_load
    _subwt_reg_save = h._subwt_reg_save
    os = h.os
    try:
        key = os.path.realpath(str(wt))
    except Exception:
        key = str(wt)
    with _SUBWT_LOCK:
        reg = _subwt_reg_load()
        if reg.pop(key, None) is not None:
            _subwt_reg_save(reg)


def subagent_worktree_verify(harness, repo, wt, owner=None, allow_unregistered=False):
    """SUBAGENT_WORKTREE_AUTH_V1: repo/path/registry check before merge or cleanup."""
    h = harness
    _SUBWT_BASE = h._SUBWT_BASE
    _SUBWT_NAME_RE = h._SUBWT_NAME_RE
    _nt_run = h._nt_run
    _subagent_owner = h._subagent_owner
    _subwt_reg_get = h._subwt_reg_get
    os = h.os
    repo = str(repo or "").strip()
    wt = str(wt or "").strip()
    if not repo or not wt:
        return {"ok": False, "code": 400, "err": "repo i worktree su obavezni"}
    try:
        rr = os.path.realpath(repo)
        wr = os.path.realpath(wt)
        base = os.path.realpath(_SUBWT_BASE)
    except Exception as _e:
        return {"ok": False, "code": 400, "err": "path: %s" % str(_e)[:150]}
    if not (wr == base or wr.startswith(base.rstrip("/") + "/")):
        return {"ok": False, "code": 403, "err": "worktree is not in %s" % _SUBWT_BASE}
    if not _SUBWT_NAME_RE.match(os.path.basename(wr)):
        return {"ok": False, "code": 403, "err": "worktree name is not allowed"}
    if not os.path.isdir(wr):
        return {"ok": False, "code": 404, "err": "worktree does not exist: %s" % wr}
    if not os.path.exists(os.path.join(wr, ".git")):
        return {"ok": False, "code": 403, "err": "not a git worktree: %s" % wr}
    _top = _nt_run(["git", "-C", rr, "rev-parse", "--show-toplevel"], rr, 15)
    if not _top.get("ok"):
        return {"ok": False, "code": 403, "err": "repo is not a git repository: %s" % rr}
    _lines = [x.strip() for x in str(_top.get("out") or "").splitlines() if x.strip()]
    if not _lines or os.path.realpath(_lines[-1]) != rr:
        return {"ok": False, "code": 403, "err": "repo is not a top-level git root: %s" % rr}
    _wl = _nt_run(["git", "-C", rr, "worktree", "list", "--porcelain"], rr, 30)
    if not _wl.get("ok"):
        return {"ok": False, "code": 403, "err": "worktree list pao: %s" % str(_wl.get("err") or _wl.get("out") or "")[:200]}
    _listed = set()
    for _ln in str(_wl.get("out") or "").splitlines():
        if _ln.startswith("worktree "):
            try:
                _listed.add(os.path.realpath(_ln[len("worktree "):].strip()))
            except Exception:
                pass
    if wr not in _listed:
        return {"ok": False, "code": 403, "err": "path is not registered as a worktree of this repo"}
    who = _subagent_owner(owner)
    meta = _subwt_reg_get(wr)
    if not meta:
        if not allow_unregistered:
            return {"ok": False, "code": 403, "err": "worktree has no owner (not created through subagent)",
                    "owner": who, "repo": rr, "worktree": wr}
        meta = {}
    else:
        _mr = str(meta.get("repo") or "")
        if _mr and os.path.realpath(_mr) != rr:
            return {"ok": False, "code": 403, "err": "worktree pripada drugom repou: %s" % _mr,
                    "owner": who, "repo": rr, "worktree": wr}
        _mo = str(meta.get("owner") or "")
        if _mo and _mo != who:
            return {"ok": False, "code": 403, "err": "worktree vlasnik je %r, poziv je %r" % (_mo, who),
                    "owner": who, "repo": rr, "worktree": wr}
    return {"ok": True, "repo": rr, "worktree": wr, "owner": who,
            "branch": str(meta.get("branch") or "") or None, "meta": meta}


def subagent_worktree_remove(harness, repo, wt, branch=None):
    """SUBAGENT_WORKTREE_V1: remove worktree WITHOUT --force (rmtree then git prune)."""
    h = harness
    _nt_run = h._nt_run
    _subwt_reg_del = h._subwt_reg_del
    os = h.os
    shutil = h.shutil
    try:
        if os.path.isdir(wt):
            shutil.rmtree(wt, ignore_errors=True)
    except Exception:
        pass
    try:
        _nt_run(["git", "-C", repo, "worktree", "prune"], repo, 30)
    except Exception:
        pass
    gone = not os.path.exists(wt)
    if gone:
        _subwt_reg_del(wt)
    if gone and branch:
        try:
            _nt_run(["git", "-C", repo, "branch", "-D", str(branch)], repo, 30)
        except Exception:
            pass
    return gone


def subagent_worktree_create(harness, repo_hint, sub_id, owner=None):
    """SUBAGENT_WORKTREE_AUTH_V1: create git worktree + branch and record the owner."""
    h = harness
    _SUBWT_BASE = h._SUBWT_BASE
    _SUBWT_NAME_RE = h._SUBWT_NAME_RE
    _nt_run = h._nt_run
    _subagent_owner = h._subagent_owner
    _subagent_repo = h._subagent_repo
    _subagent_worktree_remove = h._subagent_worktree_remove
    _subwt_reg_get = h._subwt_reg_get
    _subwt_reg_set = h._subwt_reg_set
    os = h.os
    shutil = h.shutil
    time = h.time
    repo = _subagent_repo(repo_hint)
    if not repo:
        return None, {"ok": False, "err": "isolation=worktree: cwd is not a git repo (no .git)"}
    sid = str(sub_id or "").strip()
    if not _SUBWT_NAME_RE.match(sid):
        return None, {"ok": False, "code": 400, "err": "sub_id must be [A-Za-z0-9._-]{1,64}"}
    try:
        os.makedirs(_SUBWT_BASE, exist_ok=True)
    except Exception:
        pass
    wt = os.path.join(_SUBWT_BASE, sid)
    if os.path.exists(wt):
        _old = _subwt_reg_get(wt) or {}
        _subagent_worktree_remove(repo, wt, branch=_old.get("branch"))
    branch = "subwt-%s" % sid
    _nt_run(["git", "-C", repo, "branch", "-D", branch], repo, 30)
    _r = _nt_run(["git", "-C", repo, "worktree", "add", "-b", branch, wt, "HEAD"], repo, 60)
    if not _r.get("ok"):
        # fallback: repo without HEAD/branch -> detached worktree (no branch for merge)
        _nt_run(["git", "-C", repo, "worktree", "prune"], repo, 30)
        try:
            if os.path.isdir(wt):
                shutil.rmtree(wt, ignore_errors=True)
        except Exception:
            pass
        _r = _nt_run(["git", "-C", repo, "worktree", "add", "--detach", wt], repo, 60)
        branch = None
    if not _r.get("ok"):
        return None, {"ok": False, "err": "worktree add pao: %s" % str(_r.get("err") or _r.get("out") or "")[:300],
                      "repo": repo, "worktree": wt}
    meta = {"owner": _subagent_owner(owner), "repo": repo, "worktree": wt,
            "branch": branch, "sub_id": sid, "created": int(time.time())}
    _subwt_reg_set(wt, meta)
    return wt, {"ok": True, "repo": repo, "worktree": wt, "branch": branch, "owner": meta["owner"]}


def subagent_worktree_finish(harness, repo, wt, auto_merge=False, keep=False, owner=None,
                              allow_unregistered=False):
    """SUBAGENT_WORKTREE_AUTH_V1: check owner, diff+commit, optional test+merge, cleanup."""
    h = harness
    _nt_run = h._nt_run
    _nt_test_run = h._nt_test_run
    _subagent_worktree_remove = h._subagent_worktree_remove
    _subagent_worktree_verify = h._subagent_worktree_verify
    _subwt_reg_del = h._subwt_reg_del
    os = h.os
    subprocess = h.subprocess
    _auth = _subagent_worktree_verify(repo, wt, owner=owner, allow_unregistered=allow_unregistered)
    if not _auth.get("ok"):
        return {"ok": False, "code": int(_auth.get("code") or 403),
                "err": str(_auth.get("err") or "worktree auth failed"), "auth": "failed",
                "repo": repo, "worktree": wt, "merged": False, "cleaned": False, "kept": False}
    repo = _auth["repo"]
    wt = _auth["worktree"]
    branch = _auth.get("branch")
    out = {"ok": True, "repo": repo, "worktree": wt, "branch": branch,
           "owner": _auth.get("owner"), "auth": "ok"}
    _nt_run(["git", "-C", wt, "add", "-A"], wt, 30)
    _pf = os.path.join("/tmp", "subwt_%s.patch" % os.path.basename(wt))
    _env = dict(os.environ)
    _env["GIT_PAGER"] = "cat"
    _env["GIT_TERMINAL_PROMPT"] = "0"
    _patch = ""
    try:
        with open(_pf, "w", encoding="utf-8") as _f:
            _pr = subprocess.run(["git", "-C", wt, "diff", "--cached", "--binary"],
                                 stdout=_f, stderr=subprocess.PIPE, text=True,
                                 timeout=60, cwd=wt, env=_env)
        _psize = os.path.getsize(_pf) if os.path.exists(_pf) else 0
        if _psize:
            with open(_pf, "r", encoding="utf-8", errors="replace") as _f:
                _patch = _f.read(400000)
    except Exception as _e:
        _pr = None
        _psize = 0
        out["diff_err"] = str(_e)[:200]
    _stat = _nt_run(["git", "-C", wt, "diff", "--cached", "--stat"], wt, 30)
    out.update({"diff": _patch[-200000:], "patch": _patch[-200000:],
                "diff_stat": str(_stat.get("out") or "")[-4000:],
                "patch_bytes": int(_psize or 0),
                "changed": bool(str(_patch).strip())})
    # AUTH/IDENTITY: commit na worktree granu (eksplicitni identitet, ne zavisi od globalnog gita)
    if out["changed"]:
        _ident = {"GIT_AUTHOR_NAME": "GAMACODE Subagent", "GIT_AUTHOR_EMAIL": "subagent@gamacode.local",
                  "GIT_COMMITTER_NAME": "GAMACODE Subagent", "GIT_COMMITTER_EMAIL": "subagent@gamacode.local"}
        _subid = str((_auth.get("meta") or {}).get("sub_id") or os.path.basename(wt))
        _cm = _nt_run(["git", "-C", wt, "-c", "user.name=GAMACODE Subagent",
                       "-c", "user.email=subagent@gamacode.local", "commit", "--no-gpg-sign",
                       "-m", "subagent(%s): worktree change" % _subid], wt, 60, env_extra=_ident)
        out["commit_ok"] = bool(_cm.get("ok"))
        if not _cm.get("ok"):
            out["commit_err"] = str(_cm.get("err") or _cm.get("out") or "")[:300]
        _crev = _nt_run(["git", "-C", wt, "rev-parse", "HEAD"], wt, 15)
        if _crev.get("ok"):
            out["commit"] = str(_crev.get("out") or "").strip().splitlines()[-1][:40]
    merged = False
    merge_conflict = False
    if auto_merge:
        if not str(_patch).strip():
            out["test"] = {"ok": False, "err": "no changes to merge"}
            out["merge"] = {"ok": False, "err": "no changes"}
        else:
            _test = _nt_test_run({"cwd": wt, "timeout": 120})
            out["test"] = _test
            if _test.get("ok"):
                _chk = _nt_run(["git", "-C", repo, "apply", "--check", _pf], repo, 60)
                if _chk.get("ok"):
                    _ap = _nt_run(["git", "-C", repo, "apply", "--whitespace=nowarn", _pf], repo, 60)
                    merged = bool(_ap.get("ok"))
                    out["merge"] = {"ok": merged, "out": str(_ap.get("out") or _ap.get("err") or "")[:800]}
                else:
                    # KONFLIKT: glavni repo se NE dira; worktree se CUVA za rucno rjesavanje.
                    merge_conflict = True
                    keep = True
                    out["merge"] = {"ok": False, "conflict": True,
                                    "err": "apply --check pao (konflikt sa glavnim repoom; main netaknut)",
                                    "out": str(_chk.get("out") or _chk.get("err") or "")[:800]}
            else:
                out["merge"] = {"ok": False, "err": "test failed"}
    if merge_conflict:
        keep = True
    cleaned = False
    branch_deleted = False
    if not keep:
        cleaned = _subagent_worktree_remove(repo, wt, branch=branch)
        if cleaned and branch:
            _bl = _nt_run(["git", "-C", repo, "branch", "--list", str(branch)], repo, 30)
            branch_deleted = bool(_bl.get("ok")) and not str(_bl.get("out") or "").strip()
        if cleaned:
            _subwt_reg_del(wt)
    try:
        if not keep and os.path.exists(_pf):
            os.remove(_pf)
    except Exception:
        pass
    out.update({"merged": merged, "merge_conflict": bool(merge_conflict),
                "cleaned": cleaned, "kept": bool(keep),
                "branch_deleted": bool(branch_deleted)})
    return out


