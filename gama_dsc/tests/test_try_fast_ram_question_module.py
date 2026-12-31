"""Offline characterization tests for gama_try_fast_ram_question.try_fast_ram_question and harness wrapper g.try_fast_ram_question."""
import re
import types

import pytest

import gama_try_fast_ram_question as m
import gama_harness as g


class _Time:
    def __init__(self, now=1000.0):
        self.now = now

    def time(self):
        return self.now


def _ns(nodes=None, fr="default", cache=None, exc=None, now=1000.0):
    logs, calls = [], []
    clock = _Time(now)
    if fr == "default":
        fr = {"nodes": nodes if nodes is not None else {}}

    def fleet_resources():
        calls.append(1)
        if exc:
            raise exc
        return fr

    ns = types.SimpleNamespace(
        _FLEET_RES_CACHE=cache if cache is not None else {"t": 0.0, "d": None},
        _re=re,
        fleet_resources=fleet_resources,
        log=lambda msg, lvl="info": logs.append((msg, lvl)),
        time=clock,
    )
    ns.logs, ns.calls, ns.clock = logs, calls, clock
    return ns


NODES = {
    "alpha": {"avail_mb": 2048, "total_mb": 8192, "used_mb": 6144},
    "beta-one": {"avail_mb": 8192, "total_mb": 16384, "used_mb": 8192},
    "gamma": {"avail_mb": 4096, "total_mb": 8192, "used_mb": 4096},
    "delta": {"avail_mb": 1024, "total_mb": 4096, "used_mb": 3072},
}
Q = "koja masina ima najvise slobodnog RAM-a"


def test_too_long_returns_none():
    ns = _ns(NODES)
    assert m.try_fast_ram_question(ns, "ram koja " + "x" * 300) is None
    assert ns.calls == []


def test_non_string_coerced():
    ns = _ns(NODES)
    assert m.try_fast_ram_question(ns, 12345) is None  # no ram pattern
    assert ns.calls == []


def test_non_string_object_with_ram_str():
    class T:
        def __str__(self):
            return Q

    r = m.try_fast_ram_question(_ns(NODES), T())
    assert r and r["ok"]


def test_memory_brain_exclusion():
    for q in ["koja ram u memoriji", "najvise ram brain", "zapamti ram koja", "koja ram znanje",
              "koja memorija nase ram", "pamcenje ram koja"]:
        ns = _ns(NODES)
        assert m.try_fast_ram_question(ns, q) is None, q
        assert ns.calls == []


def test_no_ram_pattern():
    ns = _ns(NODES)
    assert m.try_fast_ram_question(ns, "koja masina je najbrza") is None
    assert ns.calls == []


def test_no_selector_pattern():
    ns = _ns(NODES)
    assert m.try_fast_ram_question(ns, "ram je dobar") is None
    assert ns.calls == []


def test_ram_pattern_variants():
    for q in ["koja ima 16 gb", "koji je najvise zauzet", "koja memorija slobodna koja", "koliko slobodnog ram"]:
        assert m.try_fast_ram_question(_ns(NODES), q) is not None, q


def test_max_default_top3_shape():
    ns = _ns(NODES)
    r = m.try_fast_ram_question(ns, Q)
    assert r["ok"] is True and r["steps"] == 1 and r["engine"] == "fast"
    assert r["fastpath"] == "fleet_ram" and r["verified"] is True
    assert r["verify"] == {"verdict": "confirmed", "reason": "fleet_resources_live"}
    assert r["evidence_sources"] == [{"tool": "fleet_resources", "ok": True}]
    assert r["trajectory"] == [{"tool": "fleet_resources", "args": {}, "ok": True}]
    assert r["ms"] == 0
    assert [x["node"] for x in r["rows"]] == ["beta-one", "gamma", "alpha"]
    assert r["rows"][0] == {"node": "beta-one", "avail_mb": 8192, "total_mb": 16384}
    say = r["say"]
    assert say.startswith("**Najviše slobodnog RAM-a (avail) — top 3 od 4 čvorova:**")
    assert "1. **beta-one** — 8.0 GB slobodno (ukupno 16.0 GB, zauzeto 8.0 GB)" in say
    assert "3. **alpha** — 2.0 GB slobodno (ukupno 8.0 GB, zauzeto 6.0 GB)" in say
    assert "delta" not in say
    assert say.endswith("Izvor: `fleet_resources` (free -m po čvoru).")


def test_min_mode():
    r = m.try_fast_ram_question(_ns(NODES), "koja masina ima najmanje slobodnog RAM-a")
    assert [x["node"] for x in r["rows"]] == ["delta", "alpha", "gamma"]
    assert r["say"].startswith("**Najmanje slobodnog RAM-a")


def test_top_n_and_clamp():
    r = m.try_fast_ram_question(_ns(NODES), "top 2 ram")
    assert len(r["rows"]) == 2 and "top 2 od 4" in r["say"]
    r = m.try_fast_ram_question(_ns(NODES), "top 0 ram")
    assert len(r["rows"]) == 1
    nodes = {"n%d" % i: {"avail_mb": 100 + i, "total_mb": 200, "used_mb": 100} for i in range(15)}
    r = m.try_fast_ram_question(_ns(nodes), "top 99 ram")
    assert len(r["rows"]) == 10


def test_filters_missing_avail_and_nondict_with_note():
    nodes = {
        "n1": {"avail_mb": 500, "total_mb": 1000, "used_mb": 500},
        "b": {"avail_mb": 0, "total_mb": 1000},
        "c": "junk",
        "d": {"total_mb": 5},
        "e": {"avail_mb": None},
    }
    r = m.try_fast_ram_question(_ns(nodes), Q)
    assert [x["node"] for x in r["rows"]] == ["n1"]
    assert "top 1 od 5 čvorova" in r["say"]
    assert "_(podatke o RAM-u dalo 1 od 5 online čvorova;" in r["say"]


def test_single_letter_node_not_matched_in_ram_a():
    nodes = {"a": {"avail_mb": 500, "total_mb": 1000, "used_mb": 500},
             "b": {"avail_mb": 1500, "total_mb": 2000, "used_mb": 500}}
    r = m.try_fast_ram_question(_ns(nodes), "koliko RAM-a ima masina")
    assert [x["node"] for x in r["rows"]] == ["b", "a"]


def test_no_note_when_all_report():
    assert "podatke o RAM-u" not in m.try_fast_ram_question(_ns(NODES), Q)["say"]


def test_named_single_node():
    ns = _ns(NODES)
    r = m.try_fast_ram_question(ns, "koliko ram ima gamma")
    assert r["rows"] == [{"node": "gamma", "avail_mb": 4096, "total_mb": 8192}]
    assert r["trajectory"] == [{"tool": "fleet_resources", "args": {"node": "gamma"}, "ok": True}]
    assert r["say"].splitlines()[0] == "**RAM čvora (gamma):**"
    assert "- **Slobodno (avail):** 4.0 GB" in r["say"]
    assert "- **Ukupno:** 8.0 GB" in r["say"]
    assert "- **Zauzeto:** 4.0 GB" in r["say"]
    assert r["say"].endswith("Izvor: `fleet_resources` (free -m na čvoru).")


def test_named_dash_node_matches_spaced():
    r = m.try_fast_ram_question(_ns(NODES), "koliko ram ima beta one")
    assert r["rows"][0]["node"] == "beta-one"


def test_two_named_nodes_falls_back_to_ranking():
    r = m.try_fast_ram_question(_ns(NODES), "koja ram alpha ili gamma")
    assert len(r["rows"]) == 3 and "top 3" in r["say"]


def test_fleet_resources_called_and_cached():
    ns = _ns(NODES)
    m.try_fast_ram_question(ns, Q)
    assert len(ns.calls) == 1
    assert ns._FLEET_RES_CACHE["d"] == {"nodes": NODES} and ns._FLEET_RES_CACHE["t"] == 1000.0


def test_cache_hit_within_60s():
    cache = {"t": 990.0, "d": {"nodes": NODES}}
    ns = _ns(nodes={}, cache=cache, now=1000.0)
    r = m.try_fast_ram_question(ns, Q)
    assert ns.calls == [] and r["rows"][0]["node"] == "beta-one"


def test_cache_expiry():
    cache = {"t": 900.0, "d": {"nodes": {"z": {"avail_mb": 1, "total_mb": 2, "used_mb": 1}}}}
    ns = _ns(NODES, cache=cache, now=1000.0)
    r = m.try_fast_ram_question(ns, Q)
    assert len(ns.calls) == 1 and r["rows"][0]["node"] == "beta-one"
    assert cache["t"] == 1000.0


def test_cache_empty_data_refetches():
    ns = _ns(NODES, cache={"t": 999.0, "d": None})
    m.try_fast_ram_question(ns, Q)
    assert len(ns.calls) == 1


def test_cache_write_failure_ignored():
    class BadCache(dict):
        def __setitem__(self, k, v):
            raise RuntimeError("ro")

    ns = _ns(NODES, cache=BadCache(t=0.0, d=None))
    assert m.try_fast_ram_question(ns, Q)["ok"] is True
    assert ns.logs == []


def test_empty_nodes_none():
    for fr in ({"nodes": {}}, {}, None, {"nodes": None}):
        assert m.try_fast_ram_question(_ns(fr=fr), Q) is None


def test_fleet_error_dict_none():
    assert m.try_fast_ram_question(_ns(fr={"error": "boom"}), Q) is None


def test_timeout_exception_logged():
    ns = _ns(exc=TimeoutError("timed out"))
    assert m.try_fast_ram_question(ns, Q) is None
    assert ns.logs == [("RAM_QUESTION_FP_V1 greska: timed out", "warn")]


def test_exception_message_truncated():
    ns = _ns(exc=RuntimeError("x" * 500))
    assert m.try_fast_ram_question(ns, Q) is None
    assert ns.logs[0][0] == "RAM_QUESTION_FP_V1 greska: " + "x" * 120 and ns.logs[0][1] == "warn"


def test_bad_value_types_logged():
    nodes = {"a": {"avail_mb": "abc", "total_mb": 1, "used_mb": 1}}
    ns = _ns(nodes)
    assert m.try_fast_ram_question(ns, Q) is None
    assert ns.logs and ns.logs[0][1] == "warn"


def test_ms_computed_from_clock():
    ns = _ns(NODES)
    orig = ns.clock.time
    seq = iter([1000.0, 1000.0, 1000.25, 1000.25])
    ns.clock.time = lambda: next(seq, 1000.25)
    r = m.try_fast_ram_question(ns, Q)
    assert r["ms"] == 250
    ns.clock.time = orig


def test_wrapper_forwards(monkeypatch):
    if getattr(g.try_fast_ram_question, "__name__", "") != "try_fast_ram_question":
        pytest.skip("external profile overrides try_fast_ram_question")
    seen = {}

    def fake(h, text):
        seen["a"] = (h, text)
        return "sentinel"

    monkeypatch.setattr(g, "try_fast_ram_question_core", fake)
    assert g.try_fast_ram_question("hello") == "sentinel"
    assert seen["a"][1] == "hello" and seen["a"][0] is g


def test_wrapper_live_harness(monkeypatch):
    if getattr(g.try_fast_ram_question, "__name__", "") != "try_fast_ram_question":
        pytest.skip("external profile overrides try_fast_ram_question")
    cache = {"t": 0.0, "d": None}
    monkeypatch.setattr(g, "_FLEET_RES_CACHE", cache)
    monkeypatch.setattr(g, "fleet_resources", lambda: {"nodes": NODES})
    r = g.try_fast_ram_question(Q)
    assert r["rows"][0]["node"] == "beta-one"
    assert cache["d"] == {"nodes": NODES}
    assert g.try_fast_ram_question("bok") is None
