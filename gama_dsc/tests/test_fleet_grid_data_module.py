"""Offline characterization tests for gama_fleet_grid_data.fleet_grid_data and harness wrapper."""
import os
import sys
import types

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import gama_fleet_grid_data as mod  # noqa: E402


class FakeTime:
    def __init__(self, now=1000.0):
        self.now = now

    def time(self):
        return self.now


class FakeThreading:
    """Runs the target synchronously on start(); is_alive() is configurable."""

    def __init__(self, alive=False):
        self.alive = alive
        self.created = []
        outer = self

        class Thread:
            def __init__(self, target=None, daemon=None):
                self.target = target
                self.daemon = daemon
                self.joined = None
                self.started = False
                outer.created.append(self)

            def start(self):
                self.started = True
                if not outer.alive:
                    self.target()

            def join(self, timeout=None):
                self.joined = timeout

            def is_alive(self):
                return outer.alive

        self.Thread = Thread


class FakeOS:
    def __init__(self, env=None):
        self.environ = dict(env or {})


@pytest.fixture
def fv(monkeypatch):
    m = types.ModuleType("gama_fleetview")
    m.calls = []
    m.result = {"ok": True, "nodes": [], "online": 0, "total": 0}

    def grid(nodes=None):
        m.calls.append(nodes)
        if isinstance(m.result, Exception):
            raise m.result
        return m.result

    m.grid = grid
    monkeypatch.setitem(sys.modules, "gama_fleetview", m)
    return m


def make_h(env=None, alive=False, now=1000.0, cache=None):
    h = types.SimpleNamespace()
    h._FLEET_GRID_CACHE = {} if cache is None else cache
    h.os = FakeOS(env)
    h.threading = FakeThreading(alive)
    h.time = FakeTime(now)
    return h


def test_basic_shape_and_thumbs(fv):
    fv.result = {"ok": True, "online": 2, "total": "3", "nodes": [
        {"node": "a", "ok": True, "file": "a.jpg", "bytes": "12"},
        {"node": "b", "ok": True, "file": "", "bytes": 5},
        {"node": "c", "ok": False, "file": "c.jpg"},
        "junk",
        {"node": "d", "ok": True, "file": "d.jpg"},
    ]}
    h = make_h()
    out = mod.fleet_grid_data(h)
    assert out["ok"] is True
    assert out["online"] == 2 and out["total"] == 3
    assert out["nodes"] is fv.result["nodes"]
    assert out["thumbs"] == [
        {"node": "a", "ok": True, "file": "a.jpg", "bytes": 12},
        {"node": "d", "ok": True, "file": "d.jpg", "bytes": 0},
    ]
    assert set(out) == {"ok", "nodes", "online", "total", "thumbs"}
    t = h.threading.created[0]
    assert t.daemon is True and t.started and t.joined == 12.0


def test_nodes_none_cached_and_updates_ts(fv):
    h = make_h(now=500.0)
    out = mod.fleet_grid_data(h)
    assert fv.calls == [None]
    assert h._FLEET_GRID_CACHE["data"] is out
    assert h._FLEET_GRID_CACHE["ts"] == 500.0


def test_cache_hit_within_ttl(fv):
    cached = {"ok": True, "nodes": [1]}
    h = make_h(now=1005.0, cache={"data": cached, "ts": 1000.0})
    assert mod.fleet_grid_data(h) is cached
    assert fv.calls == [] and h.threading.created == []


def test_cache_expired_refetch(fv):
    cached = {"ok": True, "nodes": [1]}
    h = make_h(now=1010.0, cache={"data": cached, "ts": 1000.0})
    out = mod.fleet_grid_data(h)
    assert out is not cached
    assert fv.calls == [None]
    assert h._FLEET_GRID_CACHE["data"] is out and h._FLEET_GRID_CACHE["ts"] == 1010.0


def test_ttl_env_override(fv):
    cached = {"ok": True}
    h = make_h(env={"GAMA_FLEET_GRID_TTL": "100"}, now=1050.0, cache={"data": cached, "ts": 1000.0})
    assert mod.fleet_grid_data(h) is cached
    h = make_h(env={"GAMA_FLEET_GRID_TTL": "0.5"}, now=1001.0, cache={"data": cached, "ts": 1000.0})
    assert mod.fleet_grid_data(h) is not cached


def test_ttl_empty_env_defaults_10(fv):
    cached = {"ok": True}
    h = make_h(env={"GAMA_FLEET_GRID_TTL": ""}, now=1009.0, cache={"data": cached, "ts": 1000.0})
    assert mod.fleet_grid_data(h) is cached


def test_bad_ttl_defaults_10(fv):
    cached = {"ok": True}
    h = make_h(env={"GAMA_FLEET_GRID_TTL": "abc"}, now=1009.0, cache={"data": cached, "ts": 1000.0})
    assert mod.fleet_grid_data(h) is cached
    h = make_h(env={"GAMA_FLEET_GRID_TTL": "abc"}, now=1011.0, cache={"data": cached, "ts": 1000.0})
    assert mod.fleet_grid_data(h) is not cached


def test_cache_data_none_not_hit(fv):
    h = make_h(cache={"data": None, "ts": 1000.0})
    mod.fleet_grid_data(h)
    assert fv.calls == [None]


def test_explicit_nodes_bypass_cache_and_not_cached(fv):
    cached = {"ok": True, "nodes": ["cached"]}
    cache = {"data": cached, "ts": 1000.0}
    h = make_h(now=1001.0, cache=cache)
    out = mod.fleet_grid_data(h, nodes=["x", "y"])
    assert fv.calls == [["x", "y"]]
    assert out is not cached
    assert cache["data"] is cached and cache["ts"] == 1000.0


def test_explicit_empty_nodes_not_cacheable(fv):
    h = make_h()
    mod.fleet_grid_data(h, nodes=[])
    assert fv.calls == [[]]
    assert h._FLEET_GRID_CACHE == {}


@pytest.mark.parametrize("env,expected", [
    ({}, 12.0),
    ({"GAMA_FLEET_GRID_TIMEOUT": "5"}, 5.0),
    ({"GAMA_FLEET_GRID_TIMEOUT": "0"}, 0.1),
    ({"GAMA_FLEET_GRID_TIMEOUT": "100"}, 30.0),
    ({"GAMA_FLEET_GRID_TIMEOUT": "-3"}, 0.1),
    ({"GAMA_FLEET_GRID_TIMEOUT": "bad"}, 8.0),
])
def test_timeout_env_clamp(fv, env, expected):
    h = make_h(env=env)
    mod.fleet_grid_data(h)
    assert h.threading.created[0].joined == expected


def test_timeout_without_cache(fv):
    h = make_h(alive=True, env={"GAMA_FLEET_GRID_TIMEOUT": "2"})
    out = mod.fleet_grid_data(h)
    assert out == {"ok": False, "nodes": [], "online": 0, "total": 0, "thumbs": [],
                   "err": "grid timeout 2.0s", "stale": True, "timeout": True}
    assert fv.calls == []
    assert h._FLEET_GRID_CACHE == {}


def test_timeout_with_stale_cache_returns_copy(fv):
    cached = {"ok": True, "nodes": [1]}
    h = make_h(alive=True, now=2000.0, cache={"data": cached, "ts": 1000.0})
    out = mod.fleet_grid_data(h)
    assert out == {"ok": True, "nodes": [1], "stale": True, "timeout": True}
    assert out is not cached and "stale" not in cached
    assert h._FLEET_GRID_CACHE["ts"] == 1000.0


def test_timeout_explicit_nodes_ignores_cache(fv):
    cached = {"ok": True}
    h = make_h(alive=True, now=2000.0, cache={"data": cached, "ts": 1000.0})
    out = mod.fleet_grid_data(h, nodes=["a"])
    assert out["ok"] is False and out["err"].startswith("grid timeout")


def test_exception_without_cache(fv):
    fv.result = RuntimeError("boom " + "x" * 300)
    h = make_h()
    out = mod.fleet_grid_data(h)
    assert out["ok"] is False and out["nodes"] == [] and out["thumbs"] == []
    assert out["online"] == 0 and out["total"] == 0
    assert out["err"] == "fleetview: " + ("boom " + "x" * 300)[:160]
    assert "stale" not in out
    assert h._FLEET_GRID_CACHE == {}


def test_exception_with_stale_cache(fv):
    fv.result = ValueError("nope")
    cached = {"ok": True, "nodes": [1]}
    h = make_h(now=2000.0, cache={"data": cached, "ts": 1000.0})
    out = mod.fleet_grid_data(h)
    assert out == {"ok": True, "nodes": [1], "stale": True}
    assert "stale" not in cached


def test_exception_explicit_nodes_ignores_cache(fv):
    fv.result = ValueError("nope")
    h = make_h(now=2000.0, cache={"data": {"ok": True}, "ts": 1000.0})
    out = mod.fleet_grid_data(h, nodes=["a"])
    assert out["err"] == "fleetview: nope"


def test_import_failure_of_fleetview(monkeypatch):
    monkeypatch.setitem(sys.modules, "gama_fleetview", None)
    out = mod.fleet_grid_data(make_h())
    assert out["ok"] is False and out["err"].startswith("fleetview: ")


def test_grid_none_result_shape(fv):
    fv.result = None
    h = make_h()
    out = mod.fleet_grid_data(h)
    assert out == {"ok": False, "nodes": [], "online": 0, "total": 0, "thumbs": []}
    assert h._FLEET_GRID_CACHE["data"] is out


def test_grid_non_dict_result(fv):
    fv.result = ["x"]
    out = mod.fleet_grid_data(make_h())
    assert out == {"ok": False, "nodes": [], "online": 0, "total": 0, "thumbs": []}


def test_nodes_not_list_becomes_empty(fv):
    fv.result = {"ok": True, "nodes": "bad", "online": None, "total": None}
    out = mod.fleet_grid_data(make_h())
    assert out == {"ok": True, "nodes": [], "online": 0, "total": 0, "thumbs": []}


def test_ok_falsey_grid_still_has_thumbs(fv):
    fv.result = {"ok": False, "nodes": [{"node": "a", "ok": True, "file": "f"}], "online": 1, "total": 1}
    out = mod.fleet_grid_data(make_h())
    assert out["ok"] is False
    assert len(out["thumbs"]) == 1


def test_error_not_cached_so_next_call_refetches(fv):
    h = make_h()
    fv.result = RuntimeError("x")
    mod.fleet_grid_data(h)
    fv.result = {"ok": True, "nodes": []}
    out = mod.fleet_grid_data(h)
    assert out["ok"] is True
    assert len(fv.calls) == 2


def test_missing_dep_raises(fv):
    h = make_h()
    del h.threading
    with pytest.raises(AttributeError):
        mod.fleet_grid_data(h)


def test_wrapper_forwarding(monkeypatch):
    harness = pytest.importorskip("gama_harness")
    if getattr(harness._fleet_grid_data, "__name__", "") != "_fleet_grid_data":
        pytest.skip("external profile overrides _fleet_grid_data")
    seen = []
    monkeypatch.setattr(harness, "_fleet_grid_data_core",
                        lambda ns, nodes=None: seen.append((ns, nodes)) or "sentinel")
    assert harness._fleet_grid_data() == "sentinel"
    assert harness._fleet_grid_data(nodes=["n"]) == "sentinel"
    ns = sys.modules["gama_harness"]
    assert seen == [(ns, None), (ns, ["n"])]
