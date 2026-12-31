"""Offline characterization tests for gama_sc_p3_status and its harness wrapper."""
import os
import re
import types

import pytest

import gama_harness as g
import gama_sc_p3_status as mod


FACTS = {"model": {"tier_accuracy": "0.9", "tier_accuracy_pct": 90,
                   "ece_before": 0.12345, "ece_after": 0.01234,
                   "calib_temp": 1.07}}


def make_harness(facts=FACTS, fleet=None, vast=None, node=None, **over):
    calls = {"facts": [], "fleet": [], "vast": [], "node": []}

    def load_facts():
        calls["facts"].append(())
        if isinstance(facts, BaseException):
            raise facts
        return facts

    def pick(text):
        calls["node"].append(text)
        return node

    def get_fleet():
        calls["fleet"].append(())
        if isinstance(fleet, BaseException):
            raise fleet
        return fleet

    def get_vast(text):
        calls["vast"].append(text)
        if isinstance(vast, BaseException):
            raise vast
        return vast

    ns = dict(
        _SC_P3_RE=g._SC_P3_RE,
        _re=re,
        _sc_load_facts=load_facts,
        _sc_node_pick=pick,
        fleet_status=get_fleet,
        try_fast_vast_models=get_vast,
        os=os,
    )
    ns.update(over)
    h = types.SimpleNamespace(**ns)
    h.calls = calls
    h.logs = []
    return h


def run(text, raw=None, **kwargs):
    h = make_harness(**kwargs)
    return mod.sc_p3_status(h, text, raw=raw), h


@pytest.mark.parametrize("text", [
    "kakvo je stanje remote",
    "kakvo je stanje ČVORA remote – čvor",
    "provjeri stanje",
])
def test_trigger_regex_positive_unicode_and_provjeri(text):
    out, _ = run(text, fleet={"cvorovi": {"remote1": {"ok": True}}})
    assert out is not None


@pytest.mark.parametrize("text", [
    "zdravo svijete",
    "stanje čvora",
    "ovo je status običan zahtjev",
])
def test_trigger_regex_negative(text):
    out, h = run(text)
    assert out is None
    assert h.calls["node"] == []
    assert h.calls["fleet"] == []


def test_model_branch_loads_facts_and_formats_exact_shape():
    out, h = run("kakvo je stanje modela")
    assert out == {
        "say": "Model: tier accuracy 0.9 (90%), ECE 0.1235 -> 0.0123, kalibracija T=1.07.",
        "source": "config/FACTS.json",
    }
    assert h.calls["facts"] == [()]
    assert h.calls["fleet"] == [] and h.calls["vast"] == []


@pytest.mark.parametrize("facts", [None, [], {}, {"model": None}, {"model": []}])
def test_sc_load_facts_malformed_variants_return_none(facts):
    out, h = run("status model", facts=facts)
    assert out is None
    assert len(h.calls["facts"]) == 1


@pytest.mark.parametrize("facts", ["bad", 3])
def test_sc_load_facts_truthy_non_dict_raises_attribute_error(facts):
    with pytest.raises(AttributeError, match="get"):
        run("status model", facts=facts)


def test_sc_load_facts_exception_propagates_on_model_branch():
    with pytest.raises(RuntimeError, match="facts"):
        run("status model", facts=RuntimeError("facts"))


@pytest.mark.parametrize("fleet_key", ["cvorovi", "results", "nodes"])
def test_fleet_status_success_all_result_keys_and_node_pick(fleet_key):
    fleet = {"online": 1, "ukupno": 2,
             fleet_key: {"remote1": {"ok": True}, "server": {"ok": False}}}
    out, h = run("kakvo je stanje remote1", fleet=fleet, node="remote1")
    assert out == {
        "say": "remote: 1/2 online: remote1  |  offline: server  |  remote1: online",
        "online": 1, "total": 2, "on": ["remote1"], "off": ["server"],
        "source": "fleet_status",
    }
    assert h.calls["node"] == ["kakvo je stanje remote1"]
    assert h.calls["fleet"] == [()]


@pytest.mark.parametrize("fleet", [None, {}, [], {"cvorovi": []},
                                    {"cvorovi": {}}])
def test_fleet_status_failure_and_malformed_shapes_return_none(fleet):
    out, h = run("status remote", fleet=fleet)
    assert out is None
    assert h.calls["fleet"] == [()]


def test_fleet_status_truthy_non_dict_raises_attribute_error():
    with pytest.raises(AttributeError, match="get"):
        run("status remote", fleet="bad")


def test_fleet_status_error_is_swallowed():
    out, h = run("status remote", fleet=OSError("offline"))
    assert out is None
    assert h.calls["fleet"] == [()]


@pytest.mark.parametrize("vast", [
    {"ok": True, "say": "Vast live"},
    {"ok": True, "say": ""},
    {"ok": False, "say": "Vast failed"},
    None, {}, [], "bad",
])
def test_try_fast_vast_models_success_failure_and_result_shapes(vast):
    out, h = run("status vast gpu", vast=vast)
    if vast == {"ok": True, "say": "Vast live"}:
        assert out == {"say": "Vast live", "source": "vast_live"}
    else:
        assert out is None
    assert h.calls["vast"] == ["status vast gpu"]
    assert h.calls["fleet"] == []


def test_try_fast_vast_models_error_is_swallowed():
    out, h = run("status nodev2 gpu", vast=RuntimeError("vast"))
    assert out is None
    assert h.calls["vast"] == ["status nodev2 gpu"]


@pytest.mark.parametrize("raw, expected", [
    ("RAW", "RAW"),
    (False, "status vast gpu"),
    (None, "status vast gpu"),
])
def test_vast_raw_truthy_false_and_default_forwarding(raw, expected):
    out, h = run("status vast gpu", raw=raw, vast={"ok": True, "say": "ok"})
    assert out == {"say": "ok", "source": "vast_live"}
    assert h.calls["vast"] == [expected]


def test_system_local_and_unqualified_status_guards():
    for text in ("status local", "status system", "status ram", "status cpu", "status disk"):
        out, h = run(text, fleet={"cvorovi": {"x": {"ok": True}}})
        assert out is None
        assert h.calls["fleet"] == []


def test_wrapper_default_raw_none_and_keyword_forwarding(monkeypatch):
    seen = []

    def fake(harness, text, raw=None):
        seen.append((harness, text, raw))
        return "sentinel"

    monkeypatch.setattr(g, "_sc_p3_status_core", fake)
    import sys
    assert g._sc_p3_status("abc") == "sentinel"
    assert seen[-1] == (sys.modules[g.__name__], "abc", None)
    assert g._sc_p3_status("abc", raw="RAW") == "sentinel"
    assert seen[-1] == (sys.modules[g.__name__], "abc", "RAW")
    assert g._sc_p3_status("abc", raw=False) == "sentinel"
    assert seen[-1][1:] == ("abc", False)


def test_wrapper_runs_extracted_module_with_monkeypatched_harness(monkeypatch):
    monkeypatch.setattr(g, "_sc_load_facts", lambda: FACTS)
    monkeypatch.setattr(g, "_sc_node_pick", lambda text: None)
    monkeypatch.setattr(g, "fleet_status", lambda: {"cvorovi": {"remote1": {"ok": True}}})
    assert g._sc_p3_status("kakvo je stanje remote") == {
        "say": "remote: 1/1 online: remote1",
        "online": 1, "total": 1, "on": ["remote1"], "off": [],
        "source": "fleet_status",
    }
