"""Offline characterization tests for gama_baseline_gate_start.baseline_gate_start
and the harness wrapper g._baseline_gate_start."""
import os as _real_os
import sys
import types

import pytest

import gama_baseline_gate_start as mod
import gama_harness as g


class _Clock:
    def __init__(self, t=1000.0):
        self.t = t

    def time(self):
        return self.t


def _make_h(tmp_path, env=None, repo_py="PY"):
    logs = []
    calls = {"repo_py": []}

    def _repo_py(proj):
        calls["repo_py"].append(proj)
        if isinstance(repo_py, Exception):
            raise repo_py
        return repo_py

    class _OS:
        environ = dict(env if env is not None else {"GAMA_BASELINE_GATE": "1"})
        path = _real_os.path

    h = types.SimpleNamespace(
        _BASELINE_STATE={},
        _repo_py=_repo_py,
        log=lambda m: logs.append(m),
        os=_OS,
        time=_Clock(),
    )
    h.logs = logs
    h.calls = calls
    return h


@pytest.fixture
def fakes(monkeypatch):
    """Install fake gama_testsel / gama_swe_regress / locate_api / gama_testsel2."""
    st = {
        "cands": [{"file": "a.py"}, {"file": "b.py"}, {"file": ""}, {"file": "c.py"}, {"file": "d.py"}],
        "locate_raises": False,
        "sel": {"tier": "import", "tests": ["t1", "t2"]},
        "sel2": {"tests": []},
        "sel2_raises": False,
        "snap": {"failing": ["t2"], "ok": True, "sec": 1.5},
        "snap_raises": False,
        "calls": {},
    }

    ts = types.ModuleType("gama_testsel")

    def select(proj, cands, cap=3):
        st["calls"]["select"] = (proj, list(cands), cap)
        return st["sel"]

    ts.select = select

    ts2 = types.ModuleType("gama_testsel2")

    def select2(proj, cands, cap=3, budget_s=90):
        st["calls"]["select2"] = (proj, list(cands), cap, budget_s)
        if st["sel2_raises"]:
            raise RuntimeError("s2")
        return st["sel2"]

    ts2.select2 = select2

    rg = types.ModuleType("gama_swe_regress")

    def snapshot(proj, tests, py=None, runs=1, timeout=0):
        st["calls"]["snapshot"] = (proj, list(tests), py, runs, timeout)
        if st["snap_raises"]:
            raise RuntimeError("boom snapshot")
        return st["snap"]

    rg.snapshot = snapshot

    la = types.ModuleType("locate_api")

    def locate(proj, text):
        st["calls"]["locate"] = (proj, text)
        if st["locate_raises"]:
            raise RuntimeError("loc")
        return {"candidates": st["cands"]}

    la.locate = locate

    for n, m in (("gama_testsel", ts), ("gama_testsel2", ts2), ("gama_swe_regress", rg), ("locate_api", la)):
        monkeypatch.setitem(sys.modules, n, m)
    return st


def test_gate_off_default_returns_none(tmp_path, fakes):
    h = _make_h(tmp_path, env={})
    assert mod.baseline_gate_start(h, "txt", str(tmp_path)) is None
    assert h._BASELINE_STATE == {}
    assert "locate" not in fakes["calls"]


@pytest.mark.parametrize("v", ["0", "false", "OFF", " No ", "False"])
def test_gate_off_values(tmp_path, fakes, v):
    h = _make_h(tmp_path, env={"GAMA_BASELINE_GATE": v})
    assert mod.baseline_gate_start(h, "t", str(tmp_path)) is None
    assert "snapshot" not in fakes["calls"]


@pytest.mark.parametrize("proj", ["", None])
def test_no_proj(tmp_path, fakes, proj):
    h = _make_h(tmp_path)
    assert mod.baseline_gate_start(h, "t", proj) is None
    assert h.logs == []


def test_proj_not_dir(tmp_path, fakes):
    h = _make_h(tmp_path)
    assert mod.baseline_gate_start(h, "t", str(tmp_path / "nope")) is None
    assert h._BASELINE_STATE == {}


def test_success_defaults(tmp_path, fakes):
    h = _make_h(tmp_path)
    r = mod.baseline_gate_start(h, "issue text", str(tmp_path))
    assert r == {"repo": str(tmp_path), "tests": ["t1", "t2"], "failing": ["t2"],
                 "ok": True, "ts": 1000.0}
    assert set(r) == {"repo", "tests", "failing", "ok", "ts"}
    assert h._BASELINE_STATE[""] is r
    c = fakes["calls"]
    assert c["locate"] == (str(tmp_path), "issue text")
    # top 3 raw slice, empty file filtered => a.py, b.py
    assert c["select"] == (str(tmp_path), ["a.py", "b.py"], 3)
    assert c["snapshot"] == (str(tmp_path), ["t1", "t2"], "PY", 1, 120.0)
    assert h.calls["repo_py"] == [str(tmp_path)]
    assert "select2" not in c
    assert len(h.logs) == 1
    assert h.logs[0] == "BASELINE_GATE_V1: 2 testova, 1 crvenih prije izmjene, 1.5s tier=import"


def test_custom_sid_env_and_time(tmp_path, fakes):
    h = _make_h(tmp_path, env={"GAMA_BASELINE_GATE": "yes", "GAMA_BASELINE_TESTS": "7",
                               "GAMA_BASELINE_T": "9.5"})
    h.time.t = 42.5
    r = mod.baseline_gate_start(h, "x", str(tmp_path), sid="S1")
    assert r["ts"] == 42.5
    assert "S1" in h._BASELINE_STATE and "" not in h._BASELINE_STATE
    assert fakes["calls"]["select"][2] == 7
    assert fakes["calls"]["snapshot"][4] == 9.5


def test_empty_env_values_fallback(tmp_path, fakes):
    h = _make_h(tmp_path, env={"GAMA_BASELINE_GATE": "1", "GAMA_BASELINE_TESTS": "",
                               "GAMA_BASELINE_T": ""})
    mod.baseline_gate_start(h, "x", str(tmp_path))
    assert fakes["calls"]["select"][2] == 3
    assert fakes["calls"]["snapshot"][4] == 120.0


def test_sid_none_maps_to_empty_and_text_none(tmp_path, fakes):
    h = _make_h(tmp_path)
    mod.baseline_gate_start(h, None, str(tmp_path), sid=None)
    assert fakes["calls"]["locate"][1] == ""
    assert "" in h._BASELINE_STATE


def test_idempotent_overwrite_and_independent_sids(tmp_path, fakes):
    h = _make_h(tmp_path)
    r1 = mod.baseline_gate_start(h, "x", str(tmp_path), sid="a")
    h.time.t = 2000.0
    fakes["snap"] = {"failing": [], "ok": False, "sec": 0}
    r2 = mod.baseline_gate_start(h, "x", str(tmp_path), sid="a")
    r3 = mod.baseline_gate_start(h, "x", str(tmp_path), sid="b")
    assert r1 is not r2
    assert h._BASELINE_STATE["a"] is r2
    assert h._BASELINE_STATE["b"] is r3
    assert r2["ts"] == 2000.0 and r2["failing"] == [] and r2["ok"] is False
    assert len(h._BASELINE_STATE) == 2
    assert len(h.logs) == 3


def test_state_lists_are_copies(tmp_path, fakes):
    h = _make_h(tmp_path)
    r = mod.baseline_gate_start(h, "x", str(tmp_path))
    r["tests"].append("zzz")
    assert fakes["sel"]["tests"] == ["t1", "t2"]
    assert fakes["snap"]["failing"] == ["t2"]


def test_snapshot_missing_keys(tmp_path, fakes):
    h = _make_h(tmp_path)
    fakes["snap"] = {}
    r = mod.baseline_gate_start(h, "x", str(tmp_path))
    assert r["failing"] == [] and r["ok"] is False
    assert "0 crvenih prije izmjene, 0.0s" in h.logs[0]


def test_no_candidates_returns_none(tmp_path, fakes):
    h = _make_h(tmp_path)
    fakes["cands"] = [{"file": ""}, {}]
    assert mod.baseline_gate_start(h, "x", str(tmp_path)) is None
    assert "select" not in fakes["calls"]
    assert h._BASELINE_STATE == {}


def test_locate_raises_returns_none(tmp_path, fakes):
    h = _make_h(tmp_path)
    fakes["locate_raises"] = True
    assert mod.baseline_gate_start(h, "x", str(tmp_path)) is None
    assert h.logs == []


def test_no_tests_returns_none(tmp_path, fakes):
    h = _make_h(tmp_path)
    fakes["sel"] = {"tier": "import", "tests": []}
    assert mod.baseline_gate_start(h, "x", str(tmp_path)) is None
    assert "snapshot" not in fakes["calls"]
    assert h.calls["repo_py"] == []


def test_non_import_tier_uses_select2_when_tests(tmp_path, fakes):
    h = _make_h(tmp_path)
    fakes["sel"] = {"tier": "name", "tests": ["old"]}
    fakes["sel2"] = {"tier": "graph", "tests": ["n1"]}
    r = mod.baseline_gate_start(h, "x", str(tmp_path))
    assert r["tests"] == ["n1"]
    assert fakes["calls"]["select2"] == (str(tmp_path), ["a.py", "b.py"], 3, 90)
    assert h.logs[0].endswith("tier=graph")


def test_non_import_tier_select2_empty_keeps_first(tmp_path, fakes):
    h = _make_h(tmp_path)
    fakes["sel"] = {"tier": "name", "tests": ["old"]}
    r = mod.baseline_gate_start(h, "x", str(tmp_path))
    assert r["tests"] == ["old"]
    assert h.logs[0].endswith("tier=name")


def test_select2_raises_is_swallowed(tmp_path, fakes):
    h = _make_h(tmp_path)
    fakes["sel"] = {"tests": ["old"]}  # tier missing
    fakes["sel2_raises"] = True
    r = mod.baseline_gate_start(h, "x", str(tmp_path))
    assert r["tests"] == ["old"]
    assert h.logs[0].endswith("tier=None")


@pytest.mark.parametrize("rp", ["", None, ["/a/python", "-X"], "/venv/bin/python"])
def test_repo_py_variants_passed_through(tmp_path, fakes, rp):
    h = _make_h(tmp_path, repo_py=rp)
    r = mod.baseline_gate_start(h, "x", str(tmp_path))
    assert r is not None
    assert fakes["calls"]["snapshot"][2] == rp


def test_repo_py_raises(tmp_path, fakes):
    h = _make_h(tmp_path, repo_py=RuntimeError("nopy"))
    assert mod.baseline_gate_start(h, "x", str(tmp_path), sid="s") is None
    assert h._BASELINE_STATE == {}
    assert h.logs == ["BASELINE_GATE_V1 skip: nopy"]


def test_snapshot_raises_logs_truncated(tmp_path, fakes):
    h = _make_h(tmp_path)
    fakes["snap_raises"] = True
    assert mod.baseline_gate_start(h, "x", str(tmp_path)) is None
    assert h.logs == ["BASELINE_GATE_V1 skip: boom snapshot"]
    h2 = _make_h(tmp_path, repo_py=RuntimeError("e" * 500))
    mod.baseline_gate_start(h2, "x", str(tmp_path))
    assert h2.logs[0] == "BASELINE_GATE_V1 skip: " + "e" * 120


def test_bad_env_int_is_skipped(tmp_path, fakes):
    h = _make_h(tmp_path, env={"GAMA_BASELINE_GATE": "1", "GAMA_BASELINE_TESTS": "abc"})
    assert mod.baseline_gate_start(h, "x", str(tmp_path)) is None
    assert h.logs[0].startswith("BASELINE_GATE_V1 skip:")


# ---- harness wrapper -------------------------------------------------------

def test_wrapper_default_sid_and_forwarding(monkeypatch):
    seen = {}

    def fake(harness, text, proj, sid="x"):
        seen.update(harness=harness, text=text, proj=proj, sid=sid)
        return "R"

    monkeypatch.setattr(g, "_baseline_gate_start_core", fake)
    assert g._baseline_gate_start("t", "/p") == "R"
    assert seen["harness"] is sys.modules[g.__name__]
    assert (seen["text"], seen["proj"], seen["sid"]) == ("t", "/p", "")


def test_wrapper_keyword_sid(monkeypatch):
    seen = {}
    monkeypatch.setattr(g, "_baseline_gate_start_core",
                        lambda h, t, p, sid="": seen.update(sid=sid) or None)
    assert g._baseline_gate_start("t", "/p", sid="S9") is None
    assert seen["sid"] == "S9"


def test_wrapper_gate_off_end_to_end(monkeypatch):
    monkeypatch.delenv("GAMA_BASELINE_GATE", raising=False)
    assert g._baseline_gate_start("t", "/tmp", sid="q") is None
    assert "q" not in g._BASELINE_STATE
