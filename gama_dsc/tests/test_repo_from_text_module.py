"""Offline characterization tests for gama_repo_from_text and its harness wrapper."""

import os
import re
import sys
import types
from types import SimpleNamespace

import pytest

import gama_harness as g
import gama_repo_from_text as repo_mod


def _harness():
    """The extracted module's complete harness preamble dependency surface."""
    return SimpleNamespace(_re=re, os=os)


def _git_result(returncode=0, stdout=""):
    return SimpleNamespace(returncode=returncode, stdout=stdout)


@pytest.fixture
def fake_git(monkeypatch):
    calls = []

    def run(argv, **kwargs):
        calls.append((argv, kwargs))
        return _git_result(0, "/tmp/fake-root\n")

    fake_subprocess = types.ModuleType("subprocess")
    fake_subprocess.run = run
    monkeypatch.setitem(sys.modules, "subprocess", fake_subprocess)
    return calls


def _repo_tree(tmp_path, name="repo"):
    repo = tmp_path / name
    repo.mkdir()
    (repo / ".git").mkdir()
    return repo


@pytest.mark.parametrize("text", [None, "", "unicode ž č 😀", "https://example.test/a/b"])
def test_text_variants_without_existing_absolute_path_return_empty(tmp_path, text):
    assert repo_mod.repo_from_text(_harness(), text) == ""


def test_none_empty_and_dict_results_shapes_are_stable(tmp_path, fake_git):
    repo = _repo_tree(tmp_path)
    target = repo / "module.py"
    target.write_text("x\n", encoding="utf-8")

    assert repo_mod.repo_from_text(_harness(), None) == ""
    assert repo_mod.repo_from_text(_harness(), "") == ""
    assert repo_mod.repo_from_text(_harness(), {"path": str(target)}) == str(repo)


def test_quoted_and_backtick_absolute_paths_are_detected(tmp_path, fake_git):
    repo = _repo_tree(tmp_path)
    target = repo / "quoted.py"
    target.write_text("x\n", encoding="utf-8")

    assert repo_mod.repo_from_text(_harness(), f'open "{target}"') == str(repo)
    assert repo_mod.repo_from_text(_harness(), f"open `{target}`") == str(repo)
    assert len(fake_git) == 2


def test_absolute_file_and_directory_paths_return_the_candidate_directory(tmp_path, fake_git):
    repo = _repo_tree(tmp_path)
    nested = repo / "src"
    nested.mkdir()
    target = nested / "main.py"
    target.write_text("x\n", encoding="utf-8")

    assert repo_mod.repo_from_text(_harness(), str(target)) == str(repo)
    assert repo_mod.repo_from_text(_harness(), str(nested)) == str(repo)


def test_trailing_punctuation_is_removed_but_original_path_is_fallback(tmp_path, fake_git):
    repo = _repo_tree(tmp_path)
    target = repo / "app.py"
    target.write_text("x\n", encoding="utf-8")

    assert repo_mod.repo_from_text(_harness(), f"see {target}.,") == str(repo)
    assert repo_mod.repo_from_text(_harness(), f"see {target})") == str(repo)


@pytest.mark.parametrize(
    "text",
    [
        "relative/repo/file.py",
        "not-a-path /does/not/exist",
        "https://example.test/project/repo.git",
        "path with spaces /tmp/no-such-repo/file.py",
        "#/tmp/no-such-repo",
    ],
)
def test_path_filters_reject_relative_urls_and_nonexistent_candidates(tmp_path, text):
    assert repo_mod.repo_from_text(_harness(), text) == ""


def test_git_result_shapes_control_success_and_failure(tmp_path, monkeypatch):
    repo = _repo_tree(tmp_path)
    target = repo / "x.py"
    target.write_text("x\n", encoding="utf-8")
    results = [
        _git_result(0, f"{repo}\n"),
        _git_result(1, f"{repo}\n"),
        {"returncode": 0},
        None,
    ]

    def run(*args, **kwargs):
        result = results.pop(0)
        if isinstance(result, BaseException):
            raise result
        return result

    fake_subprocess = types.ModuleType("subprocess")
    fake_subprocess.run = run
    monkeypatch.setitem(sys.modules, "subprocess", fake_subprocess)

    assert repo_mod.repo_from_text(_harness(), str(target)) == str(repo)
    assert repo_mod.repo_from_text(_harness(), str(target)) == ""
    assert repo_mod.repo_from_text(_harness(), str(target)) == ""
    assert repo_mod.repo_from_text(_harness(), str(target)) == ""


def test_wrapper_forwards_live_harness_and_text(monkeypatch):
    seen = []
    expected = {"kind": "dict", "ok": True}

    def fake(core_harness, text):
        seen.append((core_harness, text))
        return expected

    monkeypatch.setattr(g, "_repo_from_text_core", fake)
    text = {"text": "quoted"}

    assert g._repo_from_text(text) is expected
    assert seen == [(g, text)]
