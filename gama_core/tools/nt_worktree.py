"""Extracted from gama_harness (_nt_worktree) into gama_core.tools.nt_worktree; live harness context resolved at call time."""


def _nt_worktree(harness, args):
    """WORKTREE_TOOL_V1: git worktree create|list|remove nad allowlist repo-om."""
    h = harness
    _GAMA_REPOS_DIR = h._GAMA_REPOS_DIR
    _nt_in_roots = h._nt_in_roots
    _nt_out_dir = h._nt_out_dir
    _nt_run = h._nt_run
    _re = h._re
    os = h.os
    action = str(args.get("action") or "list").strip().lower()
    if action not in ("create", "list", "remove"):
        return {"ok": False, "err": "action must be create|list|remove"}
    _repo = str(args.get("repo") or "workspace").strip()
    if not os.path.isabs(_repo):
        _repo = os.path.join(_GAMA_REPOS_DIR, _repo)
    repo = _nt_in_roots(_repo)
    if not repo or not os.path.isdir(repo):
        return {"ok": False, "code": 403, "err": "repo not allowed or does not exist: %s" % _repo}
    if not os.path.exists(os.path.join(repo, ".git")):
        return {"ok": False, "err": "not a git repo: %s" % repo}
    if action == "list":
        return _nt_run(["git", "-C", repo, "worktree", "list"], repo, 40)
    _nt_out_dir()
    name = str(args.get("name") or args.get("path") or "").strip()
    if action == "remove" and os.path.isabs(name):
        wtr = _nt_in_roots(name)
        if not wtr:
            return {"ok": False, "code": 403, "err": "worktree path not allowed: %s" % name}
        _r = _nt_run(["git", "-C", repo, "worktree", "remove", "--force", wtr], repo, 60)
        _r["worktree"] = wtr
        return _r
    if not _re.match(r'^[A-Za-z0-9._-]{1,60}$', name or ""):
        return {"ok": False, "err": "name must be [A-Za-z0-9._-]{1,60}"}
    wt = _nt_in_roots(os.path.join("/tmp", "wt-%s" % name), create=True) or os.path.join("/tmp", "wt-%s" % name)
    if action == "create":
        if os.path.exists(wt):
            return {"ok": False, "err": "worktree already exists: %s" % wt}
        _r = _nt_run(["git", "-C", repo, "worktree", "add", wt, "-b", "wt-%s" % name], repo, 60)
        _r["worktree"] = wt
        _r["branch"] = "wt-%s" % name
        return _r
    _r = _nt_run(["git", "-C", repo, "worktree", "remove", "--force", wt], repo, 60)
    _r["worktree"] = wt
    return _r

