"""Offline characterization tests for gama_subagent_worktree and the harness wrappers."""
import json
import os
import re
import shutil
import sys
import threading
import time
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import gama_subagent_worktree as M  # noqa: E402


class Env:
    """Fake harness namespace with scripted git/test commands."""

    def __init__(self, tmp_path):
        self.tmp = tmp_path
        self.base = tmp_path / "base"
        self.base.mkdir()
        self.repo = tmp_path / "repo"
        self.repo.mkdir()
        self.calls = []
        self.handlers = []  # list of (predicate(args), result)
        self.diff_text = ""
        self.diff_raises = None
        self.test_result = {"ok": True}
        self.test_calls = []
        self.listed = None
        h = types.SimpleNamespace()
        h._SUBWT_BASE = str(self.base)
        h._SUBWT_LOCK = threading.RLock()
        h._SUBWT_NAME_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
        h.os = os
        h.shutil = shutil
        h.json = json
        h.time = time
        h._nt_run = self._nt_run
        h._nt_test_run = self._nt_test_run
        h._subagent_owner = lambda o=None: str(o or "me")
        h._subagent_repo = lambda hint: str(self.repo) if hint else None
        h.subprocess = types.SimpleNamespace(
            run=self._sp_run, PIPE=-1)
        # live seams -> core functions
        h._subwt_reg_path = lambda: M.subwt_reg_path(h)
        h._subwt_reg_load = lambda: M.subwt_reg_load(h)
        h._subwt_reg_save = lambda reg: M.subwt_reg_save(h, reg)
        h._subwt_reg_get = lambda wt: M.subwt_reg_get(h, wt)
        h._subwt_reg_set = lambda wt, meta: M.subwt_reg_set(h, wt, meta)
        h._subwt_reg_del = lambda wt: M.subwt_reg_del(h, wt)
        h._subagent_worktree_verify = lambda *a, **k: M.subagent_worktree_verify(h, *a, **k)
        h._subagent_worktree_remove = lambda *a, **k: M.subagent_worktree_remove(h, *a, **k)
        self.h = h

    def _nt_run(self, args, cwd, timeout, **kw):
        self.calls.append((list(args), kw))
        for pred, res in self.handlers:
            if pred(args):
                return res(args) if callable(res) else res
        return {"ok": True, "out": ""}

    def _nt_test_run(self, spec):
        self.test_calls.append(spec)
        return self.test_result

    def _sp_run(self, args, stdout=None, **kw):
        if self.diff_raises:
            raise self.diff_raises
        if stdout is not None and self.diff_text:
            stdout.write(self.diff_text)
        return types.SimpleNamespace(returncode=0)

    def on(self, *needles, res):
        self.handlers.append((lambda a, n=needles: all(x in a for x in n), res))

    def cmds(self):
        return [c[0] for c in self.calls]

    def make_wt(self, name="w1", git=True):
        wt = self.base / name
        wt.mkdir()
        if git:
            (wt / ".git").write_text("gitdir: x")
        return os.path.realpath(str(wt))

    def porcelain(self, *paths, top=None):
        top = top or os.path.realpath(str(self.repo))
        self.on("rev-parse", res={"ok": True, "out": top + "\n"})
        out = "".join("worktree %s\n\n" % p for p in (os.path.realpath(str(self.repo)),) + paths)
        self.on("worktree", "list", res={"ok": True, "out": out})


@pytest.fixture
def env(tmp_path):
    return Env(tmp_path)


# ---------------------------------------------------------------- registry

def test_reg_path(env):
    assert M.subwt_reg_path(env.h) == os.path.join(str(env.base), "_registry.json")


def test_reg_load_missing_corrupt_nondict(env):
    assert M.subwt_reg_load(env.h) == {}
    p = M.subwt_reg_path(env.h)
    Path(p).write_text("{not json")
    assert M.subwt_reg_load(env.h) == {}
    Path(p).write_text("[1,2]")
    assert M.subwt_reg_load(env.h) == {}
    Path(p).write_text('{"a": 1}')
    assert M.subwt_reg_load(env.h) == {"a": 1}


def test_reg_save_prunes_missing_dirs_and_writes_atomically(env):
    wt = env.make_wt("keep")
    M.subwt_reg_save(env.h, {wt: {"owner": "x"}, "/nonexistent/zzz": {"owner": "y"}})
    assert json.loads(Path(M.subwt_reg_path(env.h)).read_text()) == {wt: {"owner": "x"}}
    assert [f for f in os.listdir(env.base) if ".tmp-" in f] == []


def test_reg_save_creates_base_and_handles_none(env):
    shutil.rmtree(env.base)
    M.subwt_reg_save(env.h, None)
    assert json.loads(Path(M.subwt_reg_path(env.h)).read_text()) == {}


def test_reg_save_swallows_errors(env):
    env.h._SUBWT_BASE = "/proc/definitely/not/writable"
    M.subwt_reg_save(env.h, {"a": 1})  # must not raise


def test_reg_set_get_del_roundtrip(env):
    wt = env.make_wt("a")
    assert M.subwt_reg_get(env.h, wt) is None
    M.subwt_reg_set(env.h, wt, {"owner": "o"})
    assert M.subwt_reg_get(env.h, wt) == {"owner": "o"}
    # symlink resolves to same key
    link = env.tmp / "link"
    os.symlink(wt, link)
    assert M.subwt_reg_get(env.h, str(link)) == {"owner": "o"}
    M.subwt_reg_del(env.h, wt)
    assert M.subwt_reg_get(env.h, wt) is None


def test_reg_del_unknown_does_not_save(env):
    called = []
    env.h._subwt_reg_save = lambda reg: called.append(reg)
    M.subwt_reg_del(env.h, "/nope")
    assert called == []


def test_reg_set_on_corrupt_file_recovers(env):
    wt = env.make_wt("a")
    Path(M.subwt_reg_path(env.h)).write_text("garbage")
    M.subwt_reg_set(env.h, wt, {"owner": "o"})
    assert M.subwt_reg_get(env.h, wt) == {"owner": "o"}


def test_reg_uses_lock(env):
    events = []

    class L:
        def __enter__(s):
            events.append("in")

        def __exit__(s, *a):
            events.append("out")

    env.h._SUBWT_LOCK = L()
    M.subwt_reg_get(env.h, "/x")
    M.subwt_reg_set(env.h, "/x", {})
    M.subwt_reg_del(env.h, "/x")
    assert events == ["in", "out"] * 3


def test_reg_key_fallback_when_realpath_fails(env):
    class BadOS:
        def __getattr__(s, n):
            return getattr(os, n)

        class path:
            @staticmethod
            def realpath(p):
                raise ValueError("x")

            join = staticmethod(os.path.join)
            isdir = staticmethod(lambda p: True)

    env.h.os = BadOS()
    env.h._subwt_reg_load = lambda: {"zz": 5}
    assert M.subwt_reg_get(env.h, "zz") == 5


# ---------------------------------------------------------------- verify

def test_verify_missing_args(env):
    for r, w in (("", "x"), ("x", ""), (None, None)):
        r_ = M.subagent_worktree_verify(env.h, r, w)
        assert r_["ok"] is False and r_["code"] == 400


def test_verify_outside_base(env):
    r = M.subagent_worktree_verify(env.h, str(env.repo), str(env.tmp / "other"))
    assert r["code"] == 403 and "is not in" in r["err"]
    # prefix trick: base2 shares prefix
    (env.tmp / "base2").mkdir()
    r = M.subagent_worktree_verify(env.h, str(env.repo), str(env.tmp / "base2"))
    assert r["code"] == 403


def test_verify_bad_name(env):
    d = env.base / "bad name"
    d.mkdir()
    r = M.subagent_worktree_verify(env.h, str(env.repo), str(d))
    assert r["code"] == 403 and "name" in r["err"]


def test_verify_missing_dir_and_no_git(env):
    r = M.subagent_worktree_verify(env.h, str(env.repo), str(env.base / "nope"))
    assert r["code"] == 404
    wt = env.make_wt("nogit", git=False)
    r = M.subagent_worktree_verify(env.h, str(env.repo), wt)
    assert r["code"] == 403 and "not a git worktree" in r["err"]


def test_verify_repo_not_git_and_not_toplevel(env):
    wt = env.make_wt()
    env.on("rev-parse", res={"ok": False})
    assert "not a git repository" in M.subagent_worktree_verify(env.h, str(env.repo), wt)["err"]
    env.handlers.clear()
    env.on("rev-parse", res={"ok": True, "out": "/elsewhere\n"})
    assert "top-level" in M.subagent_worktree_verify(env.h, str(env.repo), wt)["err"]
    env.handlers.clear()
    env.on("rev-parse", res={"ok": True, "out": "  \n"})
    assert "top-level" in M.subagent_worktree_verify(env.h, str(env.repo), wt)["err"]


def test_verify_worktree_list_failures(env):
    wt = env.make_wt()
    env.on("rev-parse", res={"ok": True, "out": os.path.realpath(str(env.repo))})
    env.on("worktree", "list", res={"ok": False, "err": "boom"})
    r = M.subagent_worktree_verify(env.h, str(env.repo), wt)
    assert r["code"] == 403 and "boom" in r["err"]
    env.handlers.clear()
    env.porcelain()  # wt not listed
    r = M.subagent_worktree_verify(env.h, str(env.repo), wt)
    assert "not registered as a worktree" in r["err"]


def test_verify_unregistered(env):
    wt = env.make_wt()
    env.porcelain(wt)
    r = M.subagent_worktree_verify(env.h, str(env.repo), wt, owner="a")
    assert r["ok"] is False and r["code"] == 403 and r["owner"] == "a"
    assert r["worktree"] == wt
    r = M.subagent_worktree_verify(env.h, str(env.repo), wt, owner="a", allow_unregistered=True)
    assert r["ok"] is True and r["meta"] == {} and r["branch"] is None and r["owner"] == "a"


def test_verify_registered_ok_and_mismatches(env):
    wt = env.make_wt()
    env.porcelain(wt)
    rr = os.path.realpath(str(env.repo))
    M.subwt_reg_set(env.h, wt, {"owner": "a", "repo": rr, "branch": "subwt-w1"})
    r = M.subagent_worktree_verify(env.h, str(env.repo), wt, owner="a")
    assert r["ok"] and r["branch"] == "subwt-w1" and r["repo"] == rr and r["worktree"] == wt
    r = M.subagent_worktree_verify(env.h, str(env.repo), wt, owner="b")
    assert r["ok"] is False and "vlasnik" in r["err"]
    M.subwt_reg_set(env.h, wt, {"owner": "a", "repo": "/other/repo"})
    r = M.subagent_worktree_verify(env.h, str(env.repo), wt, owner="a")
    assert r["ok"] is False and "drugom repou" in r["err"]


def test_verify_default_owner_via_seam(env):
    wt = env.make_wt()
    env.porcelain(wt)
    M.subwt_reg_set(env.h, wt, {"owner": "me"})
    assert M.subagent_worktree_verify(env.h, str(env.repo), wt)["ok"] is True


# ---------------------------------------------------------------- remove

def test_remove_cleans_dir_registry_and_branch(env):
    wt = env.make_wt()
    M.subwt_reg_set(env.h, wt, {"owner": "o"})
    assert M.subagent_worktree_remove(env.h, str(env.repo), wt, branch="subwt-w1") is True
    assert not os.path.exists(wt)
    assert M.subwt_reg_get(env.h, wt) is None
    cmds = env.cmds()
    assert ["git", "-C", str(env.repo), "worktree", "prune"] in cmds
    assert ["git", "-C", str(env.repo), "branch", "-D", "subwt-w1"] in cmds


def test_remove_no_branch_skips_delete(env):
    wt = env.make_wt()
    assert M.subagent_worktree_remove(env.h, str(env.repo), wt) is True
    assert not any("-D" in c for c in env.cmds())


def test_remove_not_gone_keeps_registry_and_branch(env):
    wt = env.make_wt()
    M.subwt_reg_set(env.h, wt, {"owner": "o"})
    env.h.shutil = types.SimpleNamespace(rmtree=lambda *a, **k: None)
    assert M.subagent_worktree_remove(env.h, str(env.repo), wt, branch="b") is False
    assert M.subwt_reg_get(env.h, wt) == {"owner": "o"}
    assert not any("-D" in c for c in env.cmds())


def test_remove_swallows_exceptions(env):
    wt = env.make_wt()

    def boom(*a, **k):
        raise RuntimeError("x")

    env.h.shutil = types.SimpleNamespace(rmtree=boom)
    env.h._nt_run = boom
    assert M.subagent_worktree_remove(env.h, str(env.repo), wt, branch="b") is False


# ---------------------------------------------------------------- create

def test_create_no_repo(env):
    wt, info = M.subagent_worktree_create(env.h, "", "s1")
    assert wt is None and info["ok"] is False and "no .git" in info["err"]


def test_create_bad_sub_id(env):
    for sid in ("", "a b", "x/y", "a" * 65, None):
        wt, info = M.subagent_worktree_create(env.h, "hint", sid)
        assert wt is None and info["code"] == 400


def test_create_success_registers_meta(env):
    wt, info = M.subagent_worktree_create(env.h, "hint", "s1", owner="own")
    expect = os.path.join(str(env.base), "s1")
    assert wt == expect
    assert info == {"ok": True, "repo": str(env.repo), "worktree": expect,
                    "branch": "subwt-s1", "owner": "own"}
    cmds = env.cmds()
    assert ["git", "-C", str(env.repo), "branch", "-D", "subwt-s1"] in cmds
    assert ["git", "-C", str(env.repo), "worktree", "add", "-b", "subwt-s1", expect, "HEAD"] in cmds
    # registry only retains existing dirs; create dir as git would, then re-set
    os.makedirs(expect)
    M.subwt_reg_set(env.h, expect, {"owner": "own", "branch": "subwt-s1"})
    assert M.subwt_reg_get(env.h, expect)["owner"] == "own"


def test_create_meta_fields(env):
    captured = {}
    env.h._subwt_reg_set = lambda w, m: captured.update(w=w, m=m)
    before = int(time.time())
    wt, _ = M.subagent_worktree_create(env.h, "hint", " s2 ")
    m = captured["m"]
    assert m["sub_id"] == "s2" and m["owner"] == "me" and m["branch"] == "subwt-s2"
    assert m["repo"] == str(env.repo) and m["worktree"] == wt and m["created"] >= before


def test_create_existing_path_removed_with_old_branch(env):
    wt = env.make_wt("s3")
    M.subwt_reg_set(env.h, wt, {"branch": "oldbranch"})
    seen = []
    env.h._subagent_worktree_remove = lambda repo, w, branch=None: seen.append((repo, w, branch))
    M.subagent_worktree_create(env.h, "hint", "s3")
    assert seen == [(str(env.repo), os.path.join(str(env.base), "s3"), "oldbranch")]


def test_create_fallback_detached(env):
    def add(a):
        return {"ok": False, "err": "no HEAD"} if "-b" in a else {"ok": True, "out": ""}

    env.on("worktree", "add", res=add)
    wt, info = M.subagent_worktree_create(env.h, "hint", "s4")
    assert wt and info["ok"] and info["branch"] is None
    assert any("--detach" in c for c in env.cmds())
    assert any(c[-2:] == ["worktree", "prune"] for c in env.cmds())


def test_create_fallback_removes_partial_dir(env):
    partial = os.path.join(str(env.base), "s5")

    def add(a):
        if "-b" in a:
            os.makedirs(partial, exist_ok=True)
            return {"ok": False, "err": "x"}
        assert not os.path.exists(partial)
        return {"ok": True}

    env.on("worktree", "add", res=add)
    wt, info = M.subagent_worktree_create(env.h, "hint", "s5")
    assert wt == partial and info["ok"]


def test_create_both_fail(env):
    env.on("worktree", "add", res={"ok": False, "err": "E" * 500})
    wt, info = M.subagent_worktree_create(env.h, "hint", "s6")
    assert wt is None and info["ok"] is False
    assert info["err"].startswith("worktree add pao: ") and len(info["err"]) == len("worktree add pao: ") + 300
    assert info["repo"] == str(env.repo)
    assert info["worktree"] == os.path.join(str(env.base), "s6")


def test_create_makedirs_failure_ignored(env):
    env.h.os = types.SimpleNamespace(
        makedirs=lambda *a, **k: (_ for _ in ()).throw(OSError("x")),
        path=os.path)
    wt, info = M.subagent_worktree_create(env.h, "hint", "s7")
    assert info["ok"] is True


# ---------------------------------------------------------------- finish

def _setup_finish(env, name, diff="diff --git a b\n+x\n", owner="me", branch="subwt-x", sub_id="sid"):
    wt = env.make_wt(name)
    env.porcelain(wt)
    rr = os.path.realpath(str(env.repo))
    M.subwt_reg_set(env.h, wt, {"owner": owner, "repo": rr, "branch": branch, "sub_id": sub_id})
    env.diff_text = diff
    return wt


def _cleanup_patch(wt):
    p = "/tmp/subwt_%s.patch" % os.path.basename(wt)
    if os.path.exists(p):
        os.remove(p)


def test_finish_auth_failure(env):
    wt = env.make_wt("fa")
    env.porcelain(wt)  # unregistered
    r = M.subagent_worktree_finish(env.h, str(env.repo), wt)
    assert r == {"ok": False, "code": 403, "err": "worktree has no owner (not created through subagent)",
                 "auth": "failed", "repo": str(env.repo), "worktree": wt,
                 "merged": False, "cleaned": False, "kept": False}
    assert not any("add" in c and "-A" in c for c in env.cmds())


def test_finish_no_changes_cleans_up(env):
    wt = _setup_finish(env, "fnc", diff="")
    try:
        r = M.subagent_worktree_finish(env.h, str(env.repo), wt)
        assert r["ok"] and r["changed"] is False and r["patch_bytes"] == 0
        assert r["auth"] == "ok" and r["owner"] == "me"
        assert "commit_ok" not in r
        assert r["cleaned"] is True and r["kept"] is False and r["merged"] is False
        assert not os.path.exists(wt)
        assert M.subwt_reg_get(env.h, wt) is None
    finally:
        _cleanup_patch(wt)


def test_finish_commit_identity_and_sha(env):
    wt = _setup_finish(env, "fcm", sub_id="mysub")
    env.on("commit", res={"ok": True})
    # prepend: generic porcelain rev-parse handler would otherwise match HEAD first
    env.handlers.insert(0, (lambda a: "rev-parse" in a and "HEAD" in a, {"ok": True, "out": "abc123\n"}))
    try:
        r = M.subagent_worktree_finish(env.h, str(env.repo), wt, keep=True)
        assert r["changed"] and r["commit_ok"] is True and r["commit"] == "abc123"
        assert r["patch_bytes"] == len(env.diff_text) and r["diff"] == env.diff_text
        commit = [(c, k) for c, k in env.calls if "commit" in c][0]
        assert "subagent(mysub): worktree change" in commit[0]
        assert commit[1]["env_extra"]["GIT_AUTHOR_EMAIL"] == "subagent@gamacode.local"
        assert r["kept"] is True and r["cleaned"] is False and os.path.isdir(wt)
    finally:
        _cleanup_patch(wt)


def test_finish_commit_failure_reported(env):
    wt = _setup_finish(env, "fcf")
    env.on("commit", res={"ok": False, "err": "nope"})
    env.handlers.insert(0, (lambda a: "rev-parse" in a and "HEAD" in a, {"ok": False}))
    try:
        r = M.subagent_worktree_finish(env.h, str(env.repo), wt, keep=True)
        assert r["commit_ok"] is False and r["commit_err"] == "nope" and "commit" not in r
    finally:
        _cleanup_patch(wt)


def test_finish_diff_exception(env):
    wt = _setup_finish(env, "fde")
    env.diff_raises = RuntimeError("diffboom")
    try:
        r = M.subagent_worktree_finish(env.h, str(env.repo), wt, keep=True)
        assert r["diff_err"] == "diffboom" and r["changed"] is False and r["patch_bytes"] == 0
    finally:
        _cleanup_patch(wt)


def test_finish_diff_stat_included(env):
    wt = _setup_finish(env, "fds")
    env.on("--stat", res={"ok": True, "out": "1 file changed"})
    try:
        r = M.subagent_worktree_finish(env.h, str(env.repo), wt, keep=True)
        assert r["diff_stat"] == "1 file changed"
    finally:
        _cleanup_patch(wt)


def test_finish_auto_merge_no_changes(env):
    wt = _setup_finish(env, "fam0", diff="")
    try:
        r = M.subagent_worktree_finish(env.h, str(env.repo), wt, auto_merge=True)
        assert r["test"] == {"ok": False, "err": "no changes to merge"}
        assert r["merge"] == {"ok": False, "err": "no changes"}
        assert r["merged"] is False and env.test_calls == []
    finally:
        _cleanup_patch(wt)


def test_finish_auto_merge_test_failure(env):
    wt = _setup_finish(env, "famtf")
    env.test_result = {"ok": False}
    try:
        r = M.subagent_worktree_finish(env.h, str(env.repo), wt, auto_merge=True)
        assert r["merge"] == {"ok": False, "err": "test failed"}
        assert r["merged"] is False and env.test_calls == [{"cwd": wt, "timeout": 120}]
        assert r["cleaned"] is True
    finally:
        _cleanup_patch(wt)


def test_finish_auto_merge_success_cleans_and_deletes_branch(env):
    wt = _setup_finish(env, "famok", branch="subwt-famok")
    env.on("apply", "--check", res={"ok": True})
    env.on("apply", "--whitespace=nowarn", res={"ok": True, "out": "applied"})
    env.on("branch", "--list", res={"ok": True, "out": ""})
    try:
        r = M.subagent_worktree_finish(env.h, str(env.repo), wt, auto_merge=True)
        assert r["merged"] is True and r["merge"] == {"ok": True, "out": "applied"}
        assert r["cleaned"] is True and r["branch_deleted"] is True and r["kept"] is False
        assert r["merge_conflict"] is False
        assert not os.path.exists("/tmp/subwt_famok.patch")
        assert ["git", "-C", os.path.realpath(str(env.repo)), "branch", "-D", "subwt-famok"] in env.cmds()
    finally:
        _cleanup_patch(wt)


def test_finish_branch_still_listed(env):
    wt = _setup_finish(env, "fbl", branch="subwt-fbl")
    env.on("branch", "--list", res={"ok": True, "out": "  subwt-fbl\n"})
    try:
        r = M.subagent_worktree_finish(env.h, str(env.repo), wt)
        assert r["cleaned"] is True and r["branch_deleted"] is False
    finally:
        _cleanup_patch(wt)


def test_finish_apply_failure_not_merged(env):
    wt = _setup_finish(env, "fapf")
    env.on("apply", "--check", res={"ok": True})
    env.on("apply", "--whitespace=nowarn", res={"ok": False, "err": "bad"})
    try:
        r = M.subagent_worktree_finish(env.h, str(env.repo), wt, auto_merge=True)
        assert r["merged"] is False and r["merge"] == {"ok": False, "out": "bad"}
    finally:
        _cleanup_patch(wt)


def test_finish_conflict_forces_keep(env):
    wt = _setup_finish(env, "fcon")
    env.on("apply", "--check", res={"ok": False, "err": "conflict"})
    try:
        r = M.subagent_worktree_finish(env.h, str(env.repo), wt, auto_merge=True, keep=False)
        assert r["merge_conflict"] is True and r["kept"] is True and r["cleaned"] is False
        assert r["merged"] is False
        assert r["merge"]["conflict"] is True and r["merge"]["out"] == "conflict"
        assert os.path.isdir(wt) and os.path.exists("/tmp/subwt_fcon.patch")
    finally:
        _cleanup_patch(wt)


def test_finish_keep_true_preserves_worktree_and_registry(env):
    wt = _setup_finish(env, "fkeep")
    try:
        r = M.subagent_worktree_finish(env.h, str(env.repo), wt, keep=True)
        assert r["kept"] is True and r["cleaned"] is False and r["branch_deleted"] is False
        assert M.subwt_reg_get(env.h, wt) is not None
        assert os.path.exists("/tmp/subwt_fkeep.patch")
    finally:
        _cleanup_patch(wt)


def test_finish_allow_unregistered(env):
    wt = env.make_wt("fun")
    env.porcelain(wt)
    env.diff_text = ""
    try:
        r = M.subagent_worktree_finish(env.h, str(env.repo), wt, allow_unregistered=True)
        assert r["ok"] and r["branch"] is None and r["cleaned"] is True
    finally:
        _cleanup_patch(wt)


def test_finish_owner_forwarded_to_verify(env):
    wt = _setup_finish(env, "fow", owner="alice")
    r = M.subagent_worktree_finish(env.h, str(env.repo), wt, owner="bob")
    assert r["ok"] is False and r["auth"] == "failed" and "vlasnik" in r["err"]
    _cleanup_patch(wt)


# ---------------------------------------------------------------- wrappers

@pytest.fixture(scope="module")
def gh():
    try:
        import gama_harness
    except Exception as e:  # pragma: no cover
        pytest.skip("gama_harness not importable: %r" % (e,))
    return gama_harness


def test_wrapper_simple_delegation(gh, monkeypatch):
    seen = []
    for name in ("path", "load"):
        monkeypatch.setattr(gh, "_subwt_reg_%s_core" % name,
                            lambda h, _n=name: seen.append((_n, h)) or _n)
    assert gh._subwt_reg_path() == "path" and gh._subwt_reg_load() == "load"
    assert all(h is gh for _, h in seen)
    monkeypatch.setattr(gh, "_subwt_reg_save_core", lambda h, reg: ("save", h, reg))
    assert gh._subwt_reg_save({"a": 1}) == ("save", gh, {"a": 1})
    monkeypatch.setattr(gh, "_subwt_reg_get_core", lambda h, wt: ("get", wt))
    monkeypatch.setattr(gh, "_subwt_reg_set_core", lambda h, wt, m: ("set", wt, m))
    monkeypatch.setattr(gh, "_subwt_reg_del_core", lambda h, wt: ("del", wt))
    assert gh._subwt_reg_get("w") == ("get", "w")
    assert gh._subwt_reg_set("w", {1: 2}) == ("set", "w", {1: 2})
    assert gh._subwt_reg_del("w") == ("del", "w")


def test_wrapper_kwarg_forwarding(gh, monkeypatch):
    monkeypatch.setattr(gh, "_subagent_worktree_verify_core",
                        lambda h, repo, wt, owner=None, allow_unregistered=False:
                        ("v", repo, wt, owner, allow_unregistered))
    assert gh._subagent_worktree_verify("r", "w") == ("v", "r", "w", None, False)
    assert gh._subagent_worktree_verify("r", "w", owner="o", allow_unregistered=True) == \
        ("v", "r", "w", "o", True)
    monkeypatch.setattr(gh, "_subagent_worktree_remove_core",
                        lambda h, repo, wt, branch=None: ("rm", repo, wt, branch))
    assert gh._subagent_worktree_remove("r", "w", branch="b") == ("rm", "r", "w", "b")
    monkeypatch.setattr(gh, "_subagent_worktree_create_core",
                        lambda h, hint, sid, owner=None: ("c", hint, sid, owner))
    assert gh._subagent_worktree_create("h", "s", owner="o") == ("c", "h", "s", "o")
    monkeypatch.setattr(gh, "_subagent_worktree_finish_core",
                        lambda h, repo, wt, auto_merge=False, keep=False, owner=None,
                        allow_unregistered=False: (h is gh, repo, wt, auto_merge, keep, owner,
                                                   allow_unregistered))
    assert gh._subagent_worktree_finish("r", "w") == (True, "r", "w", False, False, None, False)
    assert gh._subagent_worktree_finish("r", "w", auto_merge=True, keep=True, owner="o",
                                        allow_unregistered=True) == \
        (True, "r", "w", True, True, "o", True)


def test_wrapper_live_seam_reg_path(gh, monkeypatch):
    monkeypatch.setattr(gh, "_SUBWT_BASE", "/tmp/xx_subwt_seam")
    assert gh._subwt_reg_path() == "/tmp/xx_subwt_seam/_registry.json"
