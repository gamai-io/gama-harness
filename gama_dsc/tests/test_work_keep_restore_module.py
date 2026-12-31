"""Offline characterization tests for gama_work_keep_restore.work_keep_restore."""
import os as _os
import subprocess as _subprocess
import sys
import types

import pytest

sys.path.insert(0, _os.path.dirname(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))))

import gama_work_keep_restore as mod  # noqa: E402


class FakeRun:
    def __init__(self, stdout="", exc=None):
        self.stdout = stdout
        self.exc = exc
        self.calls = []

    def __call__(self, *a, **kw):
        self.calls.append((a, kw))
        if self.exc:
            raise self.exc
        return types.SimpleNamespace(stdout=self.stdout, returncode=0)


def make_h(keep_dir, run=None):
    logs = []
    h = types.SimpleNamespace()
    h._KEEP_DIR = str(keep_dir)
    h.log = logs.append
    h.os = _os
    h.run = run or FakeRun("")
    h.subprocess = types.SimpleNamespace(run=h.run)
    h.logs = logs
    return h


def add_keep(keep, sid, n, name, data=b"saved"):
    d = _os.path.join(str(keep), sid, str(n))
    _os.makedirs(d, exist_ok=True)
    with open(_os.path.join(d, name + ".keep"), "wb") as f:
        f.write(data)


@pytest.fixture
def env(tmp_path):
    keep = tmp_path / "keep"
    keep.mkdir()
    repo = tmp_path / "repo"
    repo.mkdir()
    return keep, repo


@pytest.mark.parametrize("sid", [None, "", "abc", "SWE-1", 123, "xswe-1"])
def test_bad_sid_returns_zero(env, sid):
    keep, repo = env
    h = make_h(keep)
    assert mod.work_keep_restore(h, sid, str(repo)) == 0
    assert h.run.calls == []


@pytest.mark.parametrize("repo_arg", [None, "", 0])
def test_empty_repo_returns_zero(env, repo_arg):
    keep, _ = env
    add_keep(keep, "swe-1", 1, "a.py")
    h = make_h(keep)
    assert mod.work_keep_restore(h, "swe-1", repo_arg) == 0
    assert h.run.calls == []


def test_no_keep_dir_for_sid(env):
    keep, repo = env
    h = make_h(keep)
    assert mod.work_keep_restore(h, "swe-none", str(repo)) == 0
    assert h.run.calls == []


def test_dirty_tree_skips_restore(env):
    keep, repo = env
    add_keep(keep, "swe-1", 1, "a.py")
    (repo / "a.py").write_text("orig")
    h = make_h(keep, FakeRun(" M a.py\n"))
    assert mod.work_keep_restore(h, "swe-1", str(repo)) == 0
    assert (repo / "a.py").read_text() == "orig"
    assert h.logs == []


def test_git_status_call_shape(env):
    keep, repo = env
    add_keep(keep, "swe-1", 1, "a.py")
    h = make_h(keep, FakeRun(""))
    mod.work_keep_restore(h, "swe-1", str(repo))
    args, kw = h.run.calls[0]
    assert args[0] == ["git", "status", "--porcelain"]
    assert kw["cwd"] == _os.path.abspath(str(repo))
    assert kw["capture_output"] is True and kw["text"] is True and kw["timeout"] == 60


def test_relative_repo_made_absolute(env, monkeypatch):
    keep, repo = env
    add_keep(keep, "swe-1", 1, "a.py")
    monkeypatch.chdir(repo.parent)
    h = make_h(keep, FakeRun(""))
    mod.work_keep_restore(h, "swe-1", "repo")
    assert h.run.calls[0][1]["cwd"] == str(repo)


def test_restore_clean_tree_newest_set(env):
    keep, repo = env
    (repo / "sub").mkdir()
    (repo / "sub" / "a.py").write_text("orig")
    add_keep(keep, "swe-1", 1, "a.py", b"old")
    add_keep(keep, "swe-1", 10, "a.py", b"new")
    add_keep(keep, "swe-1", 2, "a.py", b"mid")
    h = make_h(keep)
    assert mod.work_keep_restore(h, "swe-1", str(repo)) == 1
    assert (repo / "sub" / "a.py").read_bytes() == b"new"
    assert len(h.logs) == 1 and "WORK_KEEP_V1" in h.logs[0] and " 10 " in h.logs[0]
    assert "vraceno 1 fajlova" in h.logs[0]


def test_whitespace_status_treated_clean(env):
    keep, repo = env
    (repo / "a.py").write_text("orig")
    add_keep(keep, "swe-1", 1, "a.py", b"k")
    h = make_h(keep, FakeRun("  \n"))
    assert mod.work_keep_restore(h, "swe-1", str(repo)) == 1


def test_falls_back_to_older_set_when_newest_empty_or_unmatched(env):
    keep, repo = env
    (repo / "a.py").write_text("orig")
    add_keep(keep, "swe-1", 1, "a.py", b"older")
    _os.makedirs(keep / "swe-1" / "5")  # no .keep files
    add_keep(keep, "swe-1", 3, "missing.py", b"x")  # no target in repo
    h = make_h(keep)
    assert mod.work_keep_restore(h, "swe-1", str(repo)) == 1
    assert (repo / "a.py").read_bytes() == b"older"
    assert "backupa 1 " in h.logs[0]


def test_non_digit_entries_ignored(env):
    keep, repo = env
    (repo / "a.py").write_text("orig")
    _os.makedirs(keep / "swe-1" / "latest")
    (keep / "swe-1" / "file.txt").write_text("x")
    h = make_h(keep)
    assert mod.work_keep_restore(h, "swe-1", str(repo)) == 0
    assert h.logs == []


def test_no_matching_files_returns_zero(env):
    keep, repo = env
    add_keep(keep, "swe-1", 1, "nope.py")
    h = make_h(keep)
    assert mod.work_keep_restore(h, "swe-1", str(repo)) == 0
    assert h.logs == []


def test_excluded_dirs_not_searched(env):
    keep, repo = env
    dirs = (".git", ".venv", "venv", "node_modules", "__pycache__")
    for d in dirs:
        (repo / d).mkdir()
        (repo / d / "a.py").write_text("orig")
    add_keep(keep, "swe-1", 1, "a.py")
    h = make_h(keep)
    assert mod.work_keep_restore(h, "swe-1", str(repo)) == 0
    for d in dirs:
        assert (repo / d / "a.py").read_text() == "orig"


def test_max_eight_files_restored(env):
    keep, repo = env
    for i in range(12):
        (repo / ("f%02d.py" % i)).write_text("orig")
        add_keep(keep, "swe-1", 1, "f%02d.py" % i, b"k")
    h = make_h(keep)
    assert mod.work_keep_restore(h, "swe-1", str(repo)) == 8
    restored = [i for i in range(12) if (repo / ("f%02d.py" % i)).read_bytes() == b"k"]
    assert len(restored) == 8
    assert "vraceno 8 " in h.logs[0]


def test_unicode_sid_and_filename(env):
    keep, repo = env
    (repo / "čšž.py").write_text("orig")
    add_keep(keep, "swe-šđ", 1, "čšž.py", "novo".encode())
    h = make_h(keep)
    assert mod.work_keep_restore(h, "swe-šđ", str(repo)) == 1
    assert (repo / "čšž.py").read_bytes() == b"novo"


def test_unicode_repo_path(tmp_path):
    keep = tmp_path / "keep"
    keep.mkdir()
    repo = tmp_path / "repö dir"
    repo.mkdir()
    (repo / "a.py").write_text("o")
    add_keep(keep, "swe-1", 1, "a.py", b"z")
    h = make_h(keep)
    assert mod.work_keep_restore(h, "swe-1", str(repo)) == 1


def test_path_like_sid_traversal_missing_returns_zero(env):
    keep, repo = env
    h = make_h(keep)
    assert mod.work_keep_restore(h, "swe-../../x", str(repo)) == 0


@pytest.mark.parametrize("exc", [
    _subprocess.TimeoutExpired("git", 60),
    FileNotFoundError("git"),
    OSError("boom"),
    RuntimeError("x"),
])
def test_subprocess_errors_swallowed(env, exc):
    keep, repo = env
    (repo / "a.py").write_text("orig")
    add_keep(keep, "swe-1", 1, "a.py")
    h = make_h(keep, FakeRun(exc=exc))
    assert mod.work_keep_restore(h, "swe-1", str(repo)) == 0
    assert (repo / "a.py").read_text() == "orig"
    assert h.logs == []


def test_none_stdout_swallowed(env):
    keep, repo = env
    add_keep(keep, "swe-1", 1, "a.py")
    h = make_h(keep, FakeRun(None))
    assert mod.work_keep_restore(h, "swe-1", str(repo)) == 0


def test_missing_repo_dir_swallowed(env, tmp_path):
    keep, _ = env
    add_keep(keep, "swe-1", 1, "a.py")
    h = make_h(keep)
    assert mod.work_keep_restore(h, "swe-1", str(tmp_path / "gone")) == 0


def test_write_error_skips_file_and_continues(env, monkeypatch):
    keep, repo = env
    (repo / "a.py").write_text("orig")
    (repo / "b.py").write_text("orig")
    add_keep(keep, "swe-1", 1, "a.py", b"A")
    add_keep(keep, "swe-1", 1, "b.py", b"B")
    real_open = open

    def fake_open(path, mode="r", *a, **kw):
        if mode == "wb" and str(path).endswith("a.py"):
            raise PermissionError("ro")
        return real_open(path, mode, *a, **kw)

    monkeypatch.setattr("builtins.open", fake_open)
    h = make_h(keep)
    assert mod.work_keep_restore(h, "swe-1", str(repo)) == 1
    assert (repo / "a.py").read_text() == "orig"
    assert (repo / "b.py").read_bytes() == b"B"


def test_all_writes_fail_returns_zero(env, monkeypatch):
    keep, repo = env
    (repo / "a.py").write_text("orig")
    add_keep(keep, "swe-1", 1, "a.py", b"A")
    real_open = open

    def fake_open(path, mode="r", *a, **kw):
        if mode == "wb":
            raise OSError("fail")
        return real_open(path, mode, *a, **kw)

    monkeypatch.setattr("builtins.open", fake_open)
    h = make_h(keep)
    assert mod.work_keep_restore(h, "swe-1", str(repo)) == 0
    assert h.logs == []


def test_log_error_swallowed(env):
    keep, repo = env
    (repo / "a.py").write_text("orig")
    add_keep(keep, "swe-1", 1, "a.py", b"A")
    h = make_h(keep)

    def bad(_m):
        raise RuntimeError("log")

    h.log = bad
    assert mod.work_keep_restore(h, "swe-1", str(repo)) == 0
    assert (repo / "a.py").read_bytes() == b"A"


def test_missing_harness_attr_raises_attribute_error():
    with pytest.raises(AttributeError):
        mod.work_keep_restore(types.SimpleNamespace(), "swe-1", "x")


def test_returns_int(env):
    keep, _ = env
    assert isinstance(mod.work_keep_restore(make_h(keep), None, None), int)


def test_wrapper_forwards_live_harness(monkeypatch):
    gh = pytest.importorskip("gama_harness")
    seen = []

    def fake_core(harness, sid, repo):
        seen.append((harness, sid, repo))
        return 7

    monkeypatch.setattr(gh, "_work_keep_restore_core", fake_core)
    assert gh._work_keep_restore("swe-9", "/r") == 7
    assert seen == [(sys.modules["gama_harness"], "swe-9", "/r")]
    assert gh._work_keep_restore(None, None) == 7
    assert seen[-1][1:] == (None, None)
