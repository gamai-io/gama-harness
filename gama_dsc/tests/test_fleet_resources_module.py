"""Offline characterization tests for gama_fleet_resources.fleet_resources and harness wrapper g.fleet_resources."""
import re
import sys
import time
import types

import gama_fleet_resources as gfr

FREE = ("              total        used        free      shared  buff/cache   available\n"
        "Mem:           7900        3100        1200         100        3600        4500\n"
        "Swap:          2047           0        2047\n")
PARSED = {"total_mb": 7900, "used_mb": 3100, "free_mb": 1200, "avail_mb": 4500}


def make_harness(nodes=("a", "b"), exec_map=None, status=None, status_exc=None, **over):
    calls = {"exec": [], "status": []}
    exec_map = exec_map if exec_map is not None else {}

    def exec_tool(name, args):
        calls["exec"].append((name, dict(args)))
        r = exec_map.get(args["host"], {"out": FREE})
        if isinstance(r, Exception):
            raise r
        if callable(r):
            return r()
        return r

    def fleet_status(timeout=8):
        calls["status"].append(timeout)
        if status_exc:
            raise status_exc
        return status if status is not None else {"online_nodes": list(nodes)}

    ns = dict(_FLEET_RAM_NODE={}, _FLEET_STATUS_CACHE={}, _re=re, exec_tool=exec_tool,
              fleet_status=fleet_status, time=time)
    ns.update(over)
    h = types.SimpleNamespace(**ns)
    h.calls = calls
    return h


def test_success_shape_and_command():
    h = make_harness()
    r = gfr.fleet_resources(h)
    assert r == {"ok": True, "count": 2, "nodes": {"a": PARSED, "b": PARSED}}
    assert h.calls["exec"][0][0] == "hc"
    assert sorted(c[1]["host"] for c in h.calls["exec"]) == ["a", "b"]
    assert all(c[1]["cmd"] == "shell free -m" and c[1]["timeout"] == 3 for c in h.calls["exec"])
    assert set(h._FLEET_RAM_NODE) == {"a", "b"}
    assert h._FLEET_RAM_NODE["a"][1] == PARSED


def test_default_timeout_forwarded_and_cached_key():
    h = make_harness()
    gfr.fleet_resources(h)
    assert h.calls["status"] == [8]
    assert 8 in h._FLEET_STATUS_CACHE
    ts, st = h._FLEET_STATUS_CACHE[8]
    assert st == {"online_nodes": ["a", "b"]}
    assert abs(time.time() - ts) < 5


def test_keyword_timeout_forwarded():
    h = make_harness()
    gfr.fleet_resources(h, timeout=4)
    assert h.calls["status"] == [4]
    assert 4 in h._FLEET_STATUS_CACHE


def test_timeout_zero_keys_as_eight():
    h = make_harness()
    gfr.fleet_resources(h, timeout=0)
    assert h.calls["status"] == [0]
    assert 8 in h._FLEET_STATUS_CACHE


def test_status_cache_hit_skips_fleet_status():
    h = make_harness()
    h._FLEET_STATUS_CACHE[8] = (time.time(), {"online_nodes": ["z"]})
    r = gfr.fleet_resources(h)
    assert h.calls["status"] == []
    assert list(r["nodes"]) == ["z"]


def test_status_cache_expired_refreshes():
    h = make_harness()
    old = time.time() - 25
    h._FLEET_STATUS_CACHE[8] = (old, {"online_nodes": ["z"]})
    r = gfr.fleet_resources(h)
    assert h.calls["status"] == [8]
    assert sorted(r["nodes"]) == ["a", "b"]
    assert h._FLEET_STATUS_CACHE[8][0] > old


def test_status_cache_per_timeout_key():
    h = make_harness()
    h._FLEET_STATUS_CACHE[8] = (time.time(), {"online_nodes": ["z"]})
    gfr.fleet_resources(h, timeout=5)
    assert h.calls["status"] == [5]


def test_fleet_status_failure():
    h = make_harness(status_exc=RuntimeError("boom"))
    r = gfr.fleet_resources(h)
    assert r == {"ok": False, "err": "fleet_status: boom"}
    assert h._FLEET_STATUS_CACHE == {}
    # first call in cache try + retry in except
    assert len(h.calls["status"]) == 2


def test_fleet_status_failure_err_truncated():
    h = make_harness(status_exc=RuntimeError("x" * 500))
    r = gfr.fleet_resources(h)
    assert r["ok"] is False
    assert r["err"] == "fleet_status: " + "x" * 120


def test_fleet_status_first_fails_retry_succeeds():
    n = {"i": 0}
    h = make_harness()

    def fs(timeout=8):
        n["i"] += 1
        if n["i"] == 1:
            raise RuntimeError("once")
        return {"online_nodes": ["a"]}
    h.fleet_status = fs
    r = gfr.fleet_resources(h)
    assert r == {"ok": True, "count": 1, "nodes": {"a": PARSED}}
    assert h._FLEET_STATUS_CACHE == {}


def test_no_online_nodes():
    for st in ({"online_nodes": []}, {}, {"online_nodes": None}):
        h = make_harness(status=st)
        assert gfr.fleet_resources(h) == {"ok": True, "count": 0, "nodes": {}}
        assert h.calls["exec"] == []


def test_ram_node_cache_hit_skips_exec():
    h = make_harness(nodes=("a", "b"))
    cached = {"total_mb": 1, "used_mb": 2, "free_mb": 3, "avail_mb": 4}
    h._FLEET_RAM_NODE["a"] = (time.time(), cached)
    r = gfr.fleet_resources(h)
    assert r["nodes"]["a"] == cached
    assert r["nodes"]["b"] == PARSED
    assert [c[1]["host"] for c in h.calls["exec"]] == ["b"]


def test_ram_node_cache_expired_reexecs():
    h = make_harness(nodes=("a",))
    h._FLEET_RAM_NODE["a"] = (time.time() - 40, {"total_mb": 1, "used_mb": 1, "free_mb": 1, "avail_mb": 1})
    r = gfr.fleet_resources(h)
    assert r["nodes"]["a"] == PARSED
    assert len(h.calls["exec"]) == 1
    assert h._FLEET_RAM_NODE["a"][1] == PARSED


def test_non_linux_output_parse_error():
    h = make_harness(nodes=("w",), exec_map={"w": {"out": "'free' is not recognized as a command"}})
    r = gfr.fleet_resources(h)
    e = r["nodes"]["w"]
    assert e["err"] == "parse/OS bez free"
    assert e["raw"].startswith("'free' is not recognized")
    assert h._FLEET_RAM_NODE["w"][1] == e


def test_raw_truncated_to_80():
    h = make_harness(nodes=("w",), exec_map={"w": {"out": "q" * 300}})
    e = gfr.fleet_resources(h)["nodes"]["w"]
    assert e["raw"] == "q" * 80


def test_offline_node_none_or_empty_result():
    for res in (None, {}, {"out": None}, {"err": "offline"}):
        h = make_harness(nodes=("o",), exec_map={"o": res})
        e = gfr.fleet_resources(h)["nodes"]["o"]
        assert e == {"err": "parse/OS bez free", "raw": ""}


def test_exec_tool_exception_not_cached():
    h = make_harness(nodes=("a", "b"), exec_map={"a": RuntimeError("conn refused")})
    r = gfr.fleet_resources(h)
    assert r["nodes"]["a"] == {"err": "conn refused"}
    assert r["nodes"]["b"] == PARSED
    assert "a" not in h._FLEET_RAM_NODE
    assert r["count"] == 2 and r["ok"] is True


def test_exec_exception_message_truncated():
    h = make_harness(nodes=("a",), exec_map={"a": RuntimeError("e" * 200)})
    assert gfr.fleet_resources(h)["nodes"]["a"] == {"err": "e" * 80}


def test_unknown_command_ssh_fallback_success(monkeypatch):
    import subprocess

    seen = {}

    def fake_run(cmd, **kw):
        seen["cmd"] = cmd
        seen["kw"] = kw
        return types.SimpleNamespace(returncode=0, stdout=FREE)
    monkeypatch.setattr(subprocess, "run", fake_run)
    h = make_harness(nodes=("n1",), exec_map={"n1": {"out": "unknown command: shell"}})
    r = gfr.fleet_resources(h)
    assert r["nodes"]["n1"] == PARSED
    assert seen["cmd"] == ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=3", "n1", "free -m"]
    assert seen["kw"]["timeout"] == 6


def test_unknown_command_in_err_triggers_ssh(monkeypatch):
    import subprocess
    monkeypatch.setattr(subprocess, "run",
                        lambda *a, **k: types.SimpleNamespace(returncode=0, stdout=FREE))
    h = make_harness(nodes=("n1",), exec_map={"n1": {"out": "", "err": "unknown command"}})
    assert gfr.fleet_resources(h)["nodes"]["n1"] == PARSED


def test_unknown_command_ssh_fails_returns_parse_err(monkeypatch):
    import subprocess

    monkeypatch.setattr(subprocess, "run",
                        lambda *a, **k: types.SimpleNamespace(returncode=255, stdout=""))
    h = make_harness(nodes=("n1",), exec_map={"n1": {"out": "unknown command"}})
    e = gfr.fleet_resources(h)["nodes"]["n1"]
    assert e["err"] == "parse/OS bez free"
    assert e["raw"] == "unknown command"


def test_ssh_fallback_exception_swallowed(monkeypatch):
    import subprocess

    def boom(*a, **k):
        raise OSError("no ssh")
    monkeypatch.setattr(subprocess, "run", boom)
    h = make_harness(nodes=("n1",), exec_map={"n1": {"out": "unknown command"}})
    assert gfr.fleet_resources(h)["nodes"]["n1"]["err"] == "parse/OS bez free"


def test_no_ssh_without_unknown_command(monkeypatch):
    import subprocess

    def boom(*a, **k):
        raise AssertionError("ssh must not run")
    monkeypatch.setattr(subprocess, "run", boom)
    h = make_harness(nodes=("n1",), exec_map={"n1": {"out": "garbage"}})
    assert gfr.fleet_resources(h)["nodes"]["n1"]["err"] == "parse/OS bez free"


def test_slow_node_times_out_without_blocking():
    h = make_harness(nodes=("fast", "slow"))
    orig = h.exec_tool

    def slow_exec(name, args):
        if args["host"] == "slow":
            time.sleep(3.5)
        return orig(name, args)
    h.exec_tool = slow_exec
    t0 = time.time()
    r = gfr.fleet_resources(h)
    assert time.time() - t0 < 3.4
    assert r["nodes"]["fast"] == PARSED
    assert r["nodes"]["slow"] == {"err": "timeout (2.5s)"}
    assert h._FLEET_RAM_NODE["slow"][1] == {"err": "timeout (2.5s)"}
    assert r["count"] == 2


def test_error_result_cached_and_reused():
    h = make_harness(nodes=("w",), exec_map={"w": {"out": "nope"}})
    gfr.fleet_resources(h)
    gfr.fleet_resources(h)
    assert len(h.calls["exec"]) == 1


# ---- harness wrapper ----

def _wrapper():
    import gama_harness as g
    return g


def test_wrapper_defaults_and_forwarding(monkeypatch):
    g = _wrapper()
    seen = {}

    def fake(harness, timeout=8):
        seen["h"] = harness
        seen["t"] = timeout
        return {"ok": True, "count": 0, "nodes": {}}
    monkeypatch.setattr(g, "fleet_resources_core", fake)
    assert g.fleet_resources() == {"ok": True, "count": 0, "nodes": {}}
    assert seen["h"] is sys.modules[g.__name__]
    assert seen["t"] == 8
    g.fleet_resources(timeout=3)
    assert seen["t"] == 3
    g.fleet_resources(5)
    assert seen["t"] == 5


def test_wrapper_end_to_end_with_patched_harness(monkeypatch):
    g = _wrapper()
    monkeypatch.setattr(g, "fleet_status", lambda timeout=8: {"online_nodes": ["x"]})
    monkeypatch.setattr(g, "exec_tool", lambda name, args: {"out": FREE})
    monkeypatch.setattr(g, "_FLEET_STATUS_CACHE", {})
    monkeypatch.setattr(g, "_FLEET_RAM_NODE", {})
    assert g.fleet_resources(timeout=2) == {"ok": True, "count": 1, "nodes": {"x": PARSED}}
