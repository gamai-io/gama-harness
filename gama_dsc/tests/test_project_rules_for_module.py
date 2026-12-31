"""Offline characterization tests for gama_project_rules_for.project_rules_for and harness wrapper."""
import os
import re
import sys
import types

import pytest

import gama_project_rules_for as prf


class _FakeMB(types.ModuleType):
    def __init__(self, block=""):
        super().__init__("gama_memory_bank")
        self.block = block
        self.calls = []

    def prompt_block(self, root, max_chars=6000):
        self.calls.append((str(root), max_chars))
        if isinstance(self.block, Exception):
            raise self.block
        return self.block


@pytest.fixture(autouse=True)
def _mb(monkeypatch):
    mb = _FakeMB("")
    monkeypatch.setitem(sys.modules, "gama_memory_bank", mb)
    monkeypatch.delenv("GAMA_PROJECT_DIR", raising=False)
    return mb


def _ns(safe=False, proj="", deny=None):
    calls = {"code": [], "deny": []}

    def _code(text):
        calls["code"].append(text)
        if isinstance(proj, Exception):
            raise proj
        return proj

    def _deny(p):
        calls["deny"].append(p)
        return bool(deny and deny(p))

    ns = types.SimpleNamespace(
        _code_project_dir=_code,
        _fs_deny_name=_deny,
        _re=re,
        _safe_mode_on=lambda: safe,
        os=os,
    )
    ns.calls = calls
    return ns


def _w(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def test_safe_mode_returns_empty(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _w(tmp_path / "AGENTS.md", "rules")
    ns = _ns(safe=True)
    assert prf.project_rules_for(ns, "x") == ("", "")
    assert ns.calls["code"] == []


def test_cwd_agents_md(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _w(tmp_path / "AGENTS.md", "  be nice \n")
    r = prf.project_rules_for(_ns(), "hello")
    assert r == ("AGENTS.md", "be nice")
    assert isinstance(r, tuple)


def test_env_override_beats_code_project_dir(tmp_path, monkeypatch):
    envd = tmp_path / "env"
    codd = tmp_path / "code"
    cwd = tmp_path / "cwd"
    for d in (envd, codd, cwd):
        d.mkdir()
    _w(envd / "AGENTS.md", "ENV")
    _w(codd / "AGENTS.md", "CODE")
    _w(cwd / "AGENTS.md", "CWD")
    monkeypatch.chdir(cwd)
    monkeypatch.setenv("GAMA_PROJECT_DIR", str(envd))
    ns = _ns(proj=str(codd))
    assert prf.project_rules_for(ns, "t") == ("AGENTS.md", "ENV")
    assert ns.calls["code"] == []  # short-circuited by env


def test_project_dir_detection_used_and_text_coerced(tmp_path, monkeypatch):
    codd = tmp_path / "code"
    cwd = tmp_path / "cwd"
    codd.mkdir()
    cwd.mkdir()
    _w(codd / "CLAUDE.md", "PROJ")
    _w(cwd / "AGENTS.md", "CWD")
    monkeypatch.chdir(cwd)
    ns = _ns(proj=str(codd))
    assert prf.project_rules_for(ns, None) == ("CLAUDE.md", "PROJ")
    assert ns.calls["code"] == [""]


def test_project_detection_exception_falls_back_to_cwd(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _w(tmp_path / "AGENTS.md", "CWD")
    assert prf.project_rules_for(_ns(proj=RuntimeError("x")), "t") == ("AGENTS.md", "CWD")


def test_candidate_priority_in_one_dir(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _w(tmp_path / ".gama" / "rules.md", "gama")
    _w(tmp_path / ".cursorrules", "cursor")
    assert prf.project_rules_for(_ns(), "t") == (".cursorrules", "cursor")
    _w(tmp_path / "CLAUDE.md", "claude")
    assert prf.project_rules_for(_ns(), "t") == ("CLAUDE.md", "claude")
    _w(tmp_path / "AGENTS.md", "agents")
    assert prf.project_rules_for(_ns(), "t") == ("AGENTS.md", "agents")
    (tmp_path / "AGENTS.md").unlink()
    (tmp_path / "CLAUDE.md").unlink()
    (tmp_path / ".cursorrules").unlink()
    assert prf.project_rules_for(_ns(), "t") == ("rules.md", "gama")


def test_empty_file_skipped_to_next(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _w(tmp_path / "AGENTS.md", "   \n")
    _w(tmp_path / "CLAUDE.md", "next")
    assert prf.project_rules_for(_ns(), "t") == ("CLAUDE.md", "next")


def test_project_before_cwd(tmp_path, monkeypatch):
    proj = tmp_path / "proj"
    cwd = tmp_path / "cwd"
    proj.mkdir()
    cwd.mkdir()
    _w(proj / ".cursorrules", "P")
    _w(cwd / "AGENTS.md", "C")
    monkeypatch.chdir(cwd)
    assert prf.project_rules_for(_ns(proj=str(proj)), "t") == (".cursorrules", "P")


def test_parent_dir_rules_found(tmp_path, monkeypatch):
    sub = tmp_path / "a" / "b"
    sub.mkdir(parents=True)
    _w(tmp_path / "a" / "GEMINI.md", "up")
    monkeypatch.chdir(sub)
    assert prf.project_rules_for(_ns(), "t") == ("GEMINI.md", "up")


def test_cap_truncation(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _w(tmp_path / "AGENTS.md", "x" * 500)
    name, body = prf.project_rules_for(_ns(), "t", cap=100)
    assert name == "AGENTS.md"
    assert body == "x" * 100


def test_import_included_and_confined(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _w(tmp_path / "extra.md", "IMPORTED")
    outside = _w(tmp_path.parent / (tmp_path.name + "_out.md"), "SECRET")
    _w(tmp_path / "AGENTS.md", "head\n@extra.md\n@%s\n" % outside)
    name, body = prf.project_rules_for(_ns(), "t", cap=6000)
    assert name == "AGENTS.md"
    assert "--- extra.md ---\nIMPORTED" in body
    assert "SECRET" not in body


def test_import_denied_by_fs_deny_name(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _w(tmp_path / "sec.md", "TOPSECRET")
    _w(tmp_path / "AGENTS.md", "head\n@sec.md\n")
    ns = _ns(deny=lambda p: p.endswith("sec.md"))
    name, body = prf.project_rules_for(ns, "t")
    assert "TOPSECRET" not in body
    assert any(p.endswith("sec.md") for p in ns.calls["deny"])


def test_deny_exception_does_not_block_import(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _w(tmp_path / "ok.md", "FINE")
    _w(tmp_path / "AGENTS.md", "head\n@ok.md\n")
    ns = _ns()

    def boom(p):
        raise RuntimeError("deny")

    ns._fs_deny_name = boom
    assert "FINE" in prf.project_rules_for(ns, "t")[1]


def test_import_skipped_when_budget_low(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _w(tmp_path / "ok.md", "FINE")
    _w(tmp_path / "AGENTS.md", "head\n@ok.md\n")
    name, body = prf.project_rules_for(_ns(), "t", cap=100)
    assert "FINE" not in body


def test_read_error_skips_candidate(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _w(tmp_path / "AGENTS.md", "a")
    _w(tmp_path / "CLAUDE.md", "c")
    real_open = open

    def fake_open(p, *a, **k):
        if str(p).endswith("AGENTS.md"):
            raise OSError("nope")
        return real_open(p, *a, **k)

    monkeypatch.setattr("builtins.open", fake_open)
    assert prf.project_rules_for(_ns(), "t") == ("CLAUDE.md", "c")


def test_directory_named_like_candidate_ignored(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "AGENTS.md").mkdir()
    _w(tmp_path / "CLAUDE.md", "c")
    assert prf.project_rules_for(_ns(), "t") == ("CLAUDE.md", "c")


def test_memory_bank_appended(tmp_path, monkeypatch, _mb):
    monkeypatch.chdir(tmp_path)
    _mb.block = "MBDATA"
    _w(tmp_path / "AGENTS.md", "rules")
    name, body = prf.project_rules_for(_ns(), "t")
    assert name == "AGENTS.md"
    assert body == "rules\n\n## MEMORY BANK\nMBDATA"
    assert _mb.calls[0][0] == os.path.realpath(str(tmp_path)) or _mb.calls[0][0] == str(tmp_path)
    assert _mb.calls[0][1] == min(4000, max(500, 6000 - len("rules")))


def test_memory_bank_error_ignored(tmp_path, monkeypatch, _mb):
    monkeypatch.chdir(tmp_path)
    _mb.block = RuntimeError("mb")
    _w(tmp_path / "AGENTS.md", "rules")
    assert prf.project_rules_for(_ns(), "t") == ("AGENTS.md", "rules")


def test_memory_bank_only_fallback(tmp_path, monkeypatch, _mb):
    empty = tmp_path / "empty"
    empty.mkdir()
    monkeypatch.chdir(empty)
    monkeypatch.setattr(os, "getcwd", lambda: str(empty))
    # isolate from any rules files in ancestors
    monkeypatch.setattr(os.path, "isfile", lambda p: False)
    _mb.block = "ONLYMB" * 10
    name, body = prf.project_rules_for(_ns(), "t", cap=20)
    assert name == "memory-bank.md"
    assert body == ("ONLYMB" * 10)[:20]
    assert _mb.calls[-1][1] == 20


def test_nothing_found_returns_empty_pair(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(os.path, "isfile", lambda p: False)
    assert prf.project_rules_for(_ns(), "t") == ("", "")


def test_harness_wrapper_forwards_and_default_cap(monkeypatch):
    import gama_harness as g

    seen = {}

    def fake(h, text, cap=None):
        seen.update(h=h, text=text, cap=cap)
        return ("n", "b")

    monkeypatch.setattr(g, "_project_rules_for_core", fake)
    assert g._project_rules_for("T") == ("n", "b")
    assert seen["h"] is sys.modules[g.__name__]
    assert seen["text"] == "T" and seen["cap"] == 6000
    g._project_rules_for("T2", cap=77)
    assert seen["cap"] == 77
