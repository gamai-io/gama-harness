"""Offline characterization tests for gama_try_fast_git_summary.try_fast_git_summary and the harness wrapper."""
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

from gama_try_fast_git_summary import try_fast_git_summary  # noqa: E402


class FakeTime:
    def __init__(self):
        self.vals = [100.0, 100.25]
        self.i = 0

    def time(self):
        v = self.vals[min(self.i, len(self.vals) - 1)]
        self.i += 1
        return v


class FakeSub:
    def __init__(self, status="", numstat="", branch="main\n", head="abc1234 msg\n", raises=None):
        self.out = {"status": status, "diff": numstat, "rev-parse": branch, "log": head}
        self.calls = []
        self.raises = raises

    def run(self, cmd, **kw):
        self.calls.append((cmd, kw))
        if self.raises:
            raise self.raises
        return types.SimpleNamespace(stdout=self.out[cmd[3]], stderr="", returncode=0)


def make_h(sub=None, off=None, os_mod=os, log=None):
    logs = []
    tl = types.SimpleNamespace()
    if off is not None:
        tl.off = off
    h = types.SimpleNamespace(
        _TL_FAST=tl,
        _re=re,
        log=log or (lambda msg, *a, **k: logs.append(msg)),
        os=os_mod,
        subprocess=sub or FakeSub(),
        time=FakeTime(),
    )
    h.logs = logs
    return h


@pytest.fixture
def repo(tmp_path):
    (tmp_path / ".git").mkdir()
    return tmp_path


def q(repo, extra="status"):
    return "git %s u %s" % (extra, repo)


# ---------- gates ----------

def test_off_true_returns_none(repo):
    h = make_h(off=True)
    assert try_fast_git_summary(h, q(repo)) is None
    assert h.subprocess.calls == []


def test_off_false_or_nonbool_not_gated(repo):
    for off in (False, "x", 1):
        h = make_h(off=off)
        assert try_fast_git_summary(h, q(repo))["ok"] is True


def test_missing_tl_attr_ok(repo):
    assert try_fast_git_summary(make_h(), q(repo))["fastpath"] == "git_summary"


@pytest.mark.parametrize("text", [None, "", "status of /tmp", "gitar status"])
def test_requires_git_word(text):
    h = make_h()
    assert try_fast_git_summary(h, text) is None
    assert h.subprocess.calls == []


@pytest.mark.parametrize("word", ["log", "history", "blame", "revert", "merge", "rebase", "stash", "tag",
                                  "push", "pull", "clone", "checkout", "switch", "stage", "branch",
                                  "commit", "commituj", "dodaj", "ukloni", "obrisi", "obriši", "grana"])
def test_exclusion_words(repo, word):
    h = make_h()
    assert try_fast_git_summary(h, "git status %s %s" % (word, repo)) is None
    assert h.subprocess.calls == []


def test_requires_gate_word(repo):
    h = make_h()
    assert try_fast_git_summary(h, "git hello") is None


@pytest.mark.parametrize("kw", ["promijenjeno", "promenjeno", "status", "DIFF", "izmjene", "sta je novo",
                                "untracked", "netrackovani"])
def test_trigger_words(repo, kw):
    assert try_fast_git_summary(make_h(), "git %s %s" % (kw, repo))["ok"] is True


def test_no_path_returns_none():
    assert try_fast_git_summary(make_h(), "git status") is None


def test_dir_without_dot_git(tmp_path):
    h = make_h()
    assert try_fast_git_summary(h, "git status %s" % tmp_path) is None
    assert h.subprocess.calls == []


def test_nonexistent_path(tmp_path):
    assert try_fast_git_summary(make_h(), "git status %s/nope" % tmp_path) is None


def test_picks_first_valid_candidate_and_strips_trailing_slash(tmp_path):
    good = tmp_path / "good"
    (good / ".git").mkdir(parents=True)
    h = make_h()
    r = try_fast_git_summary(h, "git status /nonexistent_zz %s/ ok" % good)
    assert r["repo"] == str(good)


# ---------- commands ----------

def test_commands_invoked(repo):
    h = make_h()
    try_fast_git_summary(h, q(repo))
    cmds = [c for c, _ in h.subprocess.calls]
    p = str(repo)
    assert cmds == [
        ["git", "-C", p, "status", "--porcelain"],
        ["git", "-C", p, "diff", "--numstat"],
        ["git", "-C", p, "rev-parse", "--abbrev-ref", "HEAD"],
        ["git", "-C", p, "log", "-1", "--format=%h %s"],
    ]
    for _, kw in h.subprocess.calls:
        assert kw == {"capture_output": True, "text": True, "timeout": 20}


# ---------- parsing / shape ----------

def test_clean_repo(repo):
    h = make_h()
    r = try_fast_git_summary(h, q(repo))
    assert r["say"] == ("**Repo `%s`** — grana `main`, HEAD `abc1234 msg`\n\n"
                        "**Promijenjeni (tracked):** nema\n\n**Netrackovani:** nema" % repo)
    assert r["files"] == []
    assert r["proof"] == {"verified": True, "checks": ["git status", "git diff --numstat"], "edited": [],
                          "note": "changed=0 untracked=0"}
    assert r["steps"] == 1 and r["engine"] == "git_summary" and r["verified"] is True


def test_mixed_changes(repo):
    sub = FakeSub(status=" M a.py\nM  b.py\nMM c.py\n?? new.txt\n\nA  d.py\n",
                  numstat="3\t1\ta.py\n5\t0\tb.py\n-\t-\tbin.dat\nbad\n")
    h = make_h(sub)
    r = try_fast_git_summary(h, q(repo))
    say = r["say"]
    assert "- `a.py` — +3 / -1 linija\n" in say
    assert "- `b.py` — +5 / -0 linija (staged M )" in say
    assert "- `c.py` — +? / -? linija (staged MM)" in say
    assert "- `d.py` — +? / -? linija (staged A )" in say
    assert "**Netrackovani:**\n- `new.txt`" in say
    assert r["files"] == ["a.py", "b.py", "c.py", "d.py", "new.txt"]
    assert r["proof"]["note"] == "changed=4 untracked=1"
    assert "GIT_SUMMARY_V1: %s changed=4 uniq=4 untracked=1 250ms" % repo == h.logs[0]


def test_changed_unknown_numstat_question_marks(repo):
    h = make_h(FakeSub(status=" M x.py\n"))
    assert "- `x.py` — +? / -? linija" in try_fast_git_summary(h, q(repo))["say"]


def test_only_untracked(repo):
    h = make_h(FakeSub(status="?? u1\n?? u2\n"))
    r = try_fast_git_summary(h, q(repo))
    assert "**Promijenjeni (tracked):** nema" in r["say"]
    assert r["files"] == ["u1", "u2"]


def test_files_limited_sorted_to_10(repo):
    st = "".join("?? f%02d\n" % i for i in range(15))
    r = try_fast_git_summary(make_h(FakeSub(status=st)), q(repo))
    assert r["files"] == ["f%02d" % i for i in range(10)]
    assert r["proof"]["note"] == "changed=0 untracked=15"


def test_empty_ref_and_head_truncation(repo):
    r = try_fast_git_summary(make_h(FakeSub(branch="", head="")), q(repo))
    assert "grana `?`, HEAD ``" in r["say"]
    r = try_fast_git_summary(make_h(FakeSub(head="h " + "x" * 200)), q(repo))
    head = r["say"].split("HEAD `")[1].split("`")[0]
    assert len(head) == 80


def test_none_stdout_handled(repo):
    sub = FakeSub()
    sub.out = {"status": None, "diff": None, "rev-parse": None, "log": None}
    r = try_fast_git_summary(make_h(sub), q(repo))
    assert r["ok"] is True and "grana `?`" in r["say"]


# ---------- errors ----------

@pytest.mark.parametrize("exc", [real_subprocess.TimeoutExpired("git", 20), FileNotFoundError("git"),
                                 OSError("boom")])
def test_subprocess_errors_return_none_and_log(repo, exc):
    h = make_h(FakeSub(raises=exc))
    assert try_fast_git_summary(h, q(repo)) is None
    assert len(h.logs) == 1 and h.logs[0].startswith("GIT_SUMMARY_V1 greska: ")


def test_error_message_truncated(repo):
    h = make_h(FakeSub(raises=RuntimeError("e" * 500)))
    try_fast_git_summary(h, q(repo))
    assert len(h.logs[0]) == len("GIT_SUMMARY_V1 greska: ") + 140


def _bad_log(*a, **k):
    raise RuntimeError("log dead")


def test_log_failure_during_error_swallowed(repo):
    h = make_h(FakeSub(raises=RuntimeError("x")), log=_bad_log)
    assert try_fast_git_summary(h, q(repo)) is None


def test_log_failure_on_success_returns_none(repo):
    assert try_fast_git_summary(make_h(log=_bad_log), q(repo)) is None


def test_missing_harness_attr_raises():
    with pytest.raises(AttributeError):
        try_fast_git_summary(types.SimpleNamespace(), "git status")


def test_real_git_repo(tmp_path):
    env = dict(os.environ, GIT_AUTHOR_NAME="a", GIT_AUTHOR_EMAIL="a@b", GIT_COMMITTER_NAME="a",
               GIT_COMMITTER_EMAIL="a@b")

    def g(*a):
        real_subprocess.run(["git", "-C", str(tmp_path)] + list(a), env=env, check=True, capture_output=True)

    try:
        g("init", "-q")
    except (OSError, real_subprocess.CalledProcessError):
        pytest.skip("git unavailable")
    (tmp_path / "t.txt").write_text("a\n")
    g("add", "t.txt")
    g("-c", "commit.gpgsign=false", "commit", "-qm", "first")
    (tmp_path / "t.txt").write_text("a\nb\n")
    (tmp_path / "u.txt").write_text("x")
    h = make_h(real_subprocess)
    r = try_fast_git_summary(h, q(tmp_path))
    assert "- `t.txt` — +1 / -0 linija" in r["say"]
    assert r["files"] == ["t.txt", "u.txt"]
    assert "first" in r["say"]


# ---------- wrapper ----------

def test_wrapper_source_delegates():
    src = (ROOT / "gama_harness.py").read_text(encoding="utf-8", errors="replace")
    assert "from gama_try_fast_git_summary import try_fast_git_summary as try_fast_git_summary_core" in src
    assert ("def try_fast_git_summary(text):\n"
            "    return try_fast_git_summary_core(sys.modules[__name__], text)") in src


def test_wrapper_forwarding_behaviour(repo):
    mod = types.ModuleType("fake_harness_gs")
    h = make_h(FakeSub(status="?? n\n"))
    mod.__dict__.update(vars(h))
    mod.sys = sys
    mod.try_fast_git_summary_core = try_fast_git_summary
    exec("def try_fast_git_summary(text):\n    return try_fast_git_summary_core(sys.modules[__name__], text)\n",
         mod.__dict__)
    sys.modules[mod.__name__] = mod
    try:
        r = mod.try_fast_git_summary(q(repo))
        assert r["fastpath"] == "git_summary" and r["files"] == ["n"]
        assert len(mod.subprocess.calls) == 4
        assert mod.try_fast_git_summary("zdravo") is None
    finally:
        sys.modules.pop(mod.__name__, None)
