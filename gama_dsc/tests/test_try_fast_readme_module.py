"""Offline characterization tests for gama_try_fast_readme and the harness wrapper."""
import builtins
import os
import re
import types

import pytest

import gama_try_fast_readme as m


GOOD_README = (
    "# Greet\n\n## Installation\n\n## Usage\n\n"
    "`python -m greet --name Ana`\n\n## License\n"
)


class Env:
    def __init__(self, llm=None, off=False):
        self.off = off
        self.calls = []
        self.responses = list(llm if llm is not None else [{"ok": True, "text": GOOD_README, "ms": 12}])

    def nt4_llm(self, prompt, **kwargs):
        self.calls.append((prompt, kwargs))
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response

    def ns(self):
        return types.SimpleNamespace(
            _fastpath_explicit_off=lambda: self.off,
            _nt4_llm=self.nt4_llm,
            _re=re,
            os=os,
        )


def _project(tmp_path, source="print('hello')\n"):
    project = tmp_path / "project"
    project.mkdir()
    (project / "greet.py").write_text(source, encoding="utf-8")
    return project


def _request(project, output):
    return "Napravi README.md za greet projekat u %s, sacuvaj u %s" % (project, output)


def run(env, text):
    return m.try_fast_readme(env.ns(), text)


def test_gate_off_returns_none_without_call(tmp_path):
    env = Env(off=True)
    assert run(env, _request(tmp_path, tmp_path / "README.md")) is None
    assert env.calls == []


@pytest.mark.parametrize(
    "text",
    [
        "",
        None,
        "pozdrav za projekat",
        "napravi fajl /tmp/README.md bez greet",
        "napravi README.md za pozdravni projekat",
        "napravi readme /tmp/a.txt za greet",
        "Generiši README.md za grееt",  # Cyrillic е is not the literal trigger word.
    ],
)
def test_intent_negative_returns_none(text):
    env = Env()
    assert run(env, text) is None
    assert env.calls == []


def test_intent_positive_supports_unicode_text_and_absolute_paths(tmp_path):
    project = _project(tmp_path)
    output = tmp_path / "nested" / "README.md"
    env = Env()
    result = run(env, "Generiši README.md za greet — projekat č ć ž у %s i %s" % (project, output))
    assert result["ok"] is True
    assert result["file"] == str(output)
    assert output.read_text(encoding="utf-8") == GOOD_README.rstrip() + "\n"


@pytest.mark.parametrize(
    "text",
    [
        "napravi README.md za greet projekat",
        "napravi /tmp/no-such-readme.md za greet projekat",
    ],
)
def test_missing_discovery_returns_none(text):
    env = Env()
    assert run(env, text) is None
    assert env.calls == []


def test_missing_greet_source_returns_none(tmp_path):
    project = tmp_path / "project"
    project.mkdir()
    output = tmp_path / "README.md"
    env = Env()
    assert run(env, _request(project, output)) is None
    assert env.calls == []


def test_reads_source_and_truncates_at_12000_chars(tmp_path):
    project = _project(tmp_path, "x" * 13000)
    output = tmp_path / "README.md"
    env = Env()
    assert run(env, _request(project, output))["ok"] is True
    prompt, kwargs = env.calls[0]
    assert prompt.endswith("greet.py:\n" + "x" * 12000)
    assert "x" * 12001 not in prompt
    assert kwargs == {"max_tokens": 900, "timeout": 30.0}


@pytest.mark.parametrize(
    "response",
    [None, {"ok": False, "err": "no"}, {"ok": True, "text": "   "}, RuntimeError("offline")],
)
def test_llm_failure_none_shapes(tmp_path, response):
    project = _project(tmp_path)
    output = tmp_path / "README.md"
    env = Env(llm=[response])
    assert run(env, _request(project, output)) is None
    assert not output.exists()


@pytest.mark.parametrize(
    "text",
    [
        "# Greet\n## Installation\n## Usage\n## License\npython -m greet --name Ana",
        "# Greet\n## Installation\n## Usage\n## License\npython  -m  greet  --name Ana",
    ],
)
def test_llm_success_returns_exact_dict_shape(tmp_path, text):
    project = _project(tmp_path)
    output = tmp_path / "README.md"
    env = Env(llm=[{"ok": True, "text": "  " + text + "  ", "ms": 37}])
    result = run(env, _request(project, output))
    assert result == {
        "ok": True,
        "say": text,
        "steps": 1,
        "engine": "fast",
        "fastpath": "readme",
        "file": str(output),
        "ms": 37,
    }
    assert output.read_text(encoding="utf-8") == text + "\n"


@pytest.mark.parametrize(
    "text",
    [
        "# Greet\n## Installation\n## Usage\n## License",
        "# Greet\n## Installation\n## Usage\n## License\npython -m greet --name An",
    ],
)
def test_llm_content_validation_returns_none(tmp_path, text):
    project = _project(tmp_path)
    output = tmp_path / "README.md"
    env = Env(llm=[{"ok": True, "text": text, "ms": 1}])
    assert run(env, _request(project, output)) is None
    assert not output.exists()


def test_read_error_returns_none(tmp_path, monkeypatch):
    project = _project(tmp_path)
    output = tmp_path / "README.md"
    real_open = builtins.open

    def failing_open(path, *args, **kwargs):
        if os.fspath(path) == os.fspath(project / "greet.py"):
            raise OSError("read failed")
        return real_open(path, *args, **kwargs)

    monkeypatch.setattr(builtins, "open", failing_open)
    env = Env()
    assert run(env, _request(project, output)) is None
    assert env.calls == []


def test_write_error_returns_none(tmp_path, monkeypatch):
    project = _project(tmp_path)
    output = tmp_path / "README.md"
    real_open = builtins.open

    def failing_open(path, *args, **kwargs):
        if os.fspath(path) == os.fspath(output):
            raise OSError("write failed")
        return real_open(path, *args, **kwargs)

    monkeypatch.setattr(builtins, "open", failing_open)
    env = Env()
    assert run(env, _request(project, output)) is None
    assert len(env.calls) == 1


def test_harness_wrapper_forwards_namespace_and_text(monkeypatch):
    import gama_harness as g

    if getattr(g.try_fast_readme, "__name__", "") != "try_fast_readme":
        pytest.skip("external profile overrides try_fast_readme")
    seen = {}

    def fake(harness, text):
        seen["args"] = (harness, text)
        return {"ok": "sentinel"}

    monkeypatch.setattr(g, "try_fast_readme_core", fake)
    assert g.try_fast_readme("hello") == {"ok": "sentinel"}
    assert seen["args"] == (g, "hello")
