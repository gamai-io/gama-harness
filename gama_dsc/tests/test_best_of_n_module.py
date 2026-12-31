"""Offline characterization tests for gama_best_of_n and the harness wrappers."""
import hashlib
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import types

import pytest

import gama_best_of_n as bon
import gama_harness as g

_MISSING = object()


def _ns(**kw):
    h = types.SimpleNamespace(
        os=os, shutil=shutil, hashlib=hashlib, subprocess=subprocess, time=time,
        _re=re, sys=sys,
        _BON_SKIP_DIRS={".git", "node_modules", "__pycache__"},
        _BON_TLS=threading.local(), _BUDGET_TLS=threading.local(),
        _WT_TLS=threading.local(), _MISSING=_MISSING,
        log=lambda *a, **k: None,
    )
    h._bon_tree_sig = lambda root: bon.bon_tree_sig(h, root)
    h._bon_diff = lambda b, r: bon.bon_diff(h, b, r)
    h._bon_n = lambda: bon.bon_n(h)
    h._bon_max_cost = lambda: bon.bon_max_cost(h)
    h._bon_is_coding = lambda t: bon.bon_is_coding(h, t)
    h._bon_test_cmd = lambda t: bon.bon_test_cmd(h, t)
    h._bon_score = lambda *a: bon.bon_score(h, *a)
    h._bon_copy_workdir = lambda s, i: bon.bon_copy_workdir(h, s, i)
    h._bon_cleanup = lambda d: bon.bon_cleanup(h, d)
    h._bon_run_tests = lambda r, c, t: None
    h._budget_begin = lambda: None
    h._budget_state = lambda: (0.0, 0, 0)
    h._cwd_effective = lambda: "/nonexistent"
    h._RUN_AGENT_CORE = lambda *a, **k: {"ok": True, "say": "x"}
    for k, v in kw.items():
        setattr(h, k, v)
    return h


@pytest.fixture
def env(monkeypatch):
    for k in ("GAMA_BON", "GAMA_BON_MAX_COST", "GAMA_BON_APPLY", "GAMA_BON_MAX_SECONDS"):
        monkeypatch.delenv(k, raising=False)
    return monkeypatch


# ---- n / max_cost / is_coding
def test_bon_n(env):
    h = _ns()
    assert bon.bon_n(h) == 1
    for raw, exp in (("2", 2), ("9", 3), ("0", 1), ("-4", 1), ("abc", 1), ("", 1)):
        env.setenv("GAMA_BON", raw)
        assert bon.bon_n(h) == exp


def test_bon_max_cost(env):
    h = _ns()
    assert bon.bon_max_cost(h) == 0.25
    env.setenv("GAMA_BON_MAX_COST", "1.5")
    assert bon.bon_max_cost(h) == 1.5
    env.setenv("GAMA_BON_MAX_COST", "-3")
    assert bon.bon_max_cost(h) == 0.0
    env.setenv("GAMA_BON_MAX_COST", "zzz")
    assert bon.bon_max_cost(h) == 0.25


def test_bon_is_coding():
    h = _ns()
    assert bon.bon_is_coding(h, "run pytest tests") is True
    assert bon.bon_is_coding(h, "fix bug in /src/app") is True
    assert bon.bon_is_coding(h, "look at main.py") is True
    assert bon.bon_is_coding(h, "hello there") is False
    assert bon.bon_is_coding(h, "") is False
    assert bon.bon_is_coding(h, None) is False


# ---- copy_workdir / cleanup
def test_copy_workdir_skips(tmp_path):
    src = tmp_path / "src"
    (src / ".git").mkdir(parents=True)
    (src / ".git" / "cfg").write_text("x")
    (src / "node_modules").mkdir()
    (src / "node_modules" / "m.js").write_text("x")
    (src / "sub").mkdir()
    (src / "sub" / "keep.txt").write_text("keep")
    (src / "a.py").write_text("a")
    (src / "a.pyc").write_text("c")
    (src / "big.bin").write_bytes(b"0" * (10 * 1024 * 1024 + 1))
    h = _ns()
    dst = bon.bon_copy_workdir(h, str(src), 2)
    try:
        assert dst.endswith("/v2") and dst.startswith("/tmp/gama_bon_")
        assert os.path.exists(os.path.join(dst, "a.py"))
        assert os.path.exists(os.path.join(dst, "sub", "keep.txt"))
        for n in (".git", "node_modules", "a.pyc", "big.bin"):
            assert not os.path.exists(os.path.join(dst, n))
    finally:
        bon.bon_cleanup(h, dst)
    assert not os.path.exists(os.path.dirname(dst))


def test_copy_workdir_max_bytes(tmp_path):
    src = tmp_path / "src"
    src.mkdir()
    for n in ("a", "b", "c"):
        (src / n).write_bytes(b"x" * 100)
    h = _ns()
    dst = bon.bon_copy_workdir(h, str(src), 0, max_bytes=250)
    try:
        assert len(os.listdir(dst)) == 2
    finally:
        bon.bon_cleanup(h, dst)


def test_copy_workdir_missing_src_returns_dst():
    h = _ns()
    dst = bon.bon_copy_workdir(h, "/definitely/not/here", 1)
    try:
        assert os.path.isdir(dst)
    finally:
        bon.bon_cleanup(h, dst)


def test_cleanup_swallows_errors(tmp_path):
    h = _ns()
    bon.bon_cleanup(h, str(tmp_path / "nope" / "v0"))
    base = tmp_path / "base"
    (base / "v0").mkdir(parents=True)
    bon.bon_cleanup(h, str(base / "v0"))
    assert not base.exists()


# ---- tree_sig / diff
def test_tree_sig_and_diff(tmp_path):
    h = _ns()
    (tmp_path / "a.txt").write_text("aaa")
    (tmp_path / "b.txt").write_text("bb")
    (tmp_path / "x.pyc").write_text("zz")
    (tmp_path / ".git").mkdir()
    (tmp_path / ".git" / "h").write_text("h")
    sig = bon.bon_tree_sig(h, str(tmp_path))
    assert set(sig) == {"a.txt", "b.txt"}
    assert sig["a.txt"][0] == 3 and len(sig["a.txt"][1]) == 16
    assert bon.bon_diff(h, sig, str(tmp_path)) == {
        "changed": 0, "added": 0, "removed": 0, "delta_bytes": 0}
    (tmp_path / "a.txt").write_text("aaaaaa")  # changed +3
    (tmp_path / "b.txt").unlink()              # removed
    (tmp_path / "c.txt").write_text("12345")   # added +5
    d = bon.bon_diff(h, sig, str(tmp_path))
    assert d == {"changed": 3, "added": 1, "removed": 1, "delta_bytes": 8}


def test_tree_sig_missing_root():
    assert bon.bon_tree_sig(_ns(), "/no/such/dir") == {}


# ---- test_cmd
def test_test_cmd():
    h = _ns()
    assert bon.bon_test_cmd(h, "please run pytest -x tests/a.py now").startswith("pytest -x tests/a.py")
    assert bon.bon_test_cmd(h, "go test ./...") == "go test ./..."
    assert bon.bon_test_cmd(h, "run python -m pytest -q") == "python -m pytest -q"
    assert bon.bon_test_cmd(h, "pytest a && rm -rf /") == ""
    assert bon.bon_test_cmd(h, "pytest $(x)") == ""
    assert bon.bon_test_cmd(h, "nothing") == ""
    assert bon.bon_test_cmd(h, None) == ""


# ---- run_tests
def _cp(rc, out="", err=""):
    return types.SimpleNamespace(returncode=rc, stdout=out, stderr=err)


def test_run_tests_empty_and_guards():
    h = _ns()
    assert bon.bon_run_tests(h, "/", "", 10) is None
    r = bon.bon_run_tests(h, "/", "pytest; rm x", 10)
    assert r["err"] == "unsafe test command rejected" and r["failed"] == 1
    r = bon.bon_run_tests(h, "/", "bash run.sh", 10)
    assert r["err"] == "unsupported test command"
    r = bon.bon_run_tests(h, "/", "pytest 'unterminated", 10)
    assert r["rc"] == -1 and "err" in r


def test_run_tests_success_fail_timeout():
    calls = []

    def run(argv, **kw):
        calls.append((argv, kw))
        return run.ret

    h = _ns(subprocess=types.SimpleNamespace(run=run))
    run.ret = _cp(0, "3 passed in 0.1s")
    r = bon.bon_run_tests(h, "/r", "pytest -q", 1)
    assert (r["rc"], r["passed"], r["failed"]) == (0, 3, 0)
    assert calls[0][0] == ["pytest", "-q"]
    assert calls[0][1]["shell"] is False and calls[0][1]["cwd"] == "/r"
    assert calls[0][1]["timeout"] == 5  # min clamp
    run.ret = _cp(1, "2 passed, 4 failed", "boom")
    r = bon.bon_run_tests(h, "/r", "pytest", 30)
    assert (r["rc"], r["passed"], r["failed"]) == (1, 2, 4)
    assert calls[-1][1]["timeout"] == 30
    run.ret = _cp(0, "ok")
    r = bon.bon_run_tests(h, "/r", "make test", 10)
    assert (r["passed"], r["failed"]) == (1, 0)
    run.ret = _cp(2, "")
    r = bon.bon_run_tests(h, "/r", "make test", 10)
    assert (r["passed"], r["failed"]) == (0, 1)

    def to(argv, **kw):
        raise subprocess.TimeoutExpired(argv, 5)

    h2 = _ns(subprocess=types.SimpleNamespace(run=to))
    r = bon.bon_run_tests(h2, "/r", "pytest", 10)
    assert r["rc"] == -1 and r["failed"] == 1 and r["err"]


# ---- score
def test_score():
    h = _ns()
    assert bon.bon_score(h, None, None, {"changed": 2, "delta_bytes": 10}, True) == (
        0, 0, 0, 1, -2, -10, 1)
    assert bon.bon_score(h, None, None, None, False) == (0, 0, 0, 0, 0, 0, 0)
    base = {"passed": 5, "failed": 3}
    t = {"passed": 7, "failed": 1}
    assert bon.bon_score(h, base, t, {"changed": 1, "delta_bytes": 4}, True) == (
        2, 5, 7, 0, -1, -4, 1)
    t2 = {"passed": 8, "failed": 0}
    s = bon.bon_score(h, base, t2, {}, False)
    assert s == (3, 5, 8, 1, 0, 0, 0)
    assert s > bon.bon_score(h, base, t, {}, True)


# ---- bon_run
def _run_ns(tmp_path, env, agent, **kw):
    env.setenv("GAMA_BON_APPLY", "1")
    env.setenv("GAMA_BON", "2")
    src = tmp_path / "src"
    src.mkdir(exist_ok=True)
    (src / "m.py").write_text("x")
    cleaned = []
    h = _ns(_RUN_AGENT_CORE=agent, _cwd_effective=lambda: str(src), **kw)
    h._bon_cleanup = lambda d: cleaned.append(d)
    h._bon_copy_workdir = lambda s, i: str(tmp_path / ("w%d" % i) / "v")
    for i in range(3):
        (tmp_path / ("w%d" % i) / "v").mkdir(parents=True, exist_ok=True)
        (tmp_path / ("w%d" % i) / "v" / "m.py").write_text("x")
    h.cleaned = cleaned
    return h


def test_run_gates(tmp_path, env):
    h = _run_ns(tmp_path, env, lambda *a, **k: {"ok": True})
    env.setenv("GAMA_BON_APPLY", "0")
    assert bon.bon_run(h, "fix bug in a.py") is None
    env.setenv("GAMA_BON_APPLY", "1")
    env.setenv("GAMA_BON", "1")
    assert bon.bon_run(h, "fix bug in a.py") is None
    env.setenv("GAMA_BON", "2")
    assert bon.bon_run(h, "hello") is None
    h._BON_TLS.active = True
    assert bon.bon_run(h, "fix bug in a.py") is None
    h._BON_TLS.active = False
    h._cwd_effective = lambda: "/no/dir"
    assert bon.bon_run(h, "fix bug in a.py") is None


def test_run_winner_and_cleanup(tmp_path, env):
    seen = []

    def agent(txt, sid=None, max_steps=None, model=None):
        seen.append((txt, sid, max_steps, model, getattr(h._WT_TLS, "dir", None),
                     h._BON_TLS.active))
        i = len(seen) - 1
        d = h._WT_TLS.dir
        if i == 1:  # variant 1: small edit, ok
            open(os.path.join(d, "m.py"), "w").write("xy")
        else:       # variant 0: bigger edits
            open(os.path.join(d, "m.py"), "w").write("x" * 100)
            open(os.path.join(d, "n.py"), "w").write("n")
        return {"ok": True, "say": "v%d" % i}

    h = _run_ns(tmp_path, env, agent)
    res = bon.bon_run(h, "fix bug in a.py", sid="S", max_steps=7, model="mm")
    assert res["say"] == "v1"
    assert res["bon"]["n"] == 2 and res["bon"]["chosen"] == 1
    assert [s["i"] for s in res["bon"]["scores"]] == [0, 1]
    assert [s[1] for s in seen] == ["S-bon0", "S-bon1"]
    assert all(s[2] == 7 and s[3] == "mm" and s[5] is True for s in seen)
    assert "[RADNI FOLDER:" in seen[0][0]
    assert len(h.cleaned) == 2  # loser, then winner
    assert h.cleaned[-1].endswith("w1/v")
    assert h._BON_TLS.active is False
    assert not hasattr(h._WT_TLS, "dir")


def test_run_agent_error_and_tls_restore(tmp_path, env):
    def agent(*a, **k):
        raise RuntimeError("kaboom")

    h = _run_ns(tmp_path, env, agent)
    h._WT_TLS.dir = "prev"
    res = bon.bon_run(h, "fix bug in a.py")
    assert res["ok"] is False and "error: kaboom" in res["say"]
    assert res["bon"]["n"] == 2 and res["bon"]["chosen"] == 0
    assert h._WT_TLS.dir == "prev"
    assert h._BON_TLS.active is False


def test_run_cost_cap_stops_loop(tmp_path, env):
    state = [(0.0, 0, 0)]
    calls = []

    def agent(*a, **k):
        calls.append(1)
        state[0] = (state[0][0] + 1.0, 5, 1)
        return {"ok": True}

    h = _run_ns(tmp_path, env, agent)
    h._budget_state = lambda: state[0]
    res = bon.bon_run(h, "fix bug in a.py")
    assert len(calls) == 1 and res["bon"]["n"] == 1
    assert res["bon"]["spent_usd"] == 1.0


def test_run_budget_tls_restored(tmp_path, env):
    def agent(*a, **k):
        h._BUDGET_TLS.spent_usd = 9
        return {"ok": True}

    h = _run_ns(tmp_path, env, agent)
    h._budget_state = lambda: (
        getattr(h._BUDGET_TLS, "spent_usd", 0.0), getattr(h._BUDGET_TLS, "tokens", 0),
        getattr(h._BUDGET_TLS, "calls", 0))
    h._BUDGET_TLS.precheck = "pc"
    env.setenv("GAMA_BON_MAX_COST", "100")
    bon.bon_run(h, "fix bug in a.py")
    assert h._BUDGET_TLS.spent_usd == 0.0
    assert h._BUDGET_TLS.precheck == "pc"


def test_run_with_tests_baseline(tmp_path, env):
    rt = []

    def run_tests(root, cmd, timeout):
        rt.append(cmd)
        return {"passed": 1, "failed": 1 if len(rt) == 1 else 0}

    h = _run_ns(tmp_path, env, lambda *a, **k: {"ok": True})
    h._bon_run_tests = run_tests
    res = bon.bon_run(h, "fix bug in a.py then pytest -q")
    assert rt[0] == "pytest -q" and len(rt) == 3  # baseline + 2 variants
    assert res["bon"]["scores"][0]["tests"] == {"passed": 1, "failed": 0}


# ---- harness wrappers
def test_wrappers_forward(monkeypatch):
    got = {}
    names = ("_bon_n", "_bon_max_cost", "_bon_is_coding", "_bon_cleanup",
             "_bon_tree_sig", "_bon_diff", "_bon_test_cmd", "_bon_run_tests",
             "_bon_score")
    for name in names:
        def fake(harness, *a, _n=name, **k):
            got[_n] = (harness, a, k)
            return _n
        monkeypatch.setattr(g, name + "_core", fake)
    ns = sys.modules[g.__name__]
    cases = {"_bon_n": (), "_bon_max_cost": (), "_bon_is_coding": ("t",),
             "_bon_cleanup": ("d",), "_bon_tree_sig": ("r",), "_bon_diff": ({}, "r"),
             "_bon_test_cmd": ("t",), "_bon_run_tests": ("r", "c", 3),
             "_bon_score": (None, None, {}, True)}
    for n, args in cases.items():
        assert getattr(g, n)(*args) == n
        assert got[n][0] is ns and got[n][1] == args


def test_wrapper_copy_workdir_and_run(monkeypatch):
    rec = {}
    monkeypatch.setattr(g, "_bon_copy_workdir_core",
                        lambda h, s, i, max_bytes=None: rec.setdefault("c", (s, i, max_bytes)))
    g._bon_copy_workdir("/s", 1)
    assert rec["c"] == ("/s", 1, 150 * 1024 * 1024)
    rec.clear()
    g._bon_copy_workdir("/s", 1, max_bytes=5)
    assert rec["c"] == ("/s", 1, 5)
    monkeypatch.setattr(g, "_bon_run_core",
                        lambda h, text, sid=None, max_steps=None, model=None:
                        (text, sid, max_steps, model))
    assert g._bon_run("t") == ("t", None, 30, None)
    assert g._bon_run("t", sid="s", max_steps=3, model="m") == ("t", "s", 3, "m")
