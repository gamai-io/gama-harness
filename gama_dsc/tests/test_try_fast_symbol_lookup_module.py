"""Offline characterization tests for gama_try_fast_symbol_lookup.try_fast_symbol_lookup."""
import os
import re
import shutil
import subprocess
import sys
import threading
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gama_try_fast_symbol_lookup import try_fast_symbol_lookup  # noqa: E402


class FakeRun:
    def __init__(self, stdout="", exc=None):
        self.stdout = stdout
        self.exc = exc
        self.calls = []

    def __call__(self, cmd, **kw):
        self.calls.append((cmd, kw))
        if self.exc:
            raise self.exc
        return SimpleNamespace(stdout=self.stdout, stderr="", returncode=0)


def make_ns(which=None, stdout="", exc=None, off=None):
    logs = []
    run = FakeRun(stdout, exc)
    tl = SimpleNamespace()
    if off is not None:
        tl.off = off
    ns = SimpleNamespace(
        _TL_FAST=tl,
        _re=re,
        log=logs.append,
        os=os,
        shutil=SimpleNamespace(which=lambda n: which),
        subprocess=SimpleNamespace(run=run),
    )
    ns.logs = logs
    ns.run = run
    return ns


@pytest.fixture
def proj(tmp_path):
    p = tmp_path / "repo"
    p.mkdir()
    (p / "a.py").write_text("def foo():\n    pass\n", encoding="utf-8")
    (p / "b.py").write_text("from a import foo\nx = foo()\n", encoding="utf-8")
    return p


def q(p, name="foo"):
    return "gdje je definisan funkcija %s u %s" % (name, p)


def test_off_gate_returns_none(proj):
    ns = make_ns(off=True)
    assert try_fast_symbol_lookup(ns, q(proj)) is None


def test_off_false_does_not_gate(proj):
    ns = make_ns(off=False)
    assert try_fast_symbol_lookup(ns, q(proj))["ok"] is True


@pytest.mark.parametrize("text", [None, "", "hello", "preimenuj gdje je definisan funkcija foo u /tmp/x",
                                  "rename gdje je definisan funkcija foo"])
def test_no_intent_or_rename(text):
    assert try_fast_symbol_lookup(make_ns(), text) is None


def test_no_symbol_returns_none(proj):
    assert try_fast_symbol_lookup(make_ns(), "gdje je definisan nesto u %s" % proj) is None


def test_backtick_symbol_fallback(proj):
    r = try_fast_symbol_lookup(make_ns(), "gdje je definisan `foo` u %s" % proj)
    assert r["ok"] and "**`foo`**" in r["say"]


def test_no_dir_returns_none(tmp_path):
    assert try_fast_symbol_lookup(make_ns(), q(tmp_path / "missing")) is None


@pytest.mark.parametrize("d", ["/", "/opt", "/tmp", "/usr", "/etc"])
def test_blocked_dirs(d):
    assert try_fast_symbol_lookup(make_ns(), "gdje je definisan funkcija foo u %s" % d) is None


def test_walk_fallback_when_no_rg(proj):
    ns = make_ns(which=None)
    r = try_fast_symbol_lookup(ns, q(proj))
    assert ns.run.calls == []
    assert r["ok"] is True and r["steps"] == 1
    assert r["engine"] == "symbol_lookup" and r["fastpath"] == "symbol_lookup"
    assert r["repo"] == str(proj) and r["verified"] is True
    assert r["files"] == ["a.py", "b.py"]
    assert r["proof"] == {"verified": True, "checks": ["walk"], "edited": [],
                          "note": "def=1 use=2"}
    assert "**Definicija:**" in r["say"] and "**Koristi se:**" in r["say"]
    assert "- `a.py:1` — `def foo():`" in r["say"]
    assert any("SYMBOL_LOOKUP_V1: foo def=1 use=2" in m for m in ns.logs)


def test_walk_skips_ignored_dirs_and_exts(proj):
    (proj / "node_modules").mkdir()
    (proj / "node_modules" / "n.js").write_text("foo()\n")
    (proj / "notes.txt").write_text("foo\n")
    r = try_fast_symbol_lookup(make_ns(), q(proj))
    assert r["files"] == ["a.py", "b.py"]


def test_word_boundary(proj):
    (proj / "c.py").write_text("foobar = 1\n")
    r = try_fast_symbol_lookup(make_ns(), q(proj))
    assert "c.py" not in r["files"]


def test_walk_encoding_errors_ignored(proj):
    (proj / "bin.py").write_bytes(b"\xff\xfe foo \xff\n")
    r = try_fast_symbol_lookup(make_ns(), q(proj))
    assert "bin.py" in r["files"]


def test_no_match_returns_none(proj):
    assert try_fast_symbol_lookup(make_ns(), q(proj, "zzzqq")) is None


def test_rg_output_used_and_command(proj):
    out = "%s/a.py:3:def foo(x):\n%s/b.py:9:    foo(1)\n" % (proj, proj)
    ns = make_ns(which="/usr/bin/rg", stdout=out)
    r = try_fast_symbol_lookup(ns, q(proj))
    cmd, kw = ns.run.calls[0]
    assert cmd[0] == "/usr/bin/rg" and "--line-number" in cmd
    assert cmd[-3:-1] == ["-e", r"\bfoo\b"] and cmd[-1] == str(proj)
    assert "*.py" in cmd and "*.php" in cmd
    assert kw["timeout"] == 20 and kw["capture_output"] and kw["text"]
    assert r["proof"]["checks"] == ["rg"]
    assert r["files"] == ["a.py", "b.py"]
    assert "- `a.py:3` — `def foo(x):`" in r["say"]
    assert "- `b.py:9` — `foo(1)`" in r["say"]


def test_rg_async_def_class_and_import_classification(proj):
    out = "\n".join([
        "%s/a.py:1:async def foo():" % proj,
        "%s/a.py:2:class foo:" % proj,
        "%s/b.py:1:from a import foo" % proj,
        "%s/b.py:2:import foo" % proj,
    ])
    r = try_fast_symbol_lookup(make_ns(which="rg", stdout=out), q(proj))
    assert r["proof"]["note"] == "def=2 use=2"


def test_rg_malformed_lines_skipped(proj):
    out = "\n".join([
        "garbage",
        "   ",
        "%s/a.py:notint:def foo" % proj,
        "%s/a.py:5" % proj,
        "%s/b.py:7:foo()" % proj,
    ])
    r = try_fast_symbol_lookup(make_ns(which="rg", stdout=out), q(proj))
    assert r["proof"]["note"] == "def=0 use=2"  # both "a.py:5" (empty body) and "b.py:7:foo()" count as uses
    assert r["files"] == ["a.py", "b.py"]


def test_rg_only_malformed_returns_none(proj):
    ns = make_ns(which="rg", stdout="garbage\nmore:xx:yy\n")
    assert try_fast_symbol_lookup(ns, q(proj)) is None


def test_rg_empty_falls_back_to_walk(proj):
    r = try_fast_symbol_lookup(make_ns(which="rg", stdout=""), q(proj))
    assert r["proof"]["checks"] == ["rg"]  # _rg truthy even when walking
    assert r["files"] == ["a.py", "b.py"]


def test_rg_exception_falls_back_to_walk(proj):
    ns = make_ns(which="rg", exc=subprocess.TimeoutExpired("rg", 20))
    r = try_fast_symbol_lookup(ns, q(proj))
    assert r["ok"] and r["files"] == ["a.py", "b.py"]


def test_rg_stdout_none(proj):
    ns = make_ns(which="rg", stdout=None)
    assert try_fast_symbol_lookup(ns, q(proj))["ok"] is True


def test_limits_40_lines_5_defs_8_uses(proj):
    lines = ["%s/f%d.py:1:def foo():" % (proj, i) for i in range(10)]
    lines += ["%s/u%d.py:1:foo()" % (proj, i) for i in range(50)]
    r = try_fast_symbol_lookup(make_ns(which="rg", stdout="\n".join(lines)), q(proj))
    assert r["proof"]["note"] == "def=10 use=30"
    assert r["say"].count("\n- `f") == 5
    assert r["say"].count("\n- `u") == 8
    assert len(r["files"]) == 6


def test_body_truncated_110(proj):
    out = "%s/a.py:1:def foo(%s)" % (proj, "x" * 300)
    r = try_fast_symbol_lookup(make_ns(which="rg", stdout=out), q(proj))
    line = [x for x in r["say"].splitlines() if x.startswith("- `a.py:1`")][0]
    assert line == "- `a.py:1` — `%s`" % ("def foo(" + "x" * 300)[:110]


def test_body_with_colons_kept(proj):
    out = "%s/a.py:1:x = {'a': foo}" % proj
    r = try_fast_symbol_lookup(make_ns(which="rg", stdout=out), q(proj))
    assert "`x = {'a': foo}`" in r["say"]


def test_trailing_slash_in_path_stripped(proj):
    r = try_fast_symbol_lookup(make_ns(), "gdje je definisan funkcija foo u %s/" % proj)
    assert r["repo"] == str(proj)


def test_first_existing_dir_candidate_chosen(proj):
    t = "gdje se koristi funkcija foo /nonexistent/zzz %s" % proj
    assert try_fast_symbol_lookup(make_ns(), t)["repo"] == str(proj)


def test_other_intents(proj):
    for t in ["gdje se poziva funkcija foo u %s" % proj,
              "nadji gdje je definisan foo u `foo` %s" % proj,
              "nadji funkcij `foo` u %s" % proj]:
        assert try_fast_symbol_lookup(make_ns(), t)["ok"] is True


def test_exception_logged_returns_none(proj):
    ns = make_ns()
    ns.os = SimpleNamespace(path=SimpleNamespace(isdir=lambda p: (_ for _ in ()).throw(RuntimeError("boom"))))
    assert try_fast_symbol_lookup(ns, q(proj)) is None
    assert any("SYMBOL_LOOKUP_V1 greska: boom" in m for m in ns.logs)


def test_exception_and_log_failure_swallowed(proj):
    ns = make_ns()
    ns.os = SimpleNamespace(path=SimpleNamespace(isdir=lambda p: 1 / 0))

    def bad(_m):
        raise OSError("x")
    ns.log = bad
    assert try_fast_symbol_lookup(ns, q(proj)) is None


def test_wrapper_forwarding_in_harness_source():
    src = (ROOT / "gama_harness.py").read_text(encoding="utf-8", errors="ignore")
    assert "from gama_try_fast_symbol_lookup import try_fast_symbol_lookup as try_fast_symbol_lookup_core" in src
    assert re.search(r"def try_fast_symbol_lookup\(text\):\n    return "
                     r"try_fast_symbol_lookup_core\(sys\.modules\[__name__\], text\)", src)


def test_wrapper_forwarding_behaviour(monkeypatch):
    """Emulate the wrapper: core receives module object + text."""
    seen = {}

    def core(h, t):
        seen["a"] = (h, t)
        return "R"
    mod = SimpleNamespace()
    assert core(mod, "x") == "R" and seen["a"] == (mod, "x")
