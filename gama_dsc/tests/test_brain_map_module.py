"""Offline characterization tests for gama_brain_map.brain_map and its wrapper."""

import sys
import shutil
import types

import pytest

import gama_brain_map as m
import gama_harness as g


def _ns(*, providers=None, allowed=(), fast=(), names=(), manager=None):
    """The extracted module reads exactly these five harness attributes."""
    return types.SimpleNamespace(
        MCP_NAMES=names,
        PROV_ALLOWED=allowed,
        PROV_FAST=fast,
        _mcp_mgr=manager,
        _provider_list=providers or (lambda kind: []),
    )


def _which(monkeypatch, available=()):
    available = set(available)
    monkeypatch.setattr(shutil, "which", lambda name: "/bin/" + name if name in available else None)


def test_provider_pools_preserve_input_order_duplicates_and_membership(monkeypatch):
    calls = []

    def providers(kind):
        calls.append(kind)
        return [
            {"name": "slow"},
            {"name": "fast"},
            {"name": "fast"},
            {"name": "blocked"},
            {},
        ]

    _which(monkeypatch)
    out = m.brain_map(_ns(providers=providers, allowed={"slow", "fast"}, fast={"fast", "blocked"}))

    assert calls == ["llm"]
    assert out["providers_on"] == ["slow", "fast", "fast", "blocked", None]
    assert out["chat_pool"] == ["slow", "fast", "fast"]
    assert out["tool_pool"] == ["fast", "fast"]
    assert "prov_err" not in out


@pytest.mark.parametrize("bad", [None, "not-a-list", [{"name": "ok"}, "bad"]])
def test_provider_malformed_shapes_are_reported_without_losing_other_sections(monkeypatch, bad):
    _which(monkeypatch)
    out = m.brain_map(_ns(providers=lambda kind: bad, allowed={"ok"}, fast={"ok"}))

    assert out["ok"] is True
    assert "prov_err" in out
    assert len(out["prov_err"]) <= 120
    assert "endpoints" in out and "brains" in out


def test_provider_error_is_truncated_to_120_characters(monkeypatch):
    _which(monkeypatch)

    def fail(kind):
        raise RuntimeError("x" * 200)

    out = m.brain_map(_ns(providers=fail))

    assert out["prov_err"] == "x" * 120


def test_mcp_names_and_manager_status_are_counted(monkeypatch):
    class Manager:
        def __init__(self):
            self.calls = 0

        def status(self):
            self.calls += 1
            return {"stdio-a": {"state": "up"}, "stdio-b": {"state": "down"}}

    manager = Manager()
    _which(monkeypatch)
    out = m.brain_map(_ns(names=["tool-a", "tool-a", "tool-b"], manager=lambda: manager))

    assert out["mcp"] == {"remote1_tools": 3, "stdio": 2}
    assert manager.calls == 1


@pytest.mark.parametrize(
    ("manager", "expected_mcp"),
    [
        (lambda: None, {"remote1_tools": 0, "stdio": 0}),
        (lambda: (_ for _ in ()).throw(RuntimeError("status failed")), None),
    ],
)
def test_missing_or_failing_mcp_manager_is_hidden(monkeypatch, manager, expected_mcp):
    _which(monkeypatch)
    out = m.brain_map(_ns(names=(), manager=manager))

    assert out.get("mcp") == expected_mcp


def test_mcp_status_list_shape_uses_its_length(monkeypatch):
    class Manager:
        def status(self):
            return ["a", "b", "c"]

    _which(monkeypatch)
    out = m.brain_map(_ns(names=["one"], manager=lambda: Manager()))

    assert out["mcp"] == {"remote1_tools": 1, "stdio": 3}


def test_result_shapes_keys_order_and_sister_alias(monkeypatch):
    _which(monkeypatch, {"opencode", "claude", "agy", "vertex-gen"})
    out = m.brain_map(_ns(names={"mcp-tool"}, manager=lambda: None))

    assert list(out) == [
        "ok", "ver", "providers_on", "chat_pool", "tool_pool", "sisters",
        "endpoints", "motors", "local_models", "mcp", "brains",
    ]
    assert out["ok"] is True
    assert out["ver"] == "BRAIN_MAP_V1"
    assert list(out["sisters"]) == [
        "opencode", "claude", "codex", "dsh", "openhands", "gemini",
        "antigravity", "qwen", "kilo", "crush", "goose", "grok",
        "vertex-gen", "pi",
    ]
    assert out["sisters"]["opencode"] is True
    assert out["sisters"]["antigravity"] is True
    assert out["sisters"]["vertex-gen"] is True
    assert list(out["endpoints"]) == [
        "brain", "mcp_list", "mcp_call", "servers", "sister", "research", "chat",
    ]
    assert list(out["motors"]) == ["remote1", "vast", "tool_motor_uses", "env"]
    assert list(out["local_models"]) == ["vast_ollama", "remote1_ollama"]
    assert list(out["mcp"]) == ["remote1_tools", "stdio"]
    assert out["brains"]["cloud_pool"] == []
    assert list(out["brains"]) == ["cloud_pool", "motors", "local_ollama", "cli_agents", "harnesses"]
    assert list(out["brains"]["local_ollama"]) == ["vast", "remote1"]


def test_missing_required_namespace_dependency_fails_at_call_time(monkeypatch):
    _which(monkeypatch)
    namespace = types.SimpleNamespace(
        MCP_NAMES=set(), PROV_ALLOWED=(), PROV_FAST=(), _mcp_mgr=lambda: None
    )

    with pytest.raises(AttributeError):
        m.brain_map(namespace)


def test_harness_wrapper_forwards_its_module_namespace(monkeypatch):
    seen = []
    marker = {"forwarded": True}

    def fake_core(namespace):
        seen.append(namespace)
        return marker

    monkeypatch.setattr(g, "brain_map_core", fake_core)

    assert g.brain_map() is marker
    assert seen == [sys.modules[g.__name__]]
