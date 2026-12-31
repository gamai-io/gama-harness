"""Offline characterization tests for gama_exec_plan.exec_plan and harness wrapper g._exec_plan."""
import json
import os
import time
import types

import pytest

import gama_exec_plan as gep
import gama_harness as g


class _SM:
    def __init__(self, raise_=False):
        self.calls = []
        self.raise_ = raise_

    def learn_from_trajectory(self, goal, traj, say):
        self.calls.append((goal, traj, say))
        if self.raise_:
            raise RuntimeError("boom")


def _sub(i, node="n1", cmd="echo", deps=()):
    return {"id": i, "node": node, "cmd": cmd, "deps": list(deps)}


def _ns(run_sub=None, external=False, sm="default", emit_raises=False, **kw):
    logs, emits, runs = [], [], []

    def _run(s, timeout, ctx):
        runs.append((s["id"], timeout, dict(ctx)))
        if run_sub:
            return run_sub(s, timeout, ctx)
        return {"ok": True, "out": "out-%s" % s["id"]}

    def _emit(m):
        if emit_raises:
            raise RuntimeError("emit")
        emits.append(m)

    ns = types.SimpleNamespace(
        SM=_SM() if sm == "default" else sm,
        _external_profile=lambda: external,
        _run_sub=_run,
        _truncate=lambda s, n=100: s if len(s) <= n else s[:n],
        emit_gama=_emit,
        json=json,
        log=lambda m: logs.append(m),
        os=os,
        time=time,
    )
    ns.logs, ns.emits, ns.runs = logs, emits, runs
    for k, v in kw.items():
        setattr(ns, k, v)
    return ns


def test_basic_success_shape():
    h = _ns()
    r = gep.exec_plan(h, "goal", [_sub(1), _sub(2)])
    assert r["ok"] is True
    assert r["steps"] == 2
    assert r["fastpath"] == "dag"
    assert set(r["results"]) == {"1", "2"}
    assert r["plan"] == [_sub(1), _sub(2)]
    assert "exec" in r["timing"]
    assert r["say"].startswith("DAG izvrsen: 2/2 podzadataka OK (workers=9).")
    assert "[OK] echo @n1 -> out-1" in r["say"]
    assert [t["tool"] for t in r["trajectory"]] == ["hc:n1", "hc:n1"] or len(r["trajectory"]) == 2
    assert all(t["ok"] and t["args"] == {"cmd": "echo"} for t in r["trajectory"])


def test_timeout_forwarded_and_default():
    h = _ns()
    gep.exec_plan(h, "g", [_sub(1)])
    assert h.runs[0][1] == 150
    h = _ns()
    gep.exec_plan(h, "g", [_sub(1)], timeout=7)
    assert h.runs[0][1] == 7


def test_deps_ordering_and_ctx():
    order = []

    def rs(s, t, ctx):
        order.append(s["id"])
        return {"ok": True, "out": "o%s" % s["id"]} if s["id"] != 2 else {"ok": False, "err": "bad"}

    h = _ns(run_sub=rs)
    subs = [_sub(3, deps=[1, 2]), _sub(1), _sub(2)]
    r = gep.exec_plan(h, "g", subs)
    assert order[-1] == 3 and set(order[:2]) == {1, 2}
    ctx3 = [c for (i, t, c) in h.runs if i == 3][0]
    assert ctx3 == {"1": "o1", "2": "bad"}
    assert r["ok"] is False
    assert "1/3" not in r["say"] and "2/3 podzadataka OK" in r["say"]
    # output lines follow subs order
    lines = r["say"].split("\n")[1:]
    assert lines[0].startswith("[OK] echo @n1") and lines[1].startswith("[OK]") and lines[2].startswith("[FAIL]")
    assert "-> None" in lines[2]


def test_unresolvable_deps_break():
    h = _ns()
    r = gep.exec_plan(h, "g", [_sub(1, deps=[99]), _sub(2)])
    assert [i for (i, _, _) in h.runs] == [2]
    assert r["ok"] is False
    assert "[FAIL] echo @n1 -> None" in r["say"]
    assert set(r["results"]) == {"2"}


def test_failure_exception_result():
    def rs(s, t, ctx):
        if s["id"] == 1:
            raise ValueError("kaboom")
        return {"ok": False, "err": "x"}

    h = _ns(run_sub=rs)
    r = gep.exec_plan(h, "g", [_sub(1), _sub(2)])
    assert r["results"]["1"] == {"ok": False, "err": "kaboom"}
    assert r["results"]["2"] == {"ok": False, "err": "x"}
    assert r["ok"] is False
    assert any(e.startswith("✗ #1 [n1]: kaboom") for e in h.emits)
    assert all(t["ok"] is False for t in r["trajectory"])


def test_timeout_result_from_sub():
    h = _ns(run_sub=lambda s, t, c: {"ok": False, "err": "timeout"})
    r = gep.exec_plan(h, "g", [_sub(1)])
    assert r["ok"] is False and r["results"]["1"]["err"] == "timeout"
    assert "[FAIL] echo @n1 -> None" in r["say"]  # summary line shows 'out' only


def test_worker_cap_env(monkeypatch):
    monkeypatch.setenv("GAMA_SWARM_MAX", "3")
    h = _ns()
    r = gep.exec_plan(h, "g", [_sub(1)], max_workers=50)
    assert "(workers=3)" in r["say"]
    monkeypatch.setenv("GAMA_SWARM_MAX", "0")
    r = gep.exec_plan(_ns(), "g", [_sub(1)], max_workers=50)
    assert "(workers=50)" in r["say"]
    monkeypatch.setenv("GAMA_SWARM_MAX", "notint")
    r = gep.exec_plan(_ns(), "g", [_sub(1)], max_workers=50)
    assert "(workers=50)" in r["say"]
    monkeypatch.delenv("GAMA_SWARM_MAX")
    r = gep.exec_plan(_ns(), "g", [_sub(1)], max_workers=100)
    assert "(workers=32)" in r["say"]
    r = gep.exec_plan(_ns(), "g", [_sub(1)], max_workers=5)
    assert "(workers=5)" in r["say"]


def test_log_and_emit_calls():
    h = _ns()
    gep.exec_plan(h, "g", [_sub(1, cmd="ls")], label="SWARM")
    assert h.logs[0] == "SWARM plan (1 podzadataka): [('n1', 'ls')]"
    assert h.emits[0] == "🕸 SWARM: 1 podzadataka"
    assert h.emits[1] == "👤 #1 [n1]: ls"
    assert h.emits[2] == "✓ #1 [n1]: out-1"


def test_emit_truncation_and_dict_out():
    long_cmd = "x" * 300
    h = _ns(run_sub=lambda s, t, c: {"ok": True, "out": {"a": "é" * 400}},
            _truncate=lambda s, n=100: s[:n])
    gep.exec_plan(h, "g", [_sub(1, cmd=long_cmd)])
    assert h.emits[1] == "👤 #1 [n1]: " + "x" * 110
    assert h.emits[2].startswith('✓ #1 [n1]: {"a": "é')
    assert len(h.emits[2]) == len("✓ #1 [n1]: ") + 130


def test_say_line_truncation_dict_and_str():
    big = {"k": "v" * 500}
    h = _ns(run_sub=lambda s, t, c: {"ok": True, "out": big} if s["id"] == 1 else {"ok": True, "out": "y" * 500})
    r = gep.exec_plan(h, "g", [_sub(1), _sub(2)])
    l1, l2 = r["say"].split("\n")[1:]
    assert l1.endswith(json.dumps(big)[:220])
    assert l2.endswith("y" * 220) and not l2.endswith("y" * 221)


def test_all_nodes_summary():
    out = {"a": {"ok": True}, "b": {"ok": False}, "c": None}
    h = _ns(run_sub=lambda s, t, c: {"ok": False, "out": out})
    r = gep.exec_plan(h, "g", [_sub(1, node="all", cmd="uptime")])
    assert "[FAIL] uptime @all -> 1/3 cvorova OK" in r["say"]


def test_verified_flags():
    def rs(s, t, c):
        if s["id"] == 1:
            return {"ok": True, "out": "a", "verified": True}
        if s["id"] == 2:
            return {"ok": True, "out": "b", "verify_windows": []}
        return {"ok": True, "out": "c"}

    r = gep.exec_plan(_ns(run_sub=rs), "g", [_sub(1), _sub(2), _sub(3)])
    l = r["say"].split("\n")[1:]
    assert "@n1 [verified] -> a" in l[0]
    assert "@n1 [NEVERIFIED] -> b" in l[1]
    assert "@n1 -> c" in l[2]


def test_external_profile_skips_learning():
    h = _ns(external=True)
    gep.exec_plan(h, "g", [_sub(1)])
    assert h.SM.calls == []


def test_internal_profile_learns():
    h = _ns(external=False)
    r = gep.exec_plan(h, "goal!", [_sub(1)])
    assert len(h.SM.calls) == 1
    goal, traj, say = h.SM.calls[0]
    assert goal == "goal!" and traj == r["trajectory"] and say == r["say"]


def test_no_sm_and_sm_error_swallowed():
    r = gep.exec_plan(_ns(sm=None), "g", [_sub(1)])
    assert r["ok"] is True
    r = gep.exec_plan(_ns(sm=_SM(raise_=True)), "g", [_sub(1)])
    assert r["ok"] is True


def test_emit_errors_swallowed():
    r = gep.exec_plan(_ns(emit_raises=True), "g", [_sub(1)])
    assert r["ok"] is True and r["steps"] == 1


def test_label_fastpath_lower():
    r = gep.exec_plan(_ns(), "g", [_sub(1)], label="SWARM")
    assert r["fastpath"] == "swarm" and r["say"].startswith("SWARM izvrsen")


def test_empty_subs():
    h = _ns()
    r = gep.exec_plan(h, "g", [])
    assert r["ok"] is True and r["steps"] == 0 and r["results"] == {}
    assert r["say"] == "DAG izvrsen: 0/0 podzadataka OK (workers=9).\n"


def test_wrapper_defaults_and_kwargs(monkeypatch):
    seen = []

    def fake(harness, goal, subs, max_workers=None, timeout=None, label=None):
        seen.append((harness, goal, subs, max_workers, timeout, label))
        return {"ok": True}

    monkeypatch.setattr(g, "_exec_plan_core", fake)
    assert g._exec_plan("G", [1]) == {"ok": True}
    assert seen[-1] == (g, "G", [1], 9, 150, "DAG")
    g._exec_plan("G", [2], max_workers=4, timeout=11, label="SWARM")
    assert seen[-1] == (g, "G", [2], 4, 11, "SWARM")
    assert g._exec_plan_core is fake


def test_wrapper_live_harness_has_deps():
    for n in ("SM", "_external_profile", "_run_sub", "_truncate", "emit_gama", "json", "log", "os", "time"):
        assert hasattr(g, n), n


def test_wrapper_end_to_end_with_patched_run_sub(monkeypatch):
    monkeypatch.setattr(g, "_run_sub", lambda s, t, c: {"ok": True, "out": "z"})
    monkeypatch.setattr(g, "emit_gama", lambda m: None)
    monkeypatch.setattr(g, "log", lambda m: None)
    monkeypatch.setattr(g, "_external_profile", lambda: True)
    r = g._exec_plan("g", [_sub(1)], max_workers=2, timeout=5, label="DAG")
    assert r["ok"] is True and r["results"]["1"]["out"] == "z"
