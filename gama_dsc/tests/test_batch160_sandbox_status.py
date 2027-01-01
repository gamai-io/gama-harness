"""Batch 160 (P0-3b): sandbox status summary + /health exposure. Offline/deterministic."""
import os
import shutil
import subprocess
import types
from pathlib import Path

import pytest

from gama_core.runtime import health_payload as hp
from gama_core.security import sandbox_status as ss

ROOT = Path(__file__).resolve().parents[2]
KEYS = {"engine", "available", "required", "exec_mode", "bypassed", "scope", "status", "warning"}


@pytest.fixture
def env(monkeypatch):
    for k in ("GAMA_SANDBOX_BYPASS", "GAMA_SANDBOX_EXEC", "GAMA_REQUIRE_SANDBOX"):
        monkeypatch.delenv(k, raising=False)
    return monkeypatch


def _which(mp, present):
    mp.setattr(ss.shutil, "which", lambda n, *a, **k: ("/usr/bin/" + n) if n in present else None)


def test_keys_and_harness_optional(env):
    _which(env, {"bwrap"})
    a = ss.sandbox_status()
    b = ss.sandbox_status(object())
    assert set(a) == KEYS and a == b


@pytest.mark.parametrize("present,engine", [
    ({"bwrap"}, "bwrap"), ({"srt"}, "srt"), ({"bwrap", "srt"}, "bwrap"),
])
def test_active_engines(env, present, engine):
    _which(env, present)
    r = ss.sandbox_status()
    assert r["engine"] == engine and r["available"] is True
    assert r["status"] == "active" and r["bypassed"] is False and r["warning"] == ""


@pytest.mark.parametrize("req", [False, True])
def test_unavailable_warns(env, req):
    _which(env, set())
    if req:
        env.setenv("GAMA_REQUIRE_SANDBOX", "1")
    r = ss.sandbox_status()
    assert r["engine"] is None and r["available"] is False
    assert r["status"] == "unavailable" and r["required"] is req
    assert r["warning"]


@pytest.mark.parametrize("v", ["1", "true", "on", "yes", "TRUE"])
def test_bypass_env(env, v):
    _which(env, {"bwrap"})
    env.setenv("GAMA_SANDBOX_BYPASS", v)
    r = ss.sandbox_status()
    assert r["bypassed"] is True and r["status"] == "bypassed" and r["warning"] == ""


@pytest.mark.parametrize("v", ["0", "false", "off", "no", "never", "OFF"])
@pytest.mark.parametrize("present", [{"bwrap"}, set()])
def test_exec_off_variants(env, v, present):
    _which(env, present)
    env.setenv("GAMA_SANDBOX_EXEC", v)
    r = ss.sandbox_status()
    assert r["status"] == "bypassed" and r["warning"] == ""
    assert r["exec_mode"] == v.lower()


def test_bypass_falsy_not_bypassed(env):
    _which(env, {"srt"})
    env.setenv("GAMA_SANDBOX_BYPASS", "0")
    assert ss.sandbox_status()["status"] == "active"


def test_required_flag(env):
    _which(env, {"bwrap"})
    assert ss.sandbox_status()["required"] is False
    env.setenv("GAMA_REQUIRE_SANDBOX", "1")
    r = ss.sandbox_status()
    assert r["required"] is True and r["warning"] == ""


def _fake():
    return types.SimpleNamespace(
        os=os, _health_cache_ttl=lambda: 2.0, _HEALTH_CACHE={}, _health_ident=lambda: {"id": "x"},
        log=lambda *a, **k: None, _stop_age=lambda p: 5.0, STOP_PATH="/nonexistent/gama-stop-flag",
        _stop_ttl=lambda: 60, _health_mcp_probe=lambda: (2, 1, False), _MCPM=[None],
        _mcp_is_mgr=lambda m: False, _model_canonical=lambda: "canon",
        _MODEL_STATE={"actual": "", "calls": 3}, _run_ver=lambda: "9.9.9", _profile=lambda: "prof",
        MODEL_ALIASES={}, CONFIG={"hc_host": "h", "hc_port": 1}, BUSY=[False],
        all_tools=lambda: [1], _external_profile=lambda: False, TOOLS=[1], MCP_TOOLS=[],
        _MCP_FLEETS=[0], PLUGIN_TOOLS=[], PLUGINS=[], PLUGIN_SKIPPED=[],
        _budget_health=lambda: {}, _sc_counter_snapshot=lambda: {},
        _token_metrics_values=lambda: {}, DEAD_UNTIL={},
    )


def test_health_payload_auth_has_sandbox(env):
    _which(env, {"bwrap"})
    out = hp.health_payload(_fake(), auth_ok=True)
    assert set(out["sandbox"]) == KEYS and out["sandbox"]["status"] == "active"
    full = hp.health_payload(_fake(), auth_ok=True, full=True)
    assert "sandbox" in full


def test_health_payload_public_unchanged(env):
    _which(env, {"bwrap"})
    h = _fake()
    out = hp.health_payload(h)
    assert set(out) == {"ok", "id", "ts"}
    assert set(h._HEALTH_CACHE["pub"]) == {"ok", "id", "ts"}


def test_health_payload_survives_status_failure(env):
    def boom(*a, **k):
        raise RuntimeError("x")
    env.setattr(hp, "_sandbox_status", boom)
    out = hp.health_payload(_fake(), auth_ok=True)
    assert out["sandbox"]["status"] == "unavailable" and out["sandbox"]["warning"]


def test_external_health_whitelist_includes_sandbox():
    src = (ROOT / "gama_core" / "web" / "get_impl.py").read_text(encoding="utf-8")
    i = src.index('if path == "/health":')
    seg = src[i:i + 2000]
    assert '"sandbox"' in seg and "_hk" in seg


@pytest.mark.skipif(not shutil.which("bwrap"), reason="bwrap not installed")
def test_real_bwrap_smoke():
    bw = shutil.which("bwrap")
    p = subprocess.run(
        [bw, "--ro-bind", "/", "/", "--dev", "/dev", "--proc", "/proc", "--unshare-net",
         "--", "/bin/sh", "-c", "printf bwrap_ok"],
        capture_output=True, text=True, timeout=30)
    assert p.stdout == "bwrap_ok", p.stderr
