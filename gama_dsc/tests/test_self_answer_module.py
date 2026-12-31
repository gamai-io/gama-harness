"""Offline characterization tests for gama_self_answer.self_answer and the harness wrapper."""
import os
import re
import subprocess
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gama_self_answer import self_answer  # noqa: E402

SELF_MD = (
    "# SELF\n\n## Uvod\nx\n\n## Modeli\n"
    "### Mali\n- 375m model A\n- 0.4B nesto\n"
    "### Veliki\n- 1-2b model B\n- 1.2B drugo\n- ostalo\n\n## Kraj\ny\n"
)


class FakeRun:
    def __init__(self, tag="v1.2.3\n", head="abc123\n", boom=False):
        self.tag, self.head, self.boom, self.calls = tag, head, boom, []

    def __call__(self, cmd, **kw):
        self.calls.append((cmd, kw))
        if self.boom:
            raise OSError("no git")
        out = self.tag if "describe" in cmd else self.head
        return types.SimpleNamespace(stdout=out)


def make_h(tmp_path, run=None):
    return types.SimpleNamespace(
        WORKDIR=str(tmp_path), _re=re, os=os,
        subprocess=types.SimpleNamespace(run=run or FakeRun()),
    )


def test_version_question_full(tmp_path):
    (tmp_path / "VERSION").write_text(" 9.9 \n")
    run = FakeRun()
    r = self_answer(make_h(tmp_path, run), "koja je verzija harness")
    assert r == {"ok": True, "say": "## Harness verzija\n\n- **VERSION:** `9.9`\n- **git tag:** `v1.2.3`\n- **HEAD:** `abc123`",
                 "steps": 1, "engine": "self_knowledge", "trajectory": [], "verified": True}
    assert len(run.calls) == 2
    assert run.calls[0][0] == ["git", "-C", str(tmp_path), "describe", "--tags", "--abbrev=0"]
    assert run.calls[1][0] == ["git", "-C", str(tmp_path), "rev-parse", "--short", "HEAD"]
    assert run.calls[0][1]["timeout"] == 10


def test_version_english(tmp_path):
    (tmp_path / "VERSION").write_text("1")
    r = self_answer(make_h(tmp_path), "gama version?")
    assert "`1`" in r["say"]


def test_version_missing_file_uses_tag(tmp_path):
    r = self_answer(make_h(tmp_path), "harness version")
    assert "**VERSION:** `?`" in r["say"] and "`v1.2.3`" in r["say"]


def test_version_git_errors_with_version_file(tmp_path):
    (tmp_path / "VERSION").write_text("2.0")
    r = self_answer(make_h(tmp_path, FakeRun(boom=True)), "harness version")
    assert "`2.0`" in r["say"] and "**git tag:** `?`" in r["say"] and "**HEAD:** `?`" in r["say"]


def test_version_nothing_known_falls_through_to_none(tmp_path):
    assert self_answer(make_h(tmp_path, FakeRun(tag="", head="")), "harness version") is None


def test_version_with_models_appends_self_md(tmp_path):
    (tmp_path / "VERSION").write_text("3")
    (tmp_path / "SELF.md").write_text(SELF_MD)
    r = self_answer(make_h(tmp_path), "harness version i modeli")
    assert r["say"].startswith("## Harness verzija")
    assert "## Modeli" in r["say"] and "375m model A" in r["say"]
    assert "## Kraj" not in r["say"]


def test_version_with_models_no_self_md(tmp_path):
    (tmp_path / "VERSION").write_text("3")
    r = self_answer(make_h(tmp_path), "harness version model")
    assert "## Modeli" not in r["say"]


def test_version_path_gate_overridden_by_version_phrase(tmp_path):
    (tmp_path / "VERSION").write_text("4")
    r = self_answer(make_h(tmp_path), "koja je verzija harness u /tmp/x")
    assert r is not None and "`4`" in r["say"]


@pytest.mark.parametrize("text", [
    "napravi fajl verzija",
    "harness_build u /tmp/harness_build",
    "kreiraj skriptu za nase modele",
    "upisi u workspace/ nase modele",
    "kod za listu modela",
])
def test_path_action_gate_returns_none(tmp_path, text):
    (tmp_path / "SELF.md").write_text(SELF_MD)
    assert self_answer(make_h(tmp_path), text) is None


@pytest.mark.parametrize("text", [None, "", "hello world", "kako si"])
def test_unrelated_none(tmp_path, text):
    (tmp_path / "SELF.md").write_text(SELF_MD)
    assert self_answer(make_h(tmp_path), text) is None


def test_model_question_section(tmp_path):
    (tmp_path / "SELF.md").write_text(SELF_MD)
    r = self_answer(make_h(tmp_path), "koji su nasi modeli")
    assert r["ok"] and r["engine"] == "self_knowledge" and r["steps"] == 1 and r["verified"] is True
    assert r["say"].startswith("## Modeli") and "## Kraj" not in r["say"]
    assert r["proof"] == {"verified": True, "checks": ["SELF.md"], "edited": [],
                          "cmd": "tools/build_self.py", "note": "zivi izvor: HF API + portovi"}
    assert "trajectory" not in r


def test_model_question_375m_filter(tmp_path):
    (tmp_path / "SELF.md").write_text(SELF_MD)
    r = self_answer(make_h(tmp_path), "koji su nasi modeli 375m")
    assert r["say"].splitlines() == ["### Mali", "- 375m model A", "### Veliki"]


def test_model_question_1_2b_filter(tmp_path):
    (tmp_path / "SELF.md").write_text(SELF_MD)
    r = self_answer(make_h(tmp_path), "koje modele imamo 1.2b")
    lines = r["say"].splitlines()
    assert "- 1-2b model B" in lines and "- 1.2B drugo" in lines
    assert "- 375m model A" not in lines and "- ostalo" not in lines


def test_model_question_both_sizes_no_filter(tmp_path):
    (tmp_path / "SELF.md").write_text(SELF_MD)
    r = self_answer(make_h(tmp_path), "huggingface 0.4b i 1.2b")
    assert "- ostalo" in r["say"]


def test_model_question_no_section_uses_head(tmp_path):
    (tmp_path / "SELF.md").write_text("A" * 5000)
    r = self_answer(make_h(tmp_path), "huggingface")
    assert r["say"] == "A" * 3000


def test_model_say_truncated(tmp_path):
    (tmp_path / "SELF.md").write_text("## Modeli\n" + "x" * 6000 + "\n## Kraj\n")
    r = self_answer(make_h(tmp_path), "lista modela")
    assert len(r["say"]) == 3500


def test_model_question_self_md_missing(tmp_path):
    assert self_answer(make_h(tmp_path), "koji su nasi modeli") is None


def test_exception_returns_none(tmp_path):
    h = make_h(tmp_path)
    h._re = None
    assert self_answer(h, "koji su nasi modeli") is None


def test_no_subprocess_for_model_question(tmp_path):
    (tmp_path / "SELF.md").write_text(SELF_MD)
    run = FakeRun()
    self_answer(make_h(tmp_path, run), "nasi modeli")
    assert run.calls == []


def test_harness_wrapper_forwards(monkeypatch):
    import gama_self_answer
    src = (ROOT / "gama_harness.py").read_text(encoding="utf-8")
    assert "from gama_self_answer import self_answer as self_answer_core" in src
    assert "return self_answer_core(sys.modules[__name__], text)" in src
    seen = {}

    def fake(h, text):
        seen["a"] = (h, text)
        return {"ok": True}

    monkeypatch.setattr(gama_self_answer, "self_answer", fake)
    # emulate the wrapper exactly as defined in the harness
    ns = {"sys": sys, "__name__": __name__, "self_answer_core": fake}
    exec("def self_answer(text):\n    return self_answer_core(sys.modules[__name__], text)\n", ns)
    sys.modules[__name__] = sys.modules.get(__name__, types.ModuleType(__name__))
    assert ns["self_answer"]("q") == {"ok": True}
    assert seen["a"][1] == "q"
