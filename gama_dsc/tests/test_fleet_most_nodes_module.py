"""Offline characterization tests for gama_fleet_most_nodes.fleet_most_nodes."""
import os as _real_os
import sys
import types

import pytest

from gama_fleet_most_nodes import fleet_most_nodes

DEFAULT_F = {"nodev1": "nodev1", "nodev3": "nodev3"}


class FakeTime:
    def __init__(self, t=1000.0):
        self.t = t
        self.calls = 0

    def time(self):
        self.calls += 1
        return self.t


def empty_cache():
    return {"t": 0.0, "fleet": {}, "offline": {}, "active": {}}


def make_h(tmp_path, monkeypatch, nodes=None, fleet_mod=None, t=1000.0, cache=None, most_path=None):
    if most_path is None:
        most_path = str(tmp_path / "missing_most.py")
    monkeypatch.setenv("GAMA_MOST_PATH", most_path)
    h = types.SimpleNamespace()
    h.NODES = dict(nodev1=1, nodev2=2, nodev3=3, nodev4=4) if nodes is None else nodes
    h._MOST_SPEC_CACHE = cache if cache is not None else empty_cache()
    h._fleet_mod = fleet_mod if fleet_mod is not None else (lambda: None)
    h.os = _real_os
    h.time = FakeTime(t)
    return h


def write_most(tmp_path, text):
    p = tmp_path / "most.py"
    p.write_text(text, encoding="utf-8")
    return str(p)


def ns(**kw):
    return types.SimpleNamespace(**kw)


# ---- cache ----
def test_cache_hit_returns_copies_without_calling_fleet_mod(tmp_path, monkeypatch):
    calls = []
    cache = {"t": 990.0, "fleet": {"a": "A", "b": "B"}, "offline": {"b": "x"}, "active": {"a": "A"}}
    h = make_h(tmp_path, monkeypatch, cache=cache, fleet_mod=lambda: calls.append(1))
    f, o, a = fleet_most_nodes(h)
    assert (f, o, a) == ({"a": "A", "b": "B"}, {"b": "x"}, {"a": "A"})
    assert calls == []
    f["zz"] = 1
    assert "zz" not in cache["fleet"]
    assert h.time.calls == 1


def test_cache_expired_at_60s_boundary(tmp_path, monkeypatch):
    cache = {"t": 940.0, "fleet": {"old": "o"}, "offline": {}, "active": {"old": "o"}}
    h = make_h(tmp_path, monkeypatch, cache=cache, t=1000.0)
    f, o, a = fleet_most_nodes(h)
    assert "old" not in f  # 60 is not < 60 -> recompute
    assert cache["t"] == 1000.0


def test_cache_just_inside_ttl(tmp_path, monkeypatch):
    cache = {"t": 940.5, "fleet": {"old": "o"}, "offline": {}, "active": {"old": "o"}}
    h = make_h(tmp_path, monkeypatch, cache=cache, t=1000.0)
    assert fleet_most_nodes(h)[0] == {"old": "o"}


def test_cache_empty_active_is_miss(tmp_path, monkeypatch):
    cache = {"t": 999.0, "fleet": {"x": 1}, "offline": {}, "active": {}}
    h = make_h(tmp_path, monkeypatch, cache=cache)
    f, _, _ = fleet_most_nodes(h)
    assert "x" not in f


def test_cache_malformed_missing_key_raises(tmp_path, monkeypatch):
    h = make_h(tmp_path, monkeypatch, cache={"t": 0})
    with pytest.raises(KeyError):
        fleet_most_nodes(h)


def test_cache_malformed_hit_missing_fleet_raises(tmp_path, monkeypatch):
    h = make_h(tmp_path, monkeypatch, cache={"t": 999.0, "active": {"a": 1}})
    with pytest.raises(KeyError):
        fleet_most_nodes(h)


def test_cache_malformed_time_type_raises(tmp_path, monkeypatch):
    h = make_h(tmp_path, monkeypatch, cache={"t": "x", "fleet": {}, "offline": {}, "active": {"a": 1}})
    with pytest.raises(TypeError):
        fleet_most_nodes(h)


def test_cache_populated_then_second_call_hits(tmp_path, monkeypatch):
    n = []

    def fm():
        n.append(1)
        return ns(FLEET={"n1": {"ts": "ts1"}})

    h = make_h(tmp_path, monkeypatch, fleet_mod=fm)
    r1 = fleet_most_nodes(h)
    h.time.t = 1030.0
    r2 = fleet_most_nodes(h)
    assert r1 == r2 and len(n) == 1
    h.time.t = 1061.0
    fleet_most_nodes(h)
    assert len(n) == 2


def test_cache_stores_copies(tmp_path, monkeypatch):
    h = make_h(tmp_path, monkeypatch)
    f, o, a = fleet_most_nodes(h)
    f["q"] = 1
    o["q"] = 1
    a["q"] = 1
    c = h._MOST_SPEC_CACHE
    assert "q" not in c["fleet"] and "q" not in c["offline"] and "q" not in c["active"]


def test_time_called_once_and_used_for_cache(tmp_path, monkeypatch):
    h = make_h(tmp_path, monkeypatch, t=4242.5)
    fleet_most_nodes(h)
    assert h.time.calls == 1
    assert h._MOST_SPEC_CACHE["t"] == 4242.5


def test_time_going_backwards_still_hits(tmp_path, monkeypatch):
    cache = {"t": 2000.0, "fleet": {"a": 1}, "offline": {}, "active": {"a": 1}}
    h = make_h(tmp_path, monkeypatch, cache=cache, t=1000.0)
    assert fleet_most_nodes(h)[0] == {"a": 1}


# ---- NODES fallback ----
def test_nodes_fallback_default(tmp_path, monkeypatch):
    h = make_h(tmp_path, monkeypatch)
    f, o, a = fleet_most_nodes(h)
    assert f == DEFAULT_F
    assert o == {"nodev4": "offline"}
    assert a == f


def test_nodes_empty(tmp_path, monkeypatch):
    h = make_h(tmp_path, monkeypatch, nodes={})
    f, o, a = fleet_most_nodes(h)
    assert f == {} and a == {} and o == {"nodev4": "offline"}
    assert h._MOST_SPEC_CACHE["active"] == {}


def test_nodes_list_and_tuple(tmp_path, monkeypatch):
    h = make_h(tmp_path, monkeypatch, nodes=["a", "nodev2", "b", "nodev4"])
    assert fleet_most_nodes(h)[0] == {"a": "a", "b": "b"}
    h = make_h(tmp_path, monkeypatch, nodes=("c",))
    assert fleet_most_nodes(h)[0] == {"c": "c"}


def test_nodes_only_excluded(tmp_path, monkeypatch):
    h = make_h(tmp_path, monkeypatch, nodes={"nodev2": 1, "nodev4": 1})
    f, o, a = fleet_most_nodes(h)
    assert f == {} and a == {}


def test_nodes_mutation_visible_after_expiry(tmp_path, monkeypatch):
    h = make_h(tmp_path, monkeypatch, nodes={"a": 1})
    assert fleet_most_nodes(h)[0] == {"a": "a"}
    h.NODES["b"] = 2
    assert fleet_most_nodes(h)[0] == {"a": "a"}  # cached
    h.time.t += 100
    assert fleet_most_nodes(h)[0] == {"a": "a", "b": "b"}


def test_nodes_none_raises_when_fallback_needed(tmp_path, monkeypatch):
    h = make_h(tmp_path, monkeypatch)
    h.NODES = None
    with pytest.raises(TypeError):
        fleet_most_nodes(h)


def test_nodes_ignored_when_fleet_present(tmp_path, monkeypatch):
    h = make_h(tmp_path, monkeypatch, fleet_mod=lambda: ns(FLEET={"z": {"ts": "T"}}))
    f, o, a = fleet_most_nodes(h)
    assert f == {"z": "T"} and o == {} and a == {"z": "T"}


# ---- _fleet_mod ----
def test_fleet_mod_value_priority(tmp_path, monkeypatch):
    fl = {
        "a": {"ts": "TS", "lan": "L", "host": "H"},
        "b": {"lan": "L", "host": "H"},
        "c": {"host": "H"},
        "d": {},
        "e": {"ts": "", "lan": "", "host": ""},
    }
    h = make_h(tmp_path, monkeypatch, fleet_mod=lambda: ns(FLEET=fl))
    f, _, _ = fleet_most_nodes(h)
    assert f == {"a": "TS", "b": "L", "c": "H", "d": "d", "e": "e"}


def test_fleet_mod_offline(tmp_path, monkeypatch):
    fl = {"a": {"ts": "A", "offline": True, "offline_reason": "dead"},
          "b": {"ts": "B", "offline": 1},
          "c": {"ts": "C", "offline": False, "offline_reason": "n/a"},
          "d": {"ts": "D", "offline": True, "offline_reason": ""}}
    h = make_h(tmp_path, monkeypatch, fleet_mod=lambda: ns(FLEET=fl))
    f, o, a = fleet_most_nodes(h)
    assert o == {"a": "dead", "b": "offline", "d": "offline"}
    assert a == {"c": "C"}
    assert set(f) == {"a", "b", "c", "d"}


def test_fleet_mod_non_dict_meta_skipped(tmp_path, monkeypatch):
    fl = {"a": "str", "b": None, "c": [1], "d": {"ts": "D"}}
    h = make_h(tmp_path, monkeypatch, fleet_mod=lambda: ns(FLEET=fl))
    assert fleet_most_nodes(h)[0] == {"d": "D"}


def test_fleet_mod_all_non_dict_falls_back_to_nodes(tmp_path, monkeypatch):
    h = make_h(tmp_path, monkeypatch, fleet_mod=lambda: ns(FLEET={"a": 1}))
    assert fleet_most_nodes(h)[0] == DEFAULT_F


@pytest.mark.parametrize("ret", [None, 0, "", ns(), ns(FLEET={}), ns(FLEET=None)])
def test_fleet_mod_empty_results_fallback(tmp_path, monkeypatch, ret):
    h = make_h(tmp_path, monkeypatch, fleet_mod=lambda: ret)
    f, o, a = fleet_most_nodes(h)
    assert f == DEFAULT_F and o == {"nodev4": "offline"}


def test_fleet_mod_raises_swallowed(tmp_path, monkeypatch):
    def boom():
        raise RuntimeError("no net")

    h = make_h(tmp_path, monkeypatch, fleet_mod=boom)
    assert fleet_most_nodes(h)[0] == DEFAULT_F


def test_fleet_mod_fleet_not_mapping_swallowed(tmp_path, monkeypatch):
    h = make_h(tmp_path, monkeypatch, fleet_mod=lambda: ns(FLEET=[1, 2]))
    assert fleet_most_nodes(h)[0] == DEFAULT_F


def test_fleet_mod_partial_then_error_keeps_partial(tmp_path, monkeypatch):
    class Bad(dict):
        def items(self):
            yield "a", {"ts": "A"}
            raise RuntimeError("x")

    h = make_h(tmp_path, monkeypatch, fleet_mod=lambda: ns(FLEET=Bad(a=1)))
    assert fleet_most_nodes(h)[0] == {"a": "A"}


def test_fleet_mod_called_once_per_miss(tmp_path, monkeypatch):
    n = []
    h = make_h(tmp_path, monkeypatch, fleet_mod=lambda: n.append(1))
    fleet_most_nodes(h)
    assert n == [1]


# ---- most file ----
def test_most_file_fleet_offline(tmp_path, monkeypatch):
    p = write_most(tmp_path, 'FLEET = {"a": "ha", "b": "hb"}\nOFFLINE = {"b": "down"}\n')
    h = make_h(tmp_path, monkeypatch, most_path=p)
    f, o, a = fleet_most_nodes(h)
    assert f == {"a": "ha", "b": "hb"} and o == {"b": "down"} and a == {"a": "ha"}


def test_most_file_takes_precedence_over_fleet_mod(tmp_path, monkeypatch):
    p = write_most(tmp_path, 'FLEET = {"a": "file"}\n')
    fm = lambda: ns(FLEET={"a": {"ts": "mod"}, "b": {"ts": "B", "offline": True}})
    h = make_h(tmp_path, monkeypatch, most_path=p, fleet_mod=fm)
    f, o, a = fleet_most_nodes(h)
    assert f == {"a": "file", "b": "B"} and o == {"b": "offline"} and a == {"a": "file"}


def test_most_file_fleet_only_no_nodes_fallback(tmp_path, monkeypatch):
    p = write_most(tmp_path, 'FLEET = {"a": 1}\n')
    h = make_h(tmp_path, monkeypatch, most_path=p)
    f, o, a = fleet_most_nodes(h)
    assert f == {"a": 1} and o == {} and a == {"a": 1}


def test_most_file_offline_only_triggers_fallback(tmp_path, monkeypatch):
    p = write_most(tmp_path, 'OFFLINE = {"q": "r"}\n')
    h = make_h(tmp_path, monkeypatch, most_path=p)
    f, o, a = fleet_most_nodes(h)
    assert f == DEFAULT_F
    assert o == {"q": "r", "nodev4": "offline"}


def test_most_file_syntax_error_ignored(tmp_path, monkeypatch):
    p = write_most(tmp_path, "FLEET = {{{\n")
    h = make_h(tmp_path, monkeypatch, most_path=p)
    assert fleet_most_nodes(h)[0] == DEFAULT_F


def test_most_file_non_literal_stops_parsing(tmp_path, monkeypatch):
    p = write_most(tmp_path, 'FLEET = {"a": 1}\nOFFLINE = dict(x=1)\nFLEET = {"b": 2}\n')
    h = make_h(tmp_path, monkeypatch, most_path=p)
    f, o, a = fleet_most_nodes(h)
    assert f == {"a": 1} and o == {}


def test_most_file_none_values_and_other_assigns(tmp_path, monkeypatch):
    p = write_most(tmp_path, 'OTHER = {"x": 1}\nFLEET = None\na = b = 1\nFLEET = {"k": "v"}\n')
    h = make_h(tmp_path, monkeypatch, most_path=p)
    assert fleet_most_nodes(h)[0] == {"k": "v"}


def test_most_file_multiple_assign_merge(tmp_path, monkeypatch):
    p = write_most(tmp_path, 'FLEET = {"a": 1}\nFLEET = {"a": 2, "b": 3}\n')
    h = make_h(tmp_path, monkeypatch, most_path=p)
    assert fleet_most_nodes(h)[0] == {"a": 2, "b": 3}


def test_most_file_invalid_utf8_replaced(tmp_path, monkeypatch):
    p = tmp_path / "most.py"
    p.write_bytes(b'# \xff\xfe\nFLEET = {"a": 1}\n')
    h = make_h(tmp_path, monkeypatch, most_path=str(p))
    assert fleet_most_nodes(h)[0] == {"a": 1}


def test_most_path_is_directory_ignored(tmp_path, monkeypatch):
    h = make_h(tmp_path, monkeypatch, most_path=str(tmp_path))
    assert fleet_most_nodes(h)[0] == DEFAULT_F


def test_most_path_default_relative(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "workspace").mkdir()
    (tmp_path / "workspace" / "gama_fleet_most.py").write_text('FLEET = {"d": "dd"}\n')
    h = make_h(tmp_path, monkeypatch)
    monkeypatch.delenv("GAMA_MOST_PATH")
    assert fleet_most_nodes(h)[0] == {"d": "dd"}


def test_uses_harness_os_not_global(tmp_path, monkeypatch):
    p = write_most(tmp_path, 'FLEET = {"a": 1}\n')
    h = make_h(tmp_path, monkeypatch, most_path=p)
    h.os = ns(environ={"GAMA_MOST_PATH": "/nope"}, path=_real_os.path)
    assert fleet_most_nodes(h)[0] == DEFAULT_F


def test_broken_harness_os_swallowed_in_file_stage(tmp_path, monkeypatch):
    h = make_h(tmp_path, monkeypatch)
    h.os = ns()  # no environ -> AttributeError caught
    assert fleet_most_nodes(h)[0] == DEFAULT_F


# ---- result shapes ----
def test_result_shape_tuple_of_three_dicts(tmp_path, monkeypatch):
    r = fleet_most_nodes(make_h(tmp_path, monkeypatch))
    assert isinstance(r, tuple) and len(r) == 3 and all(isinstance(x, dict) for x in r)


def test_fresh_result_not_aliased_to_cache(tmp_path, monkeypatch):
    h = make_h(tmp_path, monkeypatch)
    f, o, a = fleet_most_nodes(h)
    assert f is not h._MOST_SPEC_CACHE["fleet"]
    assert a is not f


def test_missing_attribute_on_harness_raises(tmp_path, monkeypatch):
    h = make_h(tmp_path, monkeypatch)
    del h._fleet_mod
    with pytest.raises(AttributeError):
        fleet_most_nodes(h)


def test_offline_key_not_in_fleet_still_recorded(tmp_path, monkeypatch):
    p = write_most(tmp_path, 'FLEET = {"a": 1}\nOFFLINE = {"ghost": "g"}\n')
    h = make_h(tmp_path, monkeypatch, most_path=p)
    f, o, a = fleet_most_nodes(h)
    assert o == {"ghost": "g"} and a == {"a": 1}


# ---- wrapper ----
def test_wrapper_forwards_harness_module(monkeypatch):
    gh = pytest.importorskip("gama_harness")
    seen = []

    def fake(h):
        seen.append(h)
        return ({"a": 1}, {}, {"a": 1})

    monkeypatch.setattr(gh, "_fleet_most_nodes_core", fake)
    assert gh._fleet_most_nodes() == ({"a": 1}, {}, {"a": 1})
    assert seen == [sys.modules["gama_harness"]]


def test_wrapper_propagates_exception(monkeypatch):
    gh = pytest.importorskip("gama_harness")

    def fake(h):
        raise ValueError("x")

    monkeypatch.setattr(gh, "_fleet_most_nodes_core", fake)
    with pytest.raises(ValueError):
        gh._fleet_most_nodes()


def test_wrapper_live_with_patched_namespace(tmp_path, monkeypatch):
    gh = pytest.importorskip("gama_harness")
    monkeypatch.setenv("GAMA_MOST_PATH", str(tmp_path / "none.py"))
    monkeypatch.setattr(gh, "_MOST_SPEC_CACHE", empty_cache())
    monkeypatch.setattr(gh, "NODES", {"x": 1, "nodev2": 2})
    monkeypatch.setattr(gh, "_fleet_mod", lambda: None)
    monkeypatch.setattr(gh, "time", FakeTime(5.0))
    assert gh._fleet_most_nodes() == ({"x": "x"}, {"nodev4": "offline"}, {"x": "x"})
    assert gh._MOST_SPEC_CACHE["t"] == 5.0
