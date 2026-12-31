"""Offline characterization tests for gama_proj_from_text and its harness wrapper."""
import os as real_os
import re as real_re
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gama_proj_from_text import proj_from_text  # noqa: E402


class ReProxy:
    findall = staticmethod(real_re.findall)
    finditer = staticmethod(real_re.finditer)


class OsProxy:
    path = real_os.path

    @staticmethod
    def exists(path):
        return real_os.path.exists(path)

    @staticmethod
    def isdir(path):
        return real_os.path.isdir(path)


def make_h(nearest):
    calls = []

    def set_last_dir(path):
        calls.append(path)

    h = types.SimpleNamespace(
        _nearest_git_root=nearest,
        _re=ReProxy,
        _sid_last_dir_set=set_last_dir,
        os=OsProxy,
    )
    h.set_calls = calls
    return h


def test_positive_quoted_path_with_spaces_and_colon_uses_git_root(tmp_path):
    project = tmp_path / "project with space:colon"
    (project / ".git").mkdir(parents=True)
    nearest_calls = []

    def nearest(path):
        nearest_calls.append(path)
        return str(project)

    h = make_h(nearest)
    result = proj_from_text(h, 'please use "' + str(project) + '" for this task')

    assert result == str(project)
    assert nearest_calls == [str(project)]
    assert h.set_calls == [str(project / ".x")]


def test_positive_relative_path_is_extracted_from_cwd(tmp_path, monkeypatch):
    project = tmp_path / "relative-project"
    (project / ".git").mkdir(parents=True)
    monkeypatch.chdir(tmp_path)
    h = make_h(lambda path: str(project) if path == "relative-project" else None)

    assert proj_from_text(h, 'run it in "relative-project"') == str(project)
    assert h.set_calls == [real_os.path.join(str(project), ".x")]


def test_existing_path_without_git_root_falls_back_to_directory(tmp_path):
    project = tmp_path / "plain project"
    project.mkdir()
    h = make_h(lambda path: None)

    result = proj_from_text(h, "use `" + str(project) + "`")

    assert result == str(project)
    assert h.set_calls == [str(project / ".x")]


def test_existing_file_without_git_root_returns_its_parent(tmp_path):
    project = tmp_path / "plain"
    project.mkdir()
    target = project / "notes.txt"
    target.write_text("x", encoding="utf-8")
    h = make_h(lambda path: None)

    assert proj_from_text(h, "inspect " + str(target)) == str(project)
    assert h.set_calls == [str(project / ".x")]


@pytest.mark.parametrize("text", [None, "", "no path here", "unicode ćirilica 東京"])
def test_none_empty_and_non_path_text_return_empty(text):
    h = make_h(lambda path: pytest.fail("nearest root must not be called"))

    assert proj_from_text(h, text) == ""
    assert h.set_calls == []


@pytest.mark.parametrize("nearest_result", [None, {"root": "/not-a-path"}])
def test_nearest_git_root_none_or_unexpected_shape_falls_back_or_is_empty(tmp_path, nearest_result):
    project = tmp_path / "fallback"
    project.mkdir()
    h = make_h(lambda path: nearest_result)

    result = proj_from_text(h, str(project))

    if nearest_result is None:
        assert result == str(project)
        assert h.set_calls == [str(project / ".x")]
    else:
        assert result == ""
        assert h.set_calls == []


@pytest.mark.parametrize("exc", [RuntimeError("git probe failed"), OSError("offline")])
def test_nearest_git_root_errors_are_swallowed(tmp_path, exc):
    project = tmp_path / "error-project"
    project.mkdir()

    def nearest(path):
        raise exc

    h = make_h(nearest)
    assert proj_from_text(h, str(project)) == ""
    assert h.set_calls == []


def test_missing_and_system_paths_are_negative(tmp_path):
    h = make_h(lambda path: pytest.fail("excluded path must not reach git lookup"))

    assert proj_from_text(h, "/definitely/missing/project") == ""
    assert proj_from_text(h, "command output: /dev/null") == ""
    assert h.set_calls == []


@pytest.mark.parametrize("core_result", ["project", {"project": "project"}, None])
def test_harness_wrapper_forwards_namespace_and_preserves_result(monkeypatch, core_result):
    import gama_harness as harness

    seen = []

    def fake_core(namespace, text):
        seen.append((namespace, text))
        return core_result

    monkeypatch.setattr(harness, "_proj_from_text_core", fake_core)

    assert harness._proj_from_text("input text") is core_result
    assert seen == [(harness, "input text")]
