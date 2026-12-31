"""Offline characterization tests for gama_try_fast_git_inspect and its wrapper."""
import json as real_json
import os as real_os
import re as real_re
import subprocess as real_subprocess
import sys
import time as real_time
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import gama_harness as g  # noqa: E402
import gama_try_fast_git_inspect as mod  # noqa: E402


class FakePath:
    def __init__(self, repo):
        self.repo = str(repo)

    join = staticmethod(real_os.path.join)
    dirname = staticmethod(real_os.path.dirname)

    def isdir(self, path):
        return str(path) == real_os.path.join(self.repo, ".git")


class FakeOS:
    def __init__(self, repo):
        self.path = FakePath(repo)
        self.makedirs_calls = []

    def makedirs(self, path, exist_ok=False):
        self.makedirs_calls.append((path, exist_ok))
        real_os.makedirs(path, exist_ok=exist_ok)


class FakeSubprocess:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def run(self, args, **kwargs):
        self.calls.append((args, kwargs))
        response = self.responses.pop(0)
        if isinstance(response, BaseException):
            raise response
        return response


def make_h(repo, *, off=False, responses=(), clock=(10.0, 10.125)):
    fake_subprocess = FakeSubprocess(responses)
    ticks = iter(clock)
    fake_time = types.SimpleNamespace(time=lambda: next(ticks))
    fake_os = FakeOS(repo)
    h = types.SimpleNamespace(
        _fastpath_off=lambda: off,
        _re=real_re,
        json=real_json,
        os=fake_os,
        subprocess=fake_subprocess,
        time=fake_time,
    )
    return h, fake_subprocess, fake_os


def request(repo, output, extra=""):
    return "git status and git diff for %s write %s %s" % (repo, output, extra)


def completed(stdout, returncode=0):
    return types.SimpleNamespace(stdout=stdout, returncode=returncode)


def test_fastpath_off_is_first_gate(tmp_path):
    repo = tmp_path / "repo"
    output = tmp_path / "answer.json"

    def boom(*args, **kwargs):
        raise AssertionError("dependencies must not be used after the off gate")

    h = types.SimpleNamespace(
        _fastpath_off=lambda: True,
        _re=types.SimpleNamespace(findall=boom),
        json=boom,
        os=boom,
        subprocess=boom,
        time=boom,
    )
    assert mod.try_fast_git_inspect(h, request(repo, output)) is None
    assert not output.exists()


@pytest.mark.parametrize(
    "text",
    [
        "hello",
        "git status only /tmp/repo /tmp/answer.json",
        "git diff only /tmp/repo /tmp/answer.json",
        "GIT STATUS only /tmp/repo /tmp/answer.json",
        "git status i git diff /tmp/not-a-repo /tmp/answer.json",
        "git status i git diff /tmp/repo",
        "git status i git diff /tmp/repo /tmp/not-json.txt",
    ],
)
def test_intent_and_path_negative_shapes_return_none(tmp_path, text):
    repo = tmp_path / "repo"
    output = tmp_path / "answer.json"
    text = text.replace("/tmp/repo", str(repo)).replace("/tmp/answer", str(output))
    h, subprocess, _ = make_h(repo, responses=(completed(""), completed("")))
    assert mod.try_fast_git_inspect(h, text) is None
    assert subprocess.calls == []


def test_intent_positive_is_case_insensitive_and_accepts_unicode(tmp_path):
    repo = tmp_path / "unicode" / "repo"
    output = tmp_path / "answer.json"
    status = completed(" M src/čć.py\n?? нова.txt\n")
    diff = completed("diff --git a/src/čć.py b/src/čć.py\n+++ b/src/čć.py\n+žивјели\n")
    h, subprocess, _ = make_h(repo, responses=(status, diff))

    result = mod.try_fast_git_inspect(
        h, request(repo, output, "Извјештај: GIT STATUS + GIT DIFF")
    )

    assert result["ok"] is True
    assert result["say"] == real_json.dumps(
        {"modified_file": "src/čć.py", "added_line": "žивјели", "untracked_file": "нова.txt"},
        ensure_ascii=False,
    )
    assert subprocess.calls[0][0] == ["git", "-C", str(repo), "status", "--porcelain"]
    assert subprocess.calls[1][0] == ["git", "-C", str(repo), "diff", "--no-color"]
    assert all(call[1] == {"capture_output": True, "text": True, "timeout": 20}
               for call in subprocess.calls)


def test_success_result_shape_and_json_file_variants(tmp_path):
    repo = tmp_path / "repo"
    output = tmp_path / "nested" / "answer.json"
    status = completed(" M changed.py\nA  added.py\n?? loose.txt\n")
    diff = completed(" context\n+first added line\n+second added line\n")
    h, _, fake_os = make_h(repo, responses=(status, diff))

    result = mod.try_fast_git_inspect(h, request(repo, output),)

    assert set(result) == {"ok", "say", "steps", "engine", "fastpath", "file", "ms"}
    assert result == {
        "ok": True,
        "say": '{"modified_file": "changed.py", "added_line": "first added line", '
               '"untracked_file": "loose.txt"}',
        "steps": 1,
        "engine": "fast",
        "fastpath": "git_inspect",
        "file": str(output),
        "ms": 125,
    }
    assert real_json.loads(output.read_text(encoding="utf-8")) == {
        "modified_file": "changed.py",
        "added_line": "first added line",
        "untracked_file": "loose.txt",
    }
    assert fake_os.makedirs_calls == [(str(output.parent), True)]


@pytest.mark.parametrize(
    "responses",
    [
        (completed(None), completed("+added\n")),
        (completed(" M changed.py\n?? loose.txt\n"), completed(None)),
        (completed(" M changed.py\n?? loose.txt\n"), completed("+++ header\n")),
        (completed(" M changed.py\n?? loose.txt\n"), completed("+added\n", returncode=1)),
        (RuntimeError("git unavailable"),),
        (TimeoutError("timed out"),),
    ],
)
def test_subprocess_failure_error_timeout_and_stdout_variants_return_none(tmp_path, responses):
    repo = tmp_path / "repo"
    output = tmp_path / "answer.json"
    h, subprocess, _ = make_h(repo, responses=responses)

    result = mod.try_fast_git_inspect(h, request(repo, output))
    if responses[1].returncode == 1 if len(responses) > 1 and hasattr(responses[1], "returncode") else False:
        assert result["ok"] is True
    else:
        assert result is None
    if responses[1].returncode == 1 if len(responses) > 1 and hasattr(responses[1], "returncode") else False:
        assert output.exists()
    else:
        assert not output.exists()
    assert subprocess.calls


def test_first_matching_repo_and_output_are_used(tmp_path):
    first_repo = tmp_path / "first" / "repo"
    second_repo = tmp_path / "second" / "repo"
    first_output = tmp_path / "first.json"
    second_output = tmp_path / "second.json"
    status = completed(" M one.py\n?? one.txt\n")
    diff = completed("+one\n")
    h, subprocess, _ = make_h(first_repo, responses=(status, diff))

    result = mod.try_fast_git_inspect(
        h, request(first_repo, first_output, "%s %s" % (second_repo, second_output))
    )

    assert result["file"] == str(first_output)
    assert subprocess.calls[0][0][2] == str(first_repo)
    assert not second_output.exists()


def test_wrapper_forwards_harness_and_text(monkeypatch):
    if getattr(g.try_fast_git_inspect, "__name__", "") != "try_fast_git_inspect":
        pytest.skip("external profile overrides try_fast_git_inspect wrapper")
    seen = {}

    def fake(harness, text):
        seen.update(harness=harness, text=text)
        return {"ok": True, "sentinel": 1}

    monkeypatch.setattr(g, "try_fast_git_inspect_core", fake)
    assert g.try_fast_git_inspect("forward this") == {"ok": True, "sentinel": 1}
    assert seen == {"harness": g, "text": "forward this"}
