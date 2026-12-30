"""Backend @-mention context expansion: @git and @folder:<path> (allowed roots only)."""
import os
import shutil
import subprocess

import pytest

import gama_harness as g


def test_no_mention_returns_unchanged():
    assert g._mention_expand("hello world") == "hello world"
    assert g._mention_expand("") == ""


@pytest.mark.skipif(shutil.which("git") is None, reason="git missing")
def test_git_mention_appends_status_and_diff(tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    repo.mkdir()
    env = dict(os.environ, GIT_CONFIG_NOSYSTEM="1", GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t",
               GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")
    subprocess.run(["git", "init", "-q", str(repo)], check=True, env=env)
    (repo / "a.txt").write_text("one\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(repo), "add", "a.txt"], check=True, env=env)
    subprocess.run(["git", "-C", str(repo), "commit", "-q", "-m", "init"], check=True, env=env)
    (repo / "a.txt").write_text("two\n", encoding="utf-8")
    (repo / "new.txt").write_text("n\n", encoding="utf-8")
    monkeypatch.setattr(g, "WORKDIR", str(repo))
    out = g._mention_expand("molim @git pregled")
    assert "molim @git pregled" in out
    assert "[@git status]" in out and "[@git diff --stat]" in out
    assert "a.txt" in out and "new.txt" in out


def test_folder_mention_allowed_and_refused(tmp_path):
    d = tmp_path / "ctxdir"
    d.mkdir()
    (d / "b.txt").write_text("b", encoding="utf-8")
    (d / "a.txt").write_text("a", encoding="utf-8")
    (d / "sub").mkdir()
    (d / "sub" / "c.txt").write_text("c", encoding="utf-8")
    out = g._mention_expand("vidi @folder:" + str(d))
    assert "[@folder " in out and "a.txt" in out and "b.txt" in out
    assert "sub/c.txt" in out
    # nonexistent
    miss = g._mention_expand("@folder:" + str(tmp_path / "nope"))
    assert "ne postoji ili nije dozvoljen" in miss
    # outside allowed roots refused (no listing)
    blocked = g._mention_expand("@folder:/etc")
    assert "ne postoji ili nije dozvoljen" in blocked
    assert "passwd" not in blocked


def test_dir_alias_and_cap(tmp_path):
    d = tmp_path / "many"
    d.mkdir()
    for i in range(230):
        (d / ("f%03d.txt" % i)).write_text("x", encoding="utf-8")
    out = g._mention_expand("@dir:" + str(d))
    assert "[@folder " in out
    # capped at 200 entries and output <= 6000 appended context
    assert out.count("f0") <= 210
    assert len(out) <= 6100


def test_folder_relative_to_workdir_and_tilde(tmp_path, monkeypatch):
    repo = tmp_path / "work"
    repo.mkdir()
    (repo / "rel.txt").write_text("r", encoding="utf-8")
    monkeypatch.setattr(g, "WORKDIR", str(repo))
    out = g._mention_expand("@folder:.")
    assert "[@folder " in out and "rel.txt" in out
    # trailing punctuation stripped
    out2 = g._mention_expand("see (@folder:.)")
    assert "[@folder " in out2 and "rel.txt" in out2
    home = tmp_path / "home"
    home.mkdir()
    (home / "h.txt").write_text("h", encoding="utf-8")
    monkeypatch.setenv("HOME", str(home))
    out3 = g._mention_expand("@folder:~/")
    assert "[@folder " in out3 and "h.txt" in out3


def test_long_prompt_total_output_capped(tmp_path):
    d = tmp_path / "d"
    d.mkdir()
    for i in range(5):
        (d / ("x%d.txt" % i)).write_text("x", encoding="utf-8")
    long_prompt = "p" * 5900
    out = _ = g._mention_expand(long_prompt + " @folder:" + str(d))
    assert out.startswith(long_prompt)
    assert len(out) <= 6000
