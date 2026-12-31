"""Offline characterization tests for gama_try_fast_git_which_commit.try_fast_git_which_commit and the harness wrapper."""
import os
import re
import shlex
import subprocess as real_subprocess
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gama_try_fast_git_which_commit import try_fast_git_which_commit  # noqa: E402


class FakeSub:
    def __init__(self, stdout="abc1234\tadd file\n", returncode=0, raises=None):
        self.stdout = stdout
        self.returncode = returncode
        self.raises = raises
        self.calls = []
        self.TimeoutExpired = real_subprocess.TimeoutExpired

    def run(self, cmd, **kw):
        self.calls.append((cmd, kw))
        if self.raises:
            raise self.raises
        return types.SimpleNamespace(stdout=self.stdout, stderr="", returncode=self.returncode)


def make_h(sub=None, roots=None, last_dir="", tl_off=None, logs=None):
    """roots: callable(path)->root or None; default: any path under a dir containing .git."""
    h = types.SimpleNamespace()
    h._TL_FAST = types.SimpleNamespace() if tl_off is None else types.SimpleNamespace(off=tl_off)
    seen = []
    h.root_calls = seen

    def nearest(p):
        seen.append(p)
        if roots is not None:
            return roots(p)
        cur = Path(p or "/nonexistent-x")
        for c in [cur] + list(cur.parents):
            if (c / ".git").exists():
                return str(c)
        return ""

    h._nearest_git_root = nearest
    h._re = re
    h._shq = shlex.quote
    h._sid_last_dir_get = lambda: last_dir
    h.log_msgs = logs if logs is not None else []
    h.log = lambda m: h.log_msgs.append(m)
    h.os = os
    h.subprocess = sub if sub is not None else FakeSub()
    return h


@pytest.fixture
def repo(tmp_path):
    r = tmp_path / "repo"
    (r / ".git").mkdir(parents=True)
    (r / "app.py").write_text("x")
    (r / "sub").mkdir()
    (r / "sub" / "mod.py").write_text("y")
    return r


def q(repo, name="app.py"):
    return "koji commit je dodao %s" % (repo / name)


# ---------- gates ----------

def test_off_toggle_returns_none(repo):
    h = make_h(tl_off=True)
    assert try_fast_git_which_commit(h, q(repo)) is None
    assert h.subprocess.calls == []


def test_off_false_does_not_block(repo):
    h = make_h(tl_off=False)
    assert try_fast_git_which_commit(h, q(repo))["ok"] is True


@pytest.mark.parametrize("t", [None, "", "zdravo svijete", "which commit added app.py"])
def test_no_intent_returns_none(t):
    h = make_h()
    assert try_fast_git_which_commit(h, t) is None
    assert h.subprocess.calls == []


def test_too_long_returns_none(repo):
    t = q(repo) + " " + "a" * 300
    h = make_h()
    assert try_fast_git_which_commit(h, t) is None
    assert h.subprocess.calls == []


def test_length_boundary_260_allowed(repo):
    base = q(repo)
    t = base + " " * (260 - len(base))
    assert len(t) == 260
    assert try_fast_git_which_commit(make_h(), t) is not None


@pytest.mark.parametrize("t", [
    "Koji commit app.py", "koji je commit app.py", "KOJI COMMIT app.py",
    "ko je dodao app.py", "koji je dodao app.py", "kada je dodat app.py",
    "kad je dodat app.py", "u kom commitu je app.py",
])
def test_intent_patterns_match(repo, t):
    h = make_h(last_dir=str(repo))
    r = try_fast_git_which_commit(h, t)
    assert r is not None and r["file"] == "app.py"


@pytest.mark.parametrize("w", ["napravi", "napisi", "napiši", "kreiraj", "dodaj ", "obriši",
                               "obrisi", "preimenuj", "refaktor", "commitaj", "pushaj",
                               "git commit", "git push"])
def test_mutating_words_blocked(repo, w):
    h = make_h(last_dir=str(repo))
    assert try_fast_git_which_commit(h, "%s koji commit app.py" % w) is None
    assert h.subprocess.calls == []


# ---------- git root resolution ----------

def test_root_from_absolute_path(repo):
    h = make_h()
    r = try_fast_git_which_commit(h, q(repo))
    assert r["repo"] == str(repo)
    assert h.subprocess.calls[0][1]["cwd"] == str(repo)


def test_root_cwd_fallback_to_last_dir(repo):
    h = make_h(last_dir=str(repo))
    r = try_fast_git_which_commit(h, "koji commit app.py")
    assert r["repo"] == str(repo) and r["file"] == "app.py"
    assert str(repo) in h.root_calls


def test_no_root_returns_none(tmp_path):
    (tmp_path / "f.py").write_text("")
    h = make_h(last_dir="")
    assert try_fast_git_which_commit(h, "koji commit f.py") is None
    assert h.subprocess.calls == []


def test_first_candidate_with_root_wins(repo, tmp_path):
    outside = tmp_path / "out"
    outside.mkdir()
    t = "koji commit %s %s" % (outside, repo / "app.py")
    # make root resolution independent of any stray .git directory above tmp_path (e.g. /tmp/.git)
    h = make_h(roots=lambda p: str(repo) if str(p).startswith(str(repo)) else "")
    r = try_fast_git_which_commit(h, t)
    assert r["repo"] == str(repo)
    assert h.root_calls[0] == str(outside)


def test_last_dir_none_handled(tmp_path):
    h = make_h(last_dir=None)
    assert try_fast_git_which_commit(h, "koji commit f.py") is None


# ---------- file extraction ----------

def test_absolute_file_must_exist(repo):
    h = make_h(last_dir=str(repo))
    assert try_fast_git_which_commit(h, "koji commit %s" % (repo / "missing.py")) is None


def test_absolute_nested_file_relative(repo):
    r = try_fast_git_which_commit(make_h(), q(repo, "sub/mod.py"))
    assert r["file"] == os.path.join("sub", "mod.py")
    assert "sub/mod.py" in r["trajectory"][0]["args"]["cmd"]


def test_bare_name_joined_to_repo(repo):
    r = try_fast_git_which_commit(make_h(last_dir=str(repo)), "koji je dodao app.py?")
    assert r["file"] == "app.py"


def test_bare_name_missing_returns_none(repo):
    assert try_fast_git_which_commit(make_h(last_dir=str(repo)), "koji commit nope.py") is None


def test_bare_name_second_candidate(repo):
    r = try_fast_git_which_commit(make_h(last_dir=str(repo)), "koji commit nope.py ili app.py")
    assert r["file"] == "app.py"


def test_bare_name_not_matched_inside_path(repo):
    h = make_h(last_dir=str(repo))
    # "sub/mod.py" is preceded by '/', lookbehind blocks "mod.py"
    assert try_fast_git_which_commit(h, "koji commit sub/mod.py") is None


def test_directory_not_a_file(repo):
    assert try_fast_git_which_commit(make_h(last_dir=str(repo)), "koji commit /%s" % "x.d") is None


# ---------- command construction ----------

def test_command_construction_and_kwargs(repo):
    h = make_h()
    try_fast_git_which_commit(h, q(repo))
    cmd, kw = h.subprocess.calls[0]
    assert cmd == "git log --diff-filter=A --format=%h%x09%s -- app.py"
    assert kw == {"shell": True, "cwd": str(repo), "capture_output": True, "text": True, "timeout": 25}


def test_command_quotes_special_filename(repo):
    (repo / "my file.txt").write_text("")
    h = make_h(last_dir=str(repo))
    t = "koji commit %s" % (repo / "my file.txt")
    # whitespace splits the abs path -> only prefix up to space is a candidate; not a file
    assert try_fast_git_which_commit(h, t) is None
    (repo / "it's.txt").write_text("")
    r = try_fast_git_which_commit(make_h(), "koji commit %s" % (repo / "a.txt"))
    assert r is None


# ---------- subprocess outputs ----------

def test_single_line_tab(repo):
    r = try_fast_git_which_commit(make_h(FakeSub("abc1234\tinitial add\n")), q(repo))
    assert r["commit"] == "abc1234"
    assert 'poruka: "initial add"' in r["say"]


def test_multiple_lines_last_is_adding_commit(repo):
    out = "c3\tthird\nc2\tsecond\nc1\tfirst\n"
    r = try_fast_git_which_commit(make_h(FakeSub(out)), q(repo))
    assert r["commit"] == "c1"
    assert 'poruka: "first"' in r["say"]


def test_say_shows_last_six_lines_only(repo):
    out = "".join("h%d\tm%d\n" % (i, i) for i in range(10))
    r = try_fast_git_which_commit(make_h(FakeSub(out)), q(repo))
    traj_out = r["trajectory"][0]["out"]
    assert traj_out.splitlines() == ["h%d\tm%d" % (i, i) for i in range(4, 10)]
    assert "h3" not in r["say"]


def test_space_separated_fallback(repo):
    r = try_fast_git_which_commit(make_h(FakeSub("abc1234 hello world\n")), q(repo))
    assert r["commit"] == "abc1234" and 'poruka: "hello world"' in r["say"]


def test_blank_lines_and_whitespace_stripped(repo):
    r = try_fast_git_which_commit(make_h(FakeSub("\n  \n  abc\tmsg  \n\n")), q(repo))
    assert r["commit"] == "abc" and 'poruka: "msg"' in r["say"]


def test_no_message_returns_none(repo):
    assert try_fast_git_which_commit(make_h(FakeSub("abc1234\n")), q(repo)) is None


def test_tab_empty_message_returns_none(repo):
    assert try_fast_git_which_commit(make_h(FakeSub("abc\t \n")), q(repo)) is None


def test_empty_hash_returns_none(repo):
    # line stripped leaves "\tmsg" -> strip() removes leading tab, so no tab; becomes "msg" only -> no msg
    assert try_fast_git_which_commit(make_h(FakeSub("\tmsg\n")), q(repo)) is None


def test_empty_stdout_returns_none(repo):
    assert try_fast_git_which_commit(make_h(FakeSub("")), q(repo)) is None


def test_none_stdout_returns_none(repo):
    assert try_fast_git_which_commit(make_h(FakeSub(None)), q(repo)) is None


def test_nonzero_rc_returns_none(repo):
    assert try_fast_git_which_commit(make_h(FakeSub("abc\tmsg\n", returncode=128)), q(repo)) is None


def test_subprocess_error_logged_and_none(repo):
    h = make_h(FakeSub(raises=OSError("boom")))
    assert try_fast_git_which_commit(h, q(repo)) is None
    assert h.log_msgs == ["GIT_WHICH_COMMIT_V1 skip: boom"]


def test_timeout_logged_and_none(repo):
    h = make_h(FakeSub(raises=real_subprocess.TimeoutExpired("git", 25)))
    assert try_fast_git_which_commit(h, q(repo)) is None
    assert len(h.log_msgs) == 1 and h.log_msgs[0].startswith("GIT_WHICH_COMMIT_V1 skip:")


def test_log_message_truncated_to_120(repo):
    h = make_h(FakeSub(raises=RuntimeError("x" * 500)))
    try_fast_git_which_commit(h, q(repo))
    assert h.log_msgs[0] == "GIT_WHICH_COMMIT_V1 skip: " + "x" * 120


def test_log_failure_swallowed(repo):
    h = make_h(FakeSub(raises=RuntimeError("e")))

    def bad(_m):
        raise ValueError("log dead")

    h.log = bad
    assert try_fast_git_which_commit(h, q(repo)) is None


def test_nearest_git_root_exception_returns_none(repo):
    h = make_h(roots=lambda p: (_ for _ in ()).throw(RuntimeError("nr")))
    assert try_fast_git_which_commit(h, q(repo)) is None
    assert h.log_msgs == ["GIT_WHICH_COMMIT_V1 skip: nr"]


# ---------- result shape ----------

def test_result_shape(repo):
    r = try_fast_git_which_commit(make_h(FakeSub("b\tlater\na1\tadded it\n")), q(repo))
    cmd = "git log --diff-filter=A --format=%h%x09%s -- app.py"
    assert set(r) == {"ok", "say", "steps", "engine", "fastpath", "verified", "repo", "file",
                      "commit", "trajectory"}
    assert r["ok"] is True and r["verified"] is True and r["steps"] == 1
    assert r["engine"] == "git" and r["fastpath"] == "git_which_commit"
    assert r["repo"] == str(repo) and r["file"] == "app.py" and r["commit"] == "a1"
    assert r["trajectory"] == [{"tool": "run", "args": {"cmd": cmd, "cwd": str(repo)},
                                "ok": True, "out": "b\tlater\na1\tadded it"}]
    assert r["say"] == ('**Commit `a1`** — poruka: "added it"\n\n'
                        "Dokaz (rc=0): `%s` u `%s`\nb\tlater\na1\tadded it\n" % (cmd, repo))


# ---------- real git integration (offline, local) ----------

def test_real_git_repo(tmp_path):
    if real_subprocess.run("git --version", shell=True, capture_output=True).returncode != 0:
        pytest.skip("git unavailable")
    r_ = tmp_path / "rg"
    r_.mkdir()
    env = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t",
               GIT_COMMITTER_EMAIL="t@t")
    def g(c):
        real_subprocess.run(c, shell=True, cwd=r_, env=env, check=True, capture_output=True)
    g("git init -q && git config commit.gpgsign false")
    (r_ / "a.txt").write_text("1")
    g("git add a.txt && git commit -q -m 'add a'")
    (r_ / "a.txt").write_text("2")
    g("git commit -q -am 'edit a'")
    h = make_h(real_subprocess)
    res = try_fast_git_which_commit(h, "koji commit je dodao %s" % (r_ / "a.txt"))
    assert res["file"] == "a.txt"
    assert 'poruka: "add a"' in res["say"]


# ---------- wrapper ----------

def test_wrapper_source_delegates():
    src = (ROOT / "gama_harness.py").read_text(encoding="utf-8", errors="replace")
    assert "from gama_try_fast_git_which_commit import try_fast_git_which_commit as try_fast_git_which_commit_core" in src
    assert ("def try_fast_git_which_commit(text):\n"
            "    return try_fast_git_which_commit_core(sys.modules[__name__], text)") in src


def test_wrapper_forwarding_behaviour(repo):
    mod = types.ModuleType("fake_harness_gwc")
    h = make_h(FakeSub("z\tzed\n"))
    mod.__dict__.update(vars(h))
    mod.sys = sys
    mod.try_fast_git_which_commit_core = try_fast_git_which_commit
    exec("def try_fast_git_which_commit(text):\n"
         "    return try_fast_git_which_commit_core(sys.modules[__name__], text)\n", mod.__dict__)
    sys.modules[mod.__name__] = mod
    try:
        r = mod.try_fast_git_which_commit(q(repo))
        assert r["fastpath"] == "git_which_commit" and r["commit"] == "z"
        assert len(mod.subprocess.calls) == 1
        assert mod.try_fast_git_which_commit("zdravo") is None
    finally:
        sys.modules.pop(mod.__name__, None)
