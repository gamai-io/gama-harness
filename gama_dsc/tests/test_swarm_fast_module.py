"""Offline characterization tests for gama_swarm_fast and the harness wrapper."""
import os
import re
import time
import types

import pytest

import gama_swarm_fast as sf
import gama_harness as g

ANGLES = ["a0", "a1", "a2"]


def _ns(**kw):
    calls = {"emit": [], "log": [], "run_sub": [], "plan": [], "llm": [], "swarm": []}

    def run_sub(w, timeout=90, x=None, model=None):
        calls["run_sub"].append((w, timeout, x, model))
        return {"ok": True, "out": "out-%s" % w["id"]}

    def plan_dag(goal, sys_prompt=None, timeout=None, model=None):
        calls["plan"].append((goal, sys_prompt, timeout, model))
        return None, "planfail"

    def llm_chat(msgs, timeout=60):
        calls["llm"].append(msgs)
        return {"ok": False}

    def swarm(goal, agents=4):
        calls["swarm"].append((goal, agents))
        return {"ok": True, "say": "SWARM"}

    h = types.SimpleNamespace(
        CONFIG={}, RES=None, SWARM_FAST_SYS="plan {N} workers", TURBO_ANGLES=ANGLES,
        _folda=lambda s: s, _model_main=lambda: "main-model",
        _provider_list=lambda kind: [], _re=re, _run_sub=run_sub,
        _swarm_evidence=lambda ws, rs: [], _truncate=lambda s, n: s[:n],
        emit_gama=lambda m: calls["emit"].append(m),
        fleet_summary=lambda: "", is_machine_goal=lambda goal: False,
        llm_chat=llm_chat, log=lambda m: calls["log"].append(m), os=os,
        plan_dag=plan_dag, swarm=swarm, time=time,
    )
    for k, v in kw.items():
        setattr(h, k, v)
    h.calls = calls
    return h


def test_turbo_skips_planner_and_clamps_min(monkeypatch):
    monkeypatch.delenv("GAMA_SWARM_MAX", raising=False)
    h = _ns()
    r = sf.swarm_fast(h, "turbo opisi stvar", agents=1)
    assert h.calls["plan"] == []
    assert r["fastpath"] == "swarm-turbo"
    assert r["steps"] == 2 and r["ok"] is True
    assert r["worker_model"] == "main-model"
    assert "opisi stvar" in r["plan"][0]["cmd"] and "'a0'" in r["plan"][0]["cmd"]
    assert r["timing"]["merge"] == 0.0


def test_planner_used_and_agents_clamped_max(monkeypatch):
    monkeypatch.setenv("GAMA_SWARM_MAX", "5")
    h = _ns()
    r = sf.swarm_fast(h, "analiza teksta", agents=99)
    assert len(h.calls["plan"]) == 1
    goal, sysp, timeout, model = h.calls["plan"][0]
    assert sysp == "plan 5 workers" and timeout == 25 and model is None
    assert r["fastpath"] == "swarm-fast"
    assert r["steps"] == 5  # plan_dag failure -> fallback angles padded to n
    assert [w["id"] for w in r["plan"]] == [1, 2, 3, 4, 5]
    assert "'a0'" in r["plan"][3]["cmd"]  # i % len(angles)


def test_planner_subs_filtered_and_padded(monkeypatch):
    monkeypatch.delenv("GAMA_SWARM_MAX", raising=False)
    subs = [{"id": 7, "node": "llm", "cmd": "c1"}, {"id": 8, "node": "sql", "cmd": "skip"}]
    h = _ns(plan_dag=lambda goal, **k: (subs, ""))
    r = sf.swarm_fast(h, "zadatak", agents=3)
    assert r["plan"][0] == {"id": 7, "node": "llm", "cmd": "c1", "deps": []}
    assert len(r["plan"]) == 3
    assert "Obradi aspekt 'a0'" in r["plan"][1]["cmd"]


def test_machine_goal_delegates_to_swarm_unless_business():
    h = _ns(is_machine_goal=lambda goal: True)
    r = sf.swarm_fast(h, "ping nodes", agents=3)
    assert r == {"ok": True, "say": "SWARM"}
    assert h.calls["swarm"] == [("ping nodes", 3)]
    h2 = _ns(is_machine_goal=lambda goal: True)
    r2 = sf.swarm_fast(h2, "turbo koliko kupaca", agents=2)
    assert h2.calls["swarm"] == [] and r2["fastpath"] == "swarm-turbo"


def test_worker_model_selection():
    h = _ns(CONFIG={"swarm_worker_model": "small"})
    r = sf.swarm_fast(h, "turbo x", agents=2)
    assert r["worker_model"] == "small"
    assert all(c[3] == "small" for c in h.calls["run_sub"])
    h2 = _ns(CONFIG={"swarm_worker_model": "small"})
    r2 = sf.swarm_fast(h2, "turbo gpu swarm x", agents=2)
    assert r2["worker_model"] == "main-model"
    assert all(c[3] is None for c in h2.calls["run_sub"])
    h3 = _ns(CONFIG={"swarm_worker_model": "small"})
    assert sf.swarm_fast(h3, "turbo cloud swarm x", agents=2)["worker_model"] == "main-model"


def test_local_workers_overload_guard(monkeypatch):
    monkeypatch.delenv("GAMA_FORCE_SWARM", raising=False)
    monkeypatch.delenv("GAMA_SWARM_MAX", raising=False)
    res = types.SimpleNamespace(cap_workers=lambda n: (3, {"why": ["cpu"]}))
    h = _ns(CONFIG={"swarm_worker_model": "m1"}, RES=res,
            _provider_list=lambda k: [{"model": "m1", "tier": "local"}])
    r = sf.swarm_fast(h, "turbo x", agents=8)
    assert r["steps"] == 3
    assert any("OVERLOAD_GUARD_V1" in m and "8->3" in m for m in h.calls["log"])
    monkeypatch.setenv("GAMA_FORCE_SWARM", "1")
    h2 = _ns(CONFIG={"swarm_worker_model": "m1"}, RES=res,
             _provider_list=lambda k: [{"model": "m1", "tier": "local"}])
    assert sf.swarm_fast(h2, "turbo x", agents=8)["steps"] == 8


def test_worker_errors_exceptions_and_truncation():
    def run_sub(w, timeout=90, x=None, model=None):
        if w["id"] == 1:
            raise RuntimeError("boom")
        if w["id"] == 2:
            return {"ok": False, "err": "bad"}
        return {"ok": True, "out": "Z" * 7000}

    h = _ns(_run_sub=run_sub)
    r = sf.swarm_fast(h, "turbo x", agents=3)
    assert r["ok"] is False
    assert r["results"]["1"] == {"ok": False, "err": "boom"}
    assert r["results"]["2"]["err"] == "bad"
    assert "Z" * 6000 in r["say"] and "Z" * 6001 not in r["say"]
    assert any(m.startswith("✗ radnik 1: boom") for m in h.calls["emit"])
    assert any(m.startswith("✓ radnik 3:") for m in h.calls["emit"])


def test_concat_when_llm_merge_fails_and_merge_success():
    h = _ns()
    r = sf.swarm_fast(h, "turbo x", agents=2)
    assert r["say"].count("## ") == 2 and "out-1" in r["say"] and "out-2" in r["say"]
    assert len(h.calls["llm"]) == 1  # attempted, ok False -> concat kept
    h2 = _ns(llm_chat=lambda m, timeout=60: {"ok": True, "message": {"content": " merged "}})
    assert sf.swarm_fast(h2, "turbo x", agents=2)["say"] == "merged"


def test_evidence_replaces_say_and_pdv_calc():
    h = _ns(_swarm_evidence=lambda ws, rs: ["- e1", "- e2"])
    r = sf.swarm_fast(h, "turbo pdv 17% na 100", agents=2)
    assert r["say"].startswith("**DOKAZI (alati):**\n- e1\n- e2")
    assert "PDV 17% na 100: PDV=17.00, ukupno=117.00" in r["say"]
    assert h.calls["llm"] == []


def test_evidence_extra_calc_output():
    h = _ns(_swarm_evidence=lambda ws, rs: ["- e"])
    r = sf.swarm_fast(h, "turbo izracun marz", agents=2)
    assert "**Izracun:**" in r["say"] and "out-1" in r["say"]


def test_no_evidence_when_no_success():
    h = _ns(_run_sub=lambda *a, **k: {"ok": False, "err": "x"},
            _swarm_evidence=lambda ws, rs: pytest.fail("not called"))
    r = sf.swarm_fast(h, "turbo x", agents=2)
    assert r["ok"] is False and h.calls["llm"] == []


def test_fleet_context_assigns_nodes():
    h = _ns(fleet_summary=lambda: "- n1 = host1 linux\n- n2 = host2 win")
    r = sf.swarm_fast(h, "turbo koje su flota", agents=3)
    cmds = [w["cmd"] for w in r["plan"]]
    # plan starts with auto tool node "who", then fleet-context workers
    assert cmds[0] == "who"
    assert "n1" in cmds[1] and "n2" in cmds[2]
    assert any("SWARM_CTX_V2: 3 radnika, cvorova=2" in m for m in h.calls["log"])


def test_fleet_business_goal_skips_fleet_context():
    h = _ns(fleet_summary=lambda: pytest.fail("not called"))
    sf.swarm_fast(h, "turbo flota kupac sql", agents=2)


def test_tool_nodes_prepended():
    h = _ns()
    r = sf.swarm_fast(h, "turbo koliko kupaca i gpu", agents=4)
    nodes = [w["node"] for w in r["plan"]]
    assert nodes[:2] == ["sql", "vast"] and nodes.count("llm") == 2
    assert [w["id"] for w in r["plan"]] == [1, 2, 3, 4]
    assert any("SWARM_TOOLS_V1: 2 tool + 2 llm" in m for m in h.calls["log"])


def test_goal_prefix_stripped():
    h = _ns()
    r = sf.swarm_fast(h, "fastswarm 4 agenata: turbo hello", agents=2)
    assert "turbo hello" in r["plan"][0]["cmd"]
    assert "fastswarm" not in r["plan"][0]["cmd"]


def test_wrapper_forwards_agents(monkeypatch):
    seen = {}

    def fake(harness, goal, agents=4):
        seen.update(h=harness, goal=goal, agents=agents)
        return "R"

    monkeypatch.setattr(g, "swarm_fast_core", fake)
    assert g.swarm_fast("goal", agents=7) == "R"
    assert seen == {"h": g.sys.modules[g.__name__], "goal": "goal", "agents": 7}
    g.swarm_fast("goal2")
    assert seen["agents"] == 4
