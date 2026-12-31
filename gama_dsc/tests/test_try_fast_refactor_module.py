"""Offline characterization tests for gama_try_fast_refactor and the harness wrapper."""
import os
import re
import time
import types

import pytest

import gama_try_fast_refactor as m

RENAME_RE = re.compile(r"(?i)rename\s+(\w+)\s+(?:to|u)\s+(\w+)")


class Env:
    def __init__(self, tmp_path, test_cmd="", verify=None, code_like=True, proj=None):
        self.logs = []
        self.diffs = []
        self.bak = tmp_path / "bak"
        self.bak.mkdir(exist_ok=True)
        self.verify_calls = []
        self.proj = proj
        self.test_cmd = test_cmd
        self.verify = verify or {"ok": True, "cmd": test_cmd, "out": "1 passed", "rc": 0}
        self.code_like = code_like
        self.workdir = str(tmp_path / "work")
        os.makedirs(self.workdir, exist_ok=True)

    def ns(self):
        def verify(proj, cmd):
            self.verify_calls.append((proj, cmd))
            return self.verify

        return types.SimpleNamespace(
            WORKDIR=self.workdir,
            _REFACTOR_RENAME_RE=RENAME_RE,
            _bak_dir_for=lambda ts: str(self.bak),
            _code_like=lambda t: self.code_like,
            _code_project_dir=lambda t: self.proj,
            _code_test_cmd=lambda p: self.test_cmd,
            _code_verify_run=verify,
            _emit_diff_event=lambda fp, a, b: self.diffs.append((fp, a, b)),
            _re=re,
            log=lambda msg, *a, **k: self.logs.append(msg),
            os=os,
            time=time,
        )


@pytest.fixture
def proj(tmp_path, monkeypatch):
    monkeypatch.delenv("GAMA_PROJECT_DIR", raising=False)
    p = tmp_path / "proj"
    (p / "app").mkdir(parents=True)
    (p / "app" / "a.py").write_text("def foo():\n    return foo_bar + foo\n")
    (p / "app" / "b.js").write_text("foo(); foo2();\n")
    (p / "app" / "c.txt").write_text("foo\n")
    return p


def run(tmp_path, proj, text="rename foo to baz", **kw):
    env = Env(tmp_path, proj=str(proj), **kw)
    return env, m.try_fast_refactor(env.ns(), text)


def test_not_code_like_none(tmp_path, proj):
    env, r = run(tmp_path, proj, code_like=False)
    assert r is None


@pytest.mark.parametrize("text", ["", None, "hello world", "rename foo to foo", "rename to u x",
                                   "rename foo to baz u fajl a.py"])
def test_non_refactor_none(tmp_path, proj, text):
    env, r = run(tmp_path, proj, text=text)
    assert r is None
    assert (proj / "app" / "a.py").read_text().startswith("def foo")


def test_no_project_or_workdir_none(tmp_path, proj):
    env = Env(tmp_path, proj=None)
    assert m.try_fast_refactor(env.ns(), "rename foo to baz") is None
    env = Env(tmp_path, proj=str(tmp_path / "missing"))
    assert m.try_fast_refactor(env.ns(), "rename foo to baz") is None
    env = Env(tmp_path)
    env.proj = env.workdir
    assert m.try_fast_refactor(env.ns(), "rename foo to baz") is None


def test_rename_word_boundary_and_shape(tmp_path, proj):
    env, r = run(tmp_path, proj)
    assert (proj / "app" / "a.py").read_text() == "def baz():\n    return foo_bar + baz\n"
    assert (proj / "app" / "b.js").read_text() == "baz(); foo2();\n"
    assert (proj / "app" / "c.txt").read_text() == "foo\n"
    assert r["ok"] is True and r["engine"] == "refactor" and r["fastpath"] == "refactor_rename"
    assert sorted(r["files"]) == ["app/a.py", "app/b.js"]
    assert r["replacements"] == 3
    assert r["repo"] == str(proj) and r["steps"] == 1
    assert r["verified"] is True
    assert r["proof"]["note"] == "py_compile ok"
    assert r["test"] == {"cmd": "", "ok": None, "rc": None, "out": ""}
    assert "`foo` → `baz`" in r["say"]
    assert env.verify_calls == []


def test_backups_and_diff_events(tmp_path, proj):
    env, r = run(tmp_path, proj)
    assert (env.bak / "a.py").read_text() == "def foo():\n    return foo_bar + foo\n"
    assert (env.bak / "b.js").read_text() == "foo(); foo2();\n"
    assert len(env.diffs) == 2
    assert all("foo" in d[1] and "baz" in d[2] for d in env.diffs)


def test_diff_event_and_backup_errors_tolerated(tmp_path, proj):
    env = Env(tmp_path, proj=str(proj))
    ns = env.ns()
    ns._emit_diff_event = lambda *a: 1 / 0
    ns._bak_dir_for = lambda ts: str(tmp_path / "nope" / "x")
    r = m.try_fast_refactor(ns, "rename foo to baz")
    assert r["ok"] is True
    assert any("BAK_SKIP_V1" in l for l in env.logs)


def test_env_project_dir_and_no_app_scope(tmp_path, monkeypatch):
    p = tmp_path / "p2"
    p.mkdir()
    (p / "x.py").write_text("old = 1\n")
    monkeypatch.setenv("GAMA_PROJECT_DIR", str(p))
    env = Env(tmp_path, proj=None)
    r = m.try_fast_refactor(env.ns(), "rename old to new")
    assert r["files"] == ["x.py"]
    assert (p / "x.py").read_text() == "new = 1\n"


def test_skip_dirs(tmp_path, proj):
    (proj / "app" / "node_modules").mkdir()
    (proj / "app" / "node_modules" / "z.js").write_text("foo\n")
    env, r = run(tmp_path, proj)
    assert (proj / "app" / "node_modules" / "z.js").read_text() == "foo\n"


def test_no_matches_none(tmp_path, proj):
    env, r = run(tmp_path, proj, text="rename zzz to yyy")
    assert r is None


def test_explicit_file_paths(tmp_path, proj):
    f = proj / "app" / "a.py"
    env, r = run(tmp_path, proj, text="rename foo to baz in %s" % f)
    assert r["files"] == [os.path.relpath(str(f), str(proj))]
    assert (proj / "app" / "b.js").read_text() == "foo(); foo2();\n"


def test_test_cmd_pass(tmp_path, proj):
    env, r = run(tmp_path, proj, test_cmd="pytest -q",
                 verify={"ok": True, "cmd": "pytest -q", "out": "ok", "rc": 0})
    assert env.verify_calls == [(str(proj), "pytest -q")]
    assert r["ok"] is True and r["verified"] is True
    assert r["proof"]["checks"] == ["test rc=0"] and r["proof"]["note"] == "test rc=0"
    assert r["proof"]["cmd"] == "pytest -q" and r["proof"]["rc"] == 0
    assert "→ PASS" in r["say"]


def test_test_cmd_fail(tmp_path, proj):
    env, r = run(tmp_path, proj, test_cmd="pytest -q",
                 verify={"ok": False, "cmd": "pytest -q", "out": "x" * 3000, "rc": 1})
    assert r["ok"] is False
    assert r["test"]["ok"] is False and r["test"]["rc"] == 1
    assert len(r["test"]["out"]) == 1500
    assert "→ FAIL" in r["say"]
    assert r["verified"] is True  # falls back to py_compile checks


def test_test_timeout_none_ok_is_ok(tmp_path, proj):
    env, r = run(tmp_path, proj, test_cmd="pytest",
                 verify={"ok": None, "cmd": "pytest", "out": "timeout", "rc": None})
    assert r["ok"] is True
    assert "→ FAIL" in r["say"]


def test_syntax_error_unverified(tmp_path, proj):
    (proj / "app" / "a.py").write_text("foo(\n")
    env, r = run(tmp_path, proj)
    assert r["verified"] is False
    assert r["proof"]["note"] == "syntax: app/a.py"


def test_show_content(tmp_path, proj):
    env, r = run(tmp_path, proj, text="rename foo to baz pokazi sadržaj")
    assert "Novi sadrzaj" in r["say"]


def test_internal_exception_returns_none(tmp_path, proj):
    env = Env(tmp_path, proj=str(proj))
    ns = env.ns()
    ns._code_test_cmd = lambda p: 1 / 0
    assert m.try_fast_refactor(ns, "rename foo to baz") is None
    assert any("greska" in l for l in env.logs)


def test_harness_wrapper_delegates(monkeypatch):
    import sys
    import gama_harness as g
    if getattr(g.try_fast_refactor, "__name__", "") != "try_fast_refactor":
        pytest.skip("external profile overrides try_fast_refactor")
    seen = {}

    def fake(h, text):
        seen["a"] = (h, text)
        return {"ok": True}

    monkeypatch.setattr(g, "try_fast_refactor_core", fake)
    assert g.try_fast_refactor("hello") == {"ok": True}
    assert seen["a"] == (sys.modules["gama_harness"], "hello")
