"""Offline characterization tests for gama_try_fast_git_commit.try_fast_git_commit and the harness wrapper."""
import os
import re
import subprocess as real_subprocess
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gama_try_fast_git_commit import try_fast_git_commit  # noqa: E402

REPO = "/srv/proj"


class FakeOs:
    """Minimal os: only REPO (and REPO/.git) are directories by default."""

    def __init__(self, dirs=None):
        self.dirs = set(dirs if dirs is not None else {REPO, REPO + "/.git"})
        self.path = types.SimpleNamespace(isdir=lambda p: p in self.dirs, join=os.path.join)


class CP:
    def __init__(self, rc=0, out="", err=""):
        self.returncode, self.stdout, self.stderr = rc, out, err


class FakeGit:
    """Fake subprocess module emulating a tiny git state machine."""

    def __init__(self, branch="main", head="aaa", dirty=True, commit_rc=0, checkout_rc=0,
                 subject=None, status="", fail=None, new_head="bbb", move_head_on_fail=False):
        self.branch, self.head, self.dirty = branch, head, dirty
        self.commit_rc, self.checkout_rc = commit_rc, checkout_rc
        self.subject, self.status = subject, status
        self.fail = fail or {}
        self.new_head = new_head
        self.move_head_on_fail = move_head_on_fail
        self.calls = []
        self.last_msg = ""

    def run(self, args, **kw):
        self.calls.append((list(args), kw))
        assert args[:3] == ["git", "-C", REPO]
        sub = args[3:]
        key = sub[0]
        if key == "rev-parse" and sub[1:] == ["HEAD"]:
            key = "rev-head"
        if key in self.fail:
            raise self.fail[key]
        if key == "rev-parse":
            return CP(0, self.branch + "\n")
        if key == "rev-head":
            return CP(0, self.head + "\n")
        if key == "checkout":
            if self.checkout_rc == 0:
                self.branch = sub[2]
            return CP(self.checkout_rc, "", "boom" if self.checkout_rc else "")
        if key == "add":
            return CP(0)
        if key == "commit":
            self.last_msg = sub[2]
            if self.dirty and (self.commit_rc == 0 or self.move_head_on_fail):
                self.head = self.new_head
            return CP(self.commit_rc, "out-c", "err-c" if self.commit_rc else "")
        if key == "log":
            subj = self.subject if self.subject is not None else self.last_msg
            if sub[-1] == "--format=%h %s":
                return CP(0, "abc1234 %s\n" % subj)
            return CP(0, subj + "\n")
        if key == "status":
            return CP(0, self.status)
        raise AssertionError(sub)

    def subs(self):
        return [c[0][3] for c in self.calls]


def make_h(git=None, os_mod=None, off=None):
    logs = []
    tl = types.SimpleNamespace()
    if off is not None:
        tl.off = off
    h = types.SimpleNamespace(
        _TL_FAST=tl, _re=re, log=lambda m, *a, **k: logs.append(m),
        os=os_mod or FakeOs(), subprocess=git or FakeGit(),
    )
    h.logs = logs
    return h


def q(branch="feat/x", msg="add thing", extra=""):
    return "git commit na granu %s s porukom '%s' u %s %s" % (branch, msg, REPO, extra)


# ---------- gates ----------

@pytest.mark.parametrize("text", [None, "", "zdravo", "commit u " + REPO])
def test_no_git_word_returns_none(text):
    h = make_h()
    assert try_fast_git_commit(h, text) is None
    assert h.subprocess.calls == []


def test_no_commit_word_returns_none():
    h = make_h()
    assert try_fast_git_commit(h, "git status u %s" % REPO) is None
    assert h.subprocess.calls == []


def test_fastpath_off_returns_none():
    h = make_h(off=True)
    assert try_fast_git_commit(h, q()) is None
    assert h.subprocess.calls == []


def test_off_false_not_blocking():
    h = make_h(off=False)
    assert try_fast_git_commit(h, q())["ok"] is True


@pytest.mark.parametrize("word", ["push", "pull", "merge", "rebase", "clone", "tag", "stash",
                                  "revert", "reset", "PUSH"])
def test_excluded_git_ops_return_none(word):
    h = make_h()
    assert try_fast_git_commit(h, q(extra=word)) is None
    assert h.subprocess.calls == []


@pytest.mark.parametrize("word", ["popravi", "dodaj", "implementiraj", "napisi", "kreiraj",
                                  "refaktor", "pytest", "testove", "changelog", "README", "funkciju"])
def test_code_task_words_return_none(word):
    h = make_h()
    assert try_fast_git_commit(h, q(extra=word)) is None
    assert h.subprocess.calls == []


def test_no_branch_no_message_returns_none():
    h = make_h()
    assert try_fast_git_commit(h, "git commit u %s" % REPO) is None
    assert h.subprocess.calls == []


def test_no_project_path_returns_none():
    h = make_h()
    assert try_fast_git_commit(h, "git commit na grani feat/x") is None
    assert h.subprocess.calls == []


def test_path_not_a_git_repo_returns_none():
    h = make_h(os_mod=FakeOs({REPO}))  # no .git
    assert try_fast_git_commit(h, q()) is None
    assert h.subprocess.calls == []


def test_nonexistent_path_returns_none():
    h = make_h(os_mod=FakeOs(set()))
    assert try_fast_git_commit(h, q()) is None


def test_trailing_slash_stripped_and_first_valid_candidate():
    h = make_h(os_mod=FakeOs({REPO, REPO + "/.git", REPO + "/", "/nope"}))
    r = try_fast_git_commit(h, "git commit grana feat/x porukom 'm1' /nope/zz %s/" % REPO)
    assert r["ok"] is True and r["repo"] == REPO
    assert all(c[0][2] == REPO for c in h.subprocess.calls)


def test_real_tmp_path_repo_detected(tmp_path, monkeypatch):
    # real os.path with a real .git dir; text avoids the gate words by chdir-free relative symlink-free path
    repo = tmp_path / "r"
    (repo / ".git").mkdir(parents=True)
    git = FakeGit()
    # FakeGit asserts REPO; use a permissive subclass
    git.run_orig = git.run

    def run(args, **kw):
        args = list(args)
        args[2] = REPO
        return git.run_orig(args, **kw)
    git.run = run
    h = make_h(git, os_mod=os)
    txt = "git commit grana dev %s" % repo
    # tmp_path may contain gate words (e.g. "pytest"); only assert the invariant either way
    r = try_fast_git_commit(h, txt)
    if re.search(r"(?i)(popravi|dodaj|pytest|testov|push|pull|merge|tag|stash|reset)", txt):
        assert r is None
    else:
        assert r["ok"] is True and r["repo"] == str(repo)


# ---------- success flows ----------

def test_branch_switch_and_commit_success_shape():
    git = FakeGit(dirty=True)
    h = make_h(git)
    r = try_fast_git_commit(h, q("feat/x", "add thing"))
    assert r["ok"] is True and r["verified"] is True
    assert r["engine"] == "git_commit" and r["fastpath"] == "git_commit"
    assert r["steps"] == 1 and r["repo"] == REPO
    assert r["proof"]["verified"] is True and r["proof"]["edited"] == []
    assert r["proof"]["checks"] == ["git checkout/commit", "git log"]
    assert r["proof"]["note"] == "branch=feat/x commit=abc1234 add thing"
    assert "grana `feat/x`" in r["say"]
    assert "commit: `abc1234 add thing`" in r["say"]
    assert "status: cisto" in r["say"]
    assert "koraci: checkout -B feat/x rc=0; commit rc=0" in r["say"]
    assert git.subs() == ["rev-parse", "checkout", "rev-parse", "add", "commit", "rev-parse",
                          "log", "rev-parse", "log", "status"]
    assert git.calls[1][0] == ["git", "-C", REPO, "checkout", "-B", "feat/x"]
    assert git.calls[3][0] == ["git", "-C", REPO, "add", "-A"]
    assert git.calls[4][0] == ["git", "-C", REPO, "commit", "-m", "add thing"]
    assert any(m.startswith("GIT_COMMIT_V1: %s branch=feat/x" % REPO) for m in h.logs)


def test_subprocess_kwargs_capture_text_timeout():
    git = FakeGit()
    try_fast_git_commit(make_h(git), q())
    for _, kw in git.calls:
        assert kw["capture_output"] is True and kw["text"] is True and kw["timeout"] in (20, 30)


def test_already_on_branch_skips_checkout():
    git = FakeGit(branch="feat/x")
    r = try_fast_git_commit(make_h(git), q("feat/x"))
    assert r["ok"] is True
    assert "checkout" not in git.subs()
    assert "koraci: commit rc=0" in r["say"]


def test_branch_only_no_message_no_commit():
    git = FakeGit()
    r = try_fast_git_commit(make_h(git), "git commit na granu dev u %s" % REPO)
    assert r["ok"] is True
    assert "commit" not in git.subs() and "add" not in git.subs()
    assert git.subs()[:2] == ["rev-parse", "checkout"]
    assert "koraci: checkout -B dev rc=0" in r["say"]


def test_message_only_no_branch_commits_current():
    git = FakeGit(branch="main")
    r = try_fast_git_commit(make_h(git), 'git commit s porukom "hello world" %s' % REPO)
    assert r["ok"] is True
    assert "checkout" not in git.subs()
    assert git.last_msg == "hello world"
    assert "grana `main`" in r["say"]


def test_message_unquoted_fallback_at_end():
    git = FakeGit()
    r = try_fast_git_commit(make_h(git), "git commit %s porukom fix stvari" % REPO)
    assert r["ok"] is True and git.last_msg == "fix stvari"


def test_message_backtick_with_colon_key():
    git = FakeGit()
    r = try_fast_git_commit(make_h(git), "git commit %s message: `hi there`" % REPO)
    assert r["ok"] is True and git.last_msg == "hi there"


def test_branch_with_backticks_parsed():
    git = FakeGit()
    try_fast_git_commit(make_h(git), "git commit branch `rel/1.0` %s" % REPO)
    assert ["git", "-C", REPO, "checkout", "-B", "rel/1.0"] in [c[0] for c in git.calls]


def test_status_dirty_single_and_multi_lines():
    git = FakeGit(status=" M a.py\n")
    r = try_fast_git_commit(make_h(git), q())
    assert "status: M a.py\n" in r["say"] + "\n" or r["say"].count("+") == 0
    assert "+" not in r["say"].split("status:")[1].split("\n")[0]
    git = FakeGit(status=" M a.py\n?? b\n?? c\n")
    r = try_fast_git_commit(make_h(git), q())
    assert "status: M a.py +2" in r["say"]


def test_long_hash_line_and_status_truncated():
    git = FakeGit(subject="x" * 200, status="?? " + "y" * 200)
    r = try_fast_git_commit(make_h(git), q(msg="x" * 100))
    assert r["ok"] is True
    line = "abc1234 " + "x" * 200
    assert r["proof"]["note"] == "branch=feat/x commit=" + line[:40]
    assert "`" + line[:90] + "`" in r["say"]
    assert len(r["say"].split("status: ")[1].split("\n")[0]) == 80


def test_message_substring_either_direction_accepted():
    assert try_fast_git_commit(make_h(FakeGit(subject="add thing (#12)")), q(msg="add thing"))["ok"] is True
    assert try_fast_git_commit(make_h(FakeGit(subject="thing")), q(msg="add thing"))["ok"] is True


# ---------- None / failure paths ----------

def test_nothing_to_commit_returns_none_and_logs():
    git = FakeGit(dirty=False, commit_rc=1)
    h = make_h(git)
    assert try_fast_git_commit(h, q()) is None
    assert any("nema novog commita" in m for m in h.logs)


def test_empty_new_head_returns_none():
    git = FakeGit(head="", new_head="")
    h = make_h(git)
    assert try_fast_git_commit(h, q()) is None
    assert any("nema novog commita" in m for m in h.logs)


def test_subject_mismatch_returns_none():
    git = FakeGit(subject="completely different")
    h = make_h(git)
    assert try_fast_git_commit(h, q(msg="add thing")) is None
    assert any("poruka se ne poklapa (completely different)" in m for m in h.logs)


def test_checkout_failure_result_shape():
    git = FakeGit(checkout_rc=1)
    r = try_fast_git_commit(make_h(git), q())
    assert r == {"ok": False, "say": "Git branch was not created:boom", "steps": 1,
                 "engine": "git_commit", "fastpath": "git_commit", "verified": False}
    assert "commit" not in git.subs()


def test_commit_nonzero_but_head_moved_reports_failure():
    git = FakeGit(commit_rc=1, move_head_on_fail=True)
    r = try_fast_git_commit(make_h(git), q())
    assert r == {"ok": False, "say": "Commit failed:err-c", "steps": 1,
                 "engine": "git_commit", "fastpath": "git_commit", "verified": False}


def test_head_rev_parse_exception_treated_as_empty():
    git = FakeGit(fail={"rev-head": OSError("x")})
    h = make_h(git)
    assert try_fast_git_commit(h, q()) is None
    assert any("nema novog commita" in m for m in h.logs)


def test_checkout_exception_returns_none_and_logs_error():
    git = FakeGit(fail={"checkout": RuntimeError("kaput")})
    h = make_h(git)
    assert try_fast_git_commit(h, q()) is None
    assert any(m.startswith("GIT_COMMIT_V1 greska: kaput") for m in h.logs)


def test_commit_timeout_returns_none():
    git = FakeGit(fail={"commit": real_subprocess.TimeoutExpired("git", 30)})
    h = make_h(git)
    assert try_fast_git_commit(h, q()) is None
    assert any("GIT_COMMIT_V1 greska" in m for m in h.logs)


def test_final_status_exception_returns_none():
    git = FakeGit(fail={"status": OSError("nogit")})
    assert try_fast_git_commit(make_h(git), q()) is None


def test_log_failure_inside_except_swallowed():
    git = FakeGit(fail={"checkout": RuntimeError("x")})
    h = make_h(git)

    def bad_log(*a, **k):
        raise ValueError("log broken")
    h.log = bad_log
    assert try_fast_git_commit(h, q()) is None


def test_none_stdout_handled():
    git = FakeGit()
    orig = git.run

    def run(args, **kw):
        r = orig(args, **kw)
        if args[3] == "status":
            r.stdout = None
        return r
    git.run = run
    assert "status: cisto" in try_fast_git_commit(make_h(git), q())["say"]


# ---------- wrapper ----------

def test_wrapper_source_delegates():
    src = (ROOT / "gama_harness.py").read_text(encoding="utf-8", errors="replace")
    assert "from gama_try_fast_git_commit import try_fast_git_commit as try_fast_git_commit_core" in src
    assert ("def try_fast_git_commit(text):\n"
            "    return try_fast_git_commit_core(sys.modules[__name__], text)") in src


def test_wrapper_forwarding_behaviour():
    mod = types.ModuleType("fake_harness_gc")
    h = make_h(FakeGit())
    mod.__dict__.update(vars(h))
    mod.sys = sys
    mod.try_fast_git_commit_core = try_fast_git_commit
    exec("def try_fast_git_commit(text):\n    return try_fast_git_commit_core(sys.modules[__name__], text)\n",
         mod.__dict__)
    sys.modules[mod.__name__] = mod
    try:
        r = mod.try_fast_git_commit(q())
        assert r["fastpath"] == "git_commit" and r["ok"] is True
        assert mod.try_fast_git_commit("zdravo") is None
    finally:
        sys.modules.pop(mod.__name__, None)
