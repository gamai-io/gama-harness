# -*- coding: utf-8 -*-
import os
import shutil
import subprocess

import pytest

import gama_git_info as gi

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="git missing")


def _g(repo, *args):
    subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t",
                    "-c", "commit.gpgsign=false", *args],
                   check=True, capture_output=True)


def _init(p):
    _g(p, "init", "-q", "-b", "main")


def _new_repo(p):
    p.mkdir(parents=True, exist_ok=True)
    _init(p)
    _g(p, "config", "user.name", "t")
    _g(p, "config", "user.email", "t@t")
    _g(p, "config", "commit.gpgsign", "false")
    return p


@pytest.fixture
def repo(tmp_path):
    _init(tmp_path)
    (tmp_path / "a.txt").write_text("a\n")
    _g(tmp_path, "add", "a.txt")
    _g(tmp_path, "commit", "-q", "-m", "init")
    return tmp_path


def test_clean(repo):
    r = gi.git_status(str(repo))
    assert r["ok"] and r["clean"] and r["changes"] == []
    assert r["branch"] == "main" and r["head"]
    assert r["repo"] == os.path.realpath(str(repo))
    assert r["counts"] == {"staged": 0, "unstaged": 0, "untracked": 0, "total": 0}
    assert not r["truncated"]
    assert set(r) == {"ok", "repo", "branch", "head", "clean", "changes",
                      "counts", "truncated", "ms"}


def test_modified_and_diff_stat(repo):
    (repo / "a.txt").write_text("b\n")
    r = gi.git_status(str(repo))
    assert r["changes"] == [{"status": " M", "path": "a.txt"}]
    assert r["counts"]["unstaged"] == 1 and not r["clean"]
    d = gi.diff_stat(str(repo))
    assert d["ok"] and "a.txt" in d["stat"]


def test_untracked(repo):
    (repo / "n.txt").write_text("x")
    r = gi.git_status(str(repo))
    assert r["counts"]["untracked"] == 1 and r["counts"]["staged"] == 0
    assert r["changes"][0]["status"] == "??"


def test_staged(repo):
    (repo / "s.txt").write_text("x")
    _g(repo, "add", "s.txt")
    r = gi.git_status(str(repo))
    assert r["counts"]["staged"] == 1 and r["counts"]["unstaged"] == 0
    assert r["changes"][0]["status"] == "A "


def test_rename_and_delete(repo):
    _g(repo, "mv", "a.txt", "c.txt")
    r = gi.git_status(str(repo))
    assert r["changes"][0]["status"].startswith("R")
    assert "c.txt" in r["changes"][0]["path"]
    (repo / "c.txt").unlink()
    r = gi.git_status(str(repo))
    assert r["ok"] and r["counts"]["total"] >= 1


def test_branch_name(repo):
    _g(repo, "checkout", "-q", "-b", "feat/x")
    assert gi.git_status(str(repo))["branch"] == "feat/x"


def test_limit_truncated(repo):
    for i in range(5):
        (repo / ("f%d.txt" % i)).write_text("x")
    r = gi.git_status(str(repo), limit=2)
    assert len(r["changes"]) == 2 and r["truncated"]
    assert r["counts"]["total"] == 5 and r["counts"]["untracked"] == 5


def test_non_repo_and_missing(tmp_path):
    d = tmp_path / "plain"
    d.mkdir()
    r = gi.git_status(str(d))
    if not r["ok"]:
        assert r["err"]
    assert gi.git_status(str(tmp_path / "nope")) == {
        "ok": False, "err": "repo path is not a directory"}
    assert gi.git_status("")["ok"] is False
    assert gi.diff_stat(str(tmp_path / "nope"))["ok"] is False


def test_non_repo_isolated(tmp_path, monkeypatch):
    # Make sure parent discovery cannot find a repo
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    d = tmp_path / "plain2"
    d.mkdir()
    r = gi.git_status(str(d))
    assert r["ok"] is False and r["err"]


def test_no_commit_repo(tmp_path):
    _init(tmp_path)
    (tmp_path / "x").write_text("1")
    r = gi.git_status(str(tmp_path))
    assert r["ok"] and r["head"] == "" and r["branch"] == "main"
    assert r["counts"]["untracked"] == 1


def test_weird_filename_no_injection(repo):
    marker = repo.parent / "pwned"
    name = "we ird; touch %s 'q'.txt" % marker
    name = name.replace("/", "_")
    (repo / name).write_text("x")
    r = gi.git_status(str(repo))
    assert r["ok"] and r["counts"]["untracked"] == 1
    assert "we ird" in r["changes"][0]["path"]
    assert not marker.exists()
    # weird repo path with shell metacharacters
    odd = repo.parent / "odd dir; echo $(x)"
    odd.mkdir()
    _init(odd)
    assert gi.git_status(str(odd))["ok"]


def test_path_cap(repo):
    (repo / ("l" * 150 + ".txt")).write_text("x")
    r = gi.git_status(str(repo))
    assert len(r["changes"][0]["path"]) <= 200


def test_env_isolation_ignores_git_dir_work_tree(tmp_path, monkeypatch):
    a = _new_repo(tmp_path / "repo_a")
    b = _new_repo(tmp_path / "repo_b")
    (a / "clean.txt").write_text("ok\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(a), "add", "clean.txt"], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(a), "commit", "-q", "-m", "clean"], check=True, capture_output=True)
    (b / "dirty.txt").write_text("dirty\n", encoding="utf-8")
    monkeypatch.setenv("GIT_DIR", str(b / ".git"))
    monkeypatch.setenv("GIT_WORK_TREE", str(b))
    r = gi.git_status(str(a))
    assert r["ok"] is True and r["clean"] is True
    assert r["repo"] == os.path.realpath(str(a))


def test_quoted_special_and_newline_paths_are_decoded(tmp_path):
    repo = _new_repo(tmp_path / "repo_special")
    names = ['sp ace.txt', 'quo"te.txt', 'ünicode.txt', 'trail .txt', "new\nline.txt"]
    for n in names:
        (repo / n).write_text("x\n", encoding="utf-8")
    r = gi.git_status(str(repo))
    assert r["ok"] is True
    got = {c["path"] for c in r["changes"]}
    for n in names:
        assert n in got, (n, got)
    assert all(not p.startswith('"') for p in got)
    assert r["counts"]["untracked"] == len(names)


def test_rename_returns_destination_and_from(tmp_path):
    repo = _new_repo(tmp_path / "repo_ren")
    (repo / "old name.txt").write_text("x\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(repo), "add", "old name.txt"], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(repo), "commit", "-q", "-m", "init"], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(repo), "mv", "old name.txt", "new name.txt"], check=True, capture_output=True)
    r = gi.git_status(str(repo))
    assert r["ok"] is True
    ren = [c for c in r["changes"] if c["status"][0] == "R"]
    assert len(ren) == 1
    assert ren[0]["path"] == "new name.txt"
    assert ren[0]["from"] == "old name.txt"
    assert r["counts"]["staged"] == 1


def test_safe_env_drops_all_git_config_injection(monkeypatch):
    monkeypatch.setenv("GIT_CONFIG_PARAMETERS", "'core.bare=true'")
    monkeypatch.setenv("GIT_CONFIG_KEY_0", "core.hooksPath")
    monkeypatch.setenv("GIT_CONFIG_VALUE_0", "/tmp/evil")
    monkeypatch.setenv("GIT_CONFIG_COUNT", "1")
    env = gi._safe_env()
    assert "GIT_CONFIG_PARAMETERS" not in env
    assert "GIT_CONFIG_KEY_0" not in env and "GIT_CONFIG_VALUE_0" not in env
    assert "GIT_CONFIG_COUNT" not in env
    assert env.get("GIT_CONFIG_NOSYSTEM") == "1"
    assert env.get("GIT_CONFIG_GLOBAL") == os.devnull
