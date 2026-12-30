# -*- coding: utf-8 -*-
"""Characterization tests for the extracted gama_health_payload module."""
import os
import threading
import types

import pytest

import gama_harness as g
import gama_health_payload as hp


def _fake(**over):
    h = types.SimpleNamespace(
        os=os,
        _health_cache_ttl=lambda: 2.0,
        _HEALTH_CACHE={},
        _health_ident=lambda: {"id": "x"},
        log=lambda *_a, **_k: None,
        _stop_age=lambda p: 5.0,
        STOP_PATH="/nonexistent/gama-stop-flag",
        _stop_ttl=lambda: 60,
        _health_mcp_probe=lambda: (2, 1, False),
        _MCPM=[None],
        _mcp_is_mgr=lambda m: False,
        _model_canonical=lambda: "canon",
        _MODEL_STATE={"actual": "", "calls": 3},
        _run_ver=lambda: "9.9.9",
        _profile=lambda: "prof",
        MODEL_ALIASES={"a": "b"},
        CONFIG={"hc_host": "h", "hc_port": 1},
        BUSY=[False],
        all_tools=lambda: [1, 2, 3, 4],
        _external_profile=lambda: False,
        TOOLS=[1, 2],
        MCP_TOOLS=[3],
        _MCP_FLEETS=[0],
        PLUGIN_TOOLS=[],
        PLUGINS=[],
        PLUGIN_SKIPPED=[],
        _budget_health=lambda: {"b": 1},
        _sc_counter_snapshot=lambda: {"sc": 1},
        _token_metrics_values=lambda: {"t": 1},
        DEAD_UNTIL={},
    )
    for k, v in over.items():
        setattr(h, k, v)
    return h


def test_wrapper_delegates_to_module():
    assert g._health_payload_core is hp.health_payload
    out = g._health_payload(auth_ok=True, full=True)
    assert out["full"] is True and out["service"] == "gama-harness"


def test_public_cache_reuse_within_ttl():
    calls = []
    h = _fake(_health_ident=lambda: (calls.append(1) or {"id": "x"}))
    a = hp.health_payload(h)
    b = hp.health_payload(h)
    assert a["ok"] is True and a["id"] == "x" and set(a) == {"ok", "id", "ts"}
    assert a == b and len(calls) == 1
    assert b is not h._HEALTH_CACHE["pub"]  # returns a copy
    h._HEALTH_CACHE["pub_ts"] = 0.0  # expired
    hp.health_payload(h)
    assert len(calls) == 2


def test_auth_fields_and_cache_reuse():
    n = []
    h = _fake(_run_ver=lambda: (n.append(1) or "9.9.9"))
    a = hp.health_payload(h, auth_ok=True)
    assert a["version"] == "9.9.9" and a["profile"] == "prof"
    assert a["model"] == "canon" and a["model_actual"] == "canon" and a["model_alias"] is False
    assert a["model_alias_map"] == {"a": "b"} and a["model_calls"] == 3
    assert a["hc"] == "h:1" and a["tools"] == 3 and a["busy"] is False
    assert a["mcp_servers"] == 2 and a["mcp_alive"] == 1 and a["mcp_probe_timed_out"] is False
    assert a["plugins"] == {"tools": 0, "plugins": 0, "skipped": 0}
    assert a["budget"] == {"b": 1} and a["shortcircuit"] == {"sc": 1} and a["tokens"] == {"t": 1}
    assert a["degraded"] == [] and a["ok"] is True and "full" not in a
    assert a["rootless"] == (os.geteuid() != 0)
    hp.health_payload(h, auth_ok=True)
    assert len(n) == 1


def test_full_bypasses_auth_cache_and_is_not_cached():
    n = []
    h = _fake(_run_ver=lambda: (n.append(1) or "v"))
    hp.health_payload(h, auth_ok=True)
    f = hp.health_payload(h, auth_ok=True, full=True)
    assert f["full"] is True and len(n) == 2
    assert "full" not in h._HEALTH_CACHE["auth"]


def test_model_alias_and_external_profile_tools():
    h = _fake(_MODEL_STATE={"actual": "other", "calls": 0}, _external_profile=lambda: True)
    o = hp.health_payload(h, auth_ok=True)
    assert o["model_alias"] is True and o["model_actual"] == "other" and o["tools"] == 4
    o2 = hp.health_payload(_fake(_MODEL_STATE=None), auth_ok=True)
    assert o2["model_actual"] == "canon" and o2["model_calls"] == 0


def test_degraded_threads_mcp_tools_dead_providers(monkeypatch):
    import time
    monkeypatch.setenv("GAMA_REQUIRE_TOOLS", "1")
    monkeypatch.setattr(threading, "active_count", lambda: 500)
    now = time.time()
    h = _fake(MCP_TOOLS=[], DEAD_UNTIL={"a": now + 100, "b": now + 100, "c": now + 100, "d": now - 5})
    o = hp.health_payload(h, auth_ok=True)
    assert o["ok"] is False
    assert o["degraded"] == ["threads=500", "mcp_tools=0", "dead_providers=3"]


def test_public_logs_when_busy(monkeypatch):
    msgs = []
    monkeypatch.setattr(threading, "active_count", lambda: 300)
    hp.health_payload(_fake(log=msgs.append))
    assert msgs and "HEALTH_BUSY_V1: threads=300" in msgs[0]


@pytest.mark.parametrize("ttl,age,flag", [(60, 5.0, True), (60, 100.0, False), (0, 100.0, True)])
def test_stop_flags(tmp_path, ttl, age, flag):
    p = tmp_path / "stop"
    p.write_text("x")
    h = _fake(STOP_PATH=str(p), _stop_ttl=lambda: ttl, _stop_age=lambda _p: age)
    o = hp.health_payload(h, auth_ok=True)
    assert o["stop"] is flag and o["stop_age_s"] == age and o["stop_ttl_s"] == ttl
    o2 = hp.health_payload(_fake(), auth_ok=True)
    assert o2["stop"] is False and o2["stop_age_s"] is None


def test_full_mcp_status_overrides_probe():
    class Mgr:
        def status(self, deep=False):
            return {"a": {"alive": True}, "b": {"alive": False}, "c": {"alive": True}}

    h = _fake(_MCPM=[Mgr()], _mcp_is_mgr=lambda m: True)
    assert hp.health_payload(h, auth_ok=True)["mcp_servers"] == 2
    o = hp.health_payload(h, auth_ok=True, full=True)
    assert o["mcp_servers"] == 3 and o["mcp_alive"] == 2


def test_monkeypatch_seams_on_real_harness(monkeypatch):
    monkeypatch.setattr(g, "_HEALTH_CACHE", {})
    monkeypatch.setattr(g, "_health_ident", lambda: {"ident": "seam"})
    monkeypatch.setattr(g, "_profile", lambda: "seam-prof")
    monkeypatch.setattr(g, "_run_ver", lambda: "0.0.seam")
    monkeypatch.setattr(g, "DEAD_UNTIL", {})
    monkeypatch.setattr(g, "_health_mcp_probe", lambda: (7, 6, True))
    pub = g._health_payload()
    assert pub["ident"] == "seam" and "version" not in pub
    assert g._HEALTH_CACHE["pub"]["ident"] == "seam"
    a = g._health_payload(auth_ok=True)
    assert a["ident"] == "seam" and a["profile"] == "seam-prof" and a["version"] == "0.0.seam"
    assert a["mcp_servers"] == 7 and a["mcp_alive"] == 6 and a["mcp_probe_timed_out"] is True
    assert g._HEALTH_CACHE["auth"]["version"] == "0.0.seam"
