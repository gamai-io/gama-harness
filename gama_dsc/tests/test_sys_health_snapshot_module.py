"""Offline characterization tests for gama_sys_health_snapshot.sys_health_snapshot and harness wrapper g._sys_health_snapshot."""
import shutil
import subprocess
import sys
import types

import pytest

import gama_sys_health_snapshot as shs
import gama_harness as g

GB = 1024 ** 3


class _Mgr:
    def __init__(self, st):
        self._st = st

    def status(self):
        if isinstance(self._st, Exception):
            raise self._st
        return self._st


class _FakeTime:
    def strftime(self, fmt):
        assert fmt == "%Y-%m-%d %H:%M:%S"
        return "2026-01-02 03:04:05"


def _ns(tmp_path, **kw):
    return types.SimpleNamespace(
        BUSY=kw.pop("BUSY", [0]),
        MCP_TOOLS=kw.pop("MCP_TOOLS", []),
        TOOLS=kw.pop("TOOLS", []),
        WORKDIR=kw.pop("WORKDIR", str(tmp_path)),
        _MCPM=kw.pop("_MCPM", [None]),
        _mcp_is_mgr=kw.pop("_mcp_is_mgr", lambda m: isinstance(m, _Mgr)),
        fleet_status=kw.pop("fleet_status", lambda: {}),
        time=kw.pop("time", _FakeTime()),
    )


class _Du:
    def __init__(self, total, used, free):
        self.total, self.used, self.free = total, used, free


@pytest.fixture(autouse=True)
def _iso(monkeypatch):
    """No real disk/journal/telemetry unless a test overrides."""
    calls = {"du": [], "run": []}

    def du(p):
        calls["du"].append(p)
        return _Du(100 * GB, 25 * GB, 75 * GB)

    def run(cmd, **kw):
        calls["run"].append((cmd, kw))
        return types.SimpleNamespace(stdout=b"")

    monkeypatch.setattr(shutil, "disk_usage", du)
    monkeypatch.setattr(subprocess, "run", run)
    tm = types.ModuleType("gama_telemetry")
    tm.summary = lambda since_hours=None: dict(since=since_hours, n=3)
    monkeypatch.setitem(sys.modules, "gama_telemetry", tm)
    return calls


def test_result_shape_defaults(tmp_path):
    out = shs.sys_health_snapshot(_ns(tmp_path))
    assert set(out) == set(["ts", "alati", "mcp_total", "mcp_alive", "busy", "remote_online",
                            "remote_total", "fails", "tel", "disk_total_gb", "disk_free_gb",
                            "disk_pct", "restarts_24h", "last_start"])
    assert out["ts"] == "2026-01-02 03:04:05"
    assert out["alati"] == 0 and out["busy"] == 0
    assert out["mcp_total"] == 0 and out["mcp_alive"] == 0
    assert out["remote_online"] == 0 and out["remote_total"] == 0
    assert out["fails"] == []
    assert out["last_start"] == ""
    assert out["restarts_24h"] == 0


def test_tools_and_busy_counts_live(tmp_path):
    tools, mcp, busy = [1, 2, 3], [4, 5], [7]
    ns = _ns(tmp_path, TOOLS=tools, MCP_TOOLS=mcp, BUSY=busy)
    assert shs.sys_health_snapshot(ns)["alati"] == 5
    tools.append(9)
    busy[0] = 2
    out = shs.sys_health_snapshot(ns)
    assert out["alati"] == 6 and out["busy"] == 2


def test_tools_malformed_leaves_zero(tmp_path):
    ns = _ns(tmp_path, TOOLS=None, BUSY=[5])
    out = shs.sys_health_snapshot(ns)
    assert out["alati"] == 0 and out["busy"] == 0


def test_busy_empty_keeps_alati_computed(tmp_path):
    ns = _ns(tmp_path, TOOLS=[1], MCP_TOOLS=[2], BUSY=[])
    out = shs.sys_health_snapshot(ns)
    assert out["alati"] == 2 and out["busy"] == 0


def test_mcp_status_variants(tmp_path):
    st = dict(a=dict(alive=True), b=dict(alive=False), c=None, d={}, e=dict(alive=1))
    out = shs.sys_health_snapshot(_ns(tmp_path, _MCPM=[_Mgr(st)]))
    assert out["mcp_total"] == 5 and out["mcp_alive"] == 2


def test_mcp_status_none_and_empty(tmp_path):
    for st in (None, {}):
        out = shs.sys_health_snapshot(_ns(tmp_path, _MCPM=[_Mgr(st)]))
        assert out["mcp_total"] == 0 and out["mcp_alive"] == 0


def test_mcp_not_manager_ignored(tmp_path):
    out = shs.sys_health_snapshot(_ns(tmp_path, _MCPM=["nope"]))
    assert out["mcp_total"] == 0 and out["mcp_alive"] == 0


def test_mcp_status_raises_and_bad_slot(tmp_path):
    out = shs.sys_health_snapshot(_ns(tmp_path, _MCPM=[_Mgr(RuntimeError("x"))]))
    assert out["mcp_total"] == 0 and out["mcp_alive"] == 0
    out = shs.sys_health_snapshot(_ns(tmp_path, _MCPM=[]))
    assert out["mcp_total"] == 0


def test_mcp_is_mgr_called_with_slot_value(tmp_path):
    seen = []
    mgr = _Mgr(dict(a=dict(alive=True)))
    ns = _ns(tmp_path, _MCPM=[mgr], _mcp_is_mgr=lambda m: seen.append(m) or True)
    out = shs.sys_health_snapshot(ns)
    assert seen == [mgr] and out["mcp_alive"] == 1


def test_mcp_status_malformed_value(tmp_path):
    # non-dict truthy value has no .get -> exception swallowed; total was already set
    out = shs.sys_health_snapshot(_ns(tmp_path, _MCPM=[_Mgr(dict(a=5))]))
    assert out["mcp_total"] == 1 and out["mcp_alive"] == 0


def test_fleet_status_cvorovi_with_derived_counts(tmp_path):
    fs = dict(cvorovi=dict(n1=dict(ok=True), n2=dict(ok=False), n3="bad", n4=dict(ok=1)),
              fails=("n2",))
    out = shs.sys_health_snapshot(_ns(tmp_path, fleet_status=lambda: fs))
    assert out["remote_online"] == 2 and out["remote_total"] == 4
    assert out["fails"] == ["n2"]


def test_fleet_status_explicit_online_total_win(tmp_path):
    fs = dict(online=7, ukupno=9, results=dict(a=dict(ok=True)), fails=["x", "y"])
    out = shs.sys_health_snapshot(_ns(tmp_path, fleet_status=lambda: fs))
    assert out["remote_online"] == 7 and out["remote_total"] == 9
    assert out["fails"] == ["x", "y"]


def test_fleet_status_results_and_nodes_keys(tmp_path):
    fs = dict(results=dict(a=dict(ok=True)))
    out = shs.sys_health_snapshot(_ns(tmp_path, fleet_status=lambda: fs))
    assert (out["remote_online"], out["remote_total"]) == (1, 1)
    fs = dict(nodes=dict(a={}, b=dict(ok=True)))
    out = shs.sys_health_snapshot(_ns(tmp_path, fleet_status=lambda: fs))
    assert (out["remote_online"], out["remote_total"]) == (1, 2)
    fs = dict(cvorovi=dict(a=dict(ok=True)), results=dict(a={}, b={}))
    out = shs.sys_health_snapshot(_ns(tmp_path, fleet_status=lambda: fs))
    assert out["remote_total"] == 1


def test_fleet_status_none_empty_and_errors(tmp_path):
    out = shs.sys_health_snapshot(_ns(tmp_path, fleet_status=lambda: None))
    assert (out["remote_online"], out["remote_total"], out["fails"]) == (0, 0, [])

    def boom():
        raise RuntimeError("down")
    out = shs.sys_health_snapshot(_ns(tmp_path, fleet_status=boom))
    assert (out["remote_online"], out["remote_total"], out["fails"]) == (None, None, [])


def test_fleet_status_malformed_results(tmp_path):
    fs = dict(cvorovi=[1, 2])
    out = shs.sys_health_snapshot(_ns(tmp_path, fleet_status=lambda: fs))
    assert out["remote_online"] is None and out["remote_total"] is None
    fs = dict(online=1, ukupno=2, fails=5)
    out = shs.sys_health_snapshot(_ns(tmp_path, fleet_status=lambda: fs))
    assert out["remote_online"] == 1 and out["remote_total"] == 2 and out["fails"] == []


def test_telemetry_summary_called_24h(tmp_path):
    out = shs.sys_health_snapshot(_ns(tmp_path))
    assert out["tel"] == dict(since=24, n=3)


def test_telemetry_none_and_error(tmp_path, monkeypatch):
    tm = types.ModuleType("gama_telemetry")
    tm.summary = lambda since_hours=None: None
    monkeypatch.setitem(sys.modules, "gama_telemetry", tm)
    assert shs.sys_health_snapshot(_ns(tmp_path))["tel"] == {}

    def bad(since_hours=None):
        raise ValueError("x")
    tm.summary = bad
    assert shs.sys_health_snapshot(_ns(tmp_path))["tel"] == {}


def test_disk_fields_and_workdir(tmp_path, _iso):
    out = shs.sys_health_snapshot(_ns(tmp_path))
    assert _iso["du"] == [str(tmp_path)]
    assert out["disk_total_gb"] == 100.0
    assert out["disk_free_gb"] == 75.0
    assert out["disk_pct"] == 25.0


def test_disk_rounding_and_zero_total(tmp_path, monkeypatch):
    monkeypatch.setattr(shutil, "disk_usage", lambda p: _Du(3 * GB, 1 * GB, 2 * GB))
    out = shs.sys_health_snapshot(_ns(tmp_path))
    assert out["disk_total_gb"] == 3.0 and out["disk_pct"] == 33.3
    monkeypatch.setattr(shutil, "disk_usage", lambda p: _Du(0, 0, 0))
    out = shs.sys_health_snapshot(_ns(tmp_path))
    assert out["disk_total_gb"] == 0.0 and out["disk_pct"] == 0.0


def test_disk_error_leaves_none(tmp_path, monkeypatch):
    def bad(p):
        raise OSError("nope")
    monkeypatch.setattr(shutil, "disk_usage", bad)
    out = shs.sys_health_snapshot(_ns(tmp_path))
    assert out["disk_total_gb"] is None and out["disk_free_gb"] is None and out["disk_pct"] is None


def test_restart_parsing_and_command(tmp_path, monkeypatch, _iso):
    log = (b"Jan 1 a Started gama-harness.service\n"
           b"Jan 1 b something else\n"
           b"Jan 2 c Starting gama-harness.service\n"
           b"  Jan 3 d Started gama-harness " + b"x" * 200 + b"  \n")

    def run(cmd, **kw):
        _iso["run"].append((cmd, kw))
        return types.SimpleNamespace(stdout=log)

    monkeypatch.setattr(subprocess, "run", run)
    out = shs.sys_health_snapshot(_ns(tmp_path))
    assert out["restarts_24h"] == 2
    assert out["last_start"].startswith("Jan 3 d Started gama-harness ")
    assert len(out["last_start"]) == 120
    cmd, kw = _iso["run"][0]
    assert cmd == ["journalctl", "-u", "gama-harness", "--since", "24 hours ago", "--no-pager"]
    assert kw == dict(capture_output=True, timeout=12)


def test_restart_only_starting_counts_zero(tmp_path, monkeypatch):
    monkeypatch.setattr(subprocess, "run",
                        lambda cmd, **kw: types.SimpleNamespace(stdout=b"x Starting gama-harness\n"))
    out = shs.sys_health_snapshot(_ns(tmp_path))
    assert out["restarts_24h"] == 0 and out["last_start"] == "x Starting gama-harness"


def test_restart_none_stdout_and_invalid_bytes(tmp_path, monkeypatch):
    monkeypatch.setattr(subprocess, "run", lambda cmd, **kw: types.SimpleNamespace(stdout=None))
    out = shs.sys_health_snapshot(_ns(tmp_path))
    assert out["restarts_24h"] == 0 and out["last_start"] == ""
    monkeypatch.setattr(subprocess, "run",
                        lambda cmd, **kw: types.SimpleNamespace(stdout=b"\xff Started gama-harness\n"))
    out = shs.sys_health_snapshot(_ns(tmp_path))
    assert out["restarts_24h"] == 1 and "Started gama-harness" in out["last_start"]


@pytest.mark.parametrize("exc", [FileNotFoundError("no journalctl"),
                                 subprocess.TimeoutExpired("journalctl", 12)])
def test_restart_errors_leave_none(tmp_path, monkeypatch, exc):
    def bad(cmd, **kw):
        raise exc
    monkeypatch.setattr(subprocess, "run", bad)
    out = shs.sys_health_snapshot(_ns(tmp_path))
    assert out["restarts_24h"] is None and out["last_start"] == ""


def test_independent_sections_all_failing(tmp_path, monkeypatch):
    def bad(*a, **k):
        raise RuntimeError("x")
    monkeypatch.setattr(shutil, "disk_usage", bad)
    monkeypatch.setattr(subprocess, "run", bad)
    ns = _ns(tmp_path, TOOLS=None, _MCPM=[], fleet_status=bad)
    out = shs.sys_health_snapshot(ns)
    assert out["alati"] == 0 and out["remote_online"] is None
    assert out["disk_pct"] is None and out["restarts_24h"] is None
    assert out["ts"] == "2026-01-02 03:04:05"


def test_wrapper_forwards_harness_module(monkeypatch):
    seen = []
    sentinel = dict(ok=1)

    def core(h):
        seen.append(h)
        return sentinel

    monkeypatch.setattr(g, "_sys_health_snapshot_core", core)
    assert g._sys_health_snapshot() is sentinel
    assert seen == [sys.modules[g.__name__]]


def test_wrapper_live_shape_with_stubs(monkeypatch, tmp_path):
    monkeypatch.setattr(g, "fleet_status", lambda: dict(online=1, ukupno=2, fails=["z"]))
    monkeypatch.setattr(g, "WORKDIR", str(tmp_path))
    monkeypatch.setattr(g, "time", _FakeTime())
    out = g._sys_health_snapshot()
    assert out["ts"] == "2026-01-02 03:04:05"
    assert out["remote_online"] == 1 and out["remote_total"] == 2 and out["fails"] == ["z"]
    assert out["alati"] == len(g.TOOLS) + len(g.MCP_TOOLS)
    assert out["disk_pct"] == 25.0
