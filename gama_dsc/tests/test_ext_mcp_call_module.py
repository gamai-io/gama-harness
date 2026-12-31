"""Offline characterization tests for gama_ext_mcp_call.ext_mcp_call."""

import types

import pytest

import gama_ext_mcp_call as m
import gama_harness as g


class _Clock:
    def __init__(self):
        self.now = 0.0
        self.sleeps = []

    def time(self):
        value = self.now
        self.now += 1.0
        return value

    def sleep(self, seconds):
        self.sleeps.append(seconds)
        self.now += seconds


class _OS:
    def __init__(self, env=None):
        self.environ = dict(env or {})


class _Manager:
    def __init__(self, result=None, *, servers=None, error=None, call_tool_result=None):
        self.result = result
        self.servers = servers
        self.error = error
        self.call_tool_result = call_tool_result
        self.calls = []
        self.call_tool_calls = []

    def call(self, name, args, timeout=None):
        self.calls.append((name, args, timeout))
        if self.error:
            raise self.error
        return self.result

    def call_tool(self, name, args, timeout=None):
        self.call_tool_calls.append((name, args, timeout))
        return self.call_tool_result


def _h(*, manager=None, managers=None, gate=None, env=None, clock=None,
       sentinel=None, is_mgr=None, reset_error=None):
    clock = clock or _Clock()
    resets = []
    queue = list(managers) if managers is not None else [manager]

    def get_manager():
        return queue.pop(0) if len(queue) > 1 else queue[0]

    def reset(reason):
        resets.append(reason)
        if reset_error:
            raise reset_error

    ns = types.SimpleNamespace(
        _MCPM_SENTINEL=sentinel if sentinel is not None else object(),
        _mcp_is_mgr=is_mgr or (lambda value: isinstance(value, _Manager)),
        _mcp_mgr=get_manager,
        _mcp_reset=reset,
        _profile_gate_blocked=gate or (lambda name, args: None),
        os=_OS(env),
        time=clock,
    )
    ns.resets = resets
    ns.clock = clock
    return ns


def test_profile_gate_and_non_dict_gate_arguments():
    seen = []
    h = _h(gate=lambda name, args: seen.append((name, args)) or {"ok": False, "blocked": "profile"})

    assert m.ext_mcp_call(h, "ž alat", "текст") == {
        "ok": False,
        "blocked": "profile",
    }
    assert seen == [("ž alat", {})]


@pytest.mark.parametrize("name,args,gate_args", [
    (None, None, {}),
    ("", "", {}),
    ("dict", {}, {}),
    ("unicode-č", {"ключ": "значение"}, {"ключ": "значение"}),
])
def test_name_and_args_variants_reach_call_unchanged_or_as_empty_dict(name, args, gate_args):
    manager = _Manager({"value": 1})
    seen = []
    h = _h(manager=manager, gate=lambda n, a: seen.append((n, a)))

    assert m.ext_mcp_call(h, name, args) == {"value": 1, "via": "ext_mcp"}
    assert seen == [(name, args if isinstance(args, dict) else {})]
    assert manager.calls == [(name, args or {}, 300)]


def test_missing_manager_and_sentinel_fail_closed():
    h = _h(manager=None)
    assert m.ext_mcp_call(h, "tool", {}) == {
        "ok": False,
        "err": "External MCP manager is not ready",
    }

    sentinel = object()
    h = _h(manager=sentinel, sentinel=sentinel, is_mgr=lambda value: False)
    assert m.ext_mcp_call(h, "tool", {})["err"] == "External MCP manager is not ready"


def test_empty_manager_waits_then_rebuilds_and_calls_new_manager():
    old = _Manager(servers=[])
    new = _Manager(None, servers=["server-1"])
    h = _h(manager=old, managers=[old, new], env={"GAMA_MCP_EMPTY_WAIT": "2"})

    assert m.ext_mcp_call(h, "tool", {"x": 1}) == {
        "ok": True,
        "result": None,
        "via": "ext_mcp",
    }
    assert h.resets == ["empty-rebuild"]
    assert old.calls == []
    assert new.calls == [("tool", {"x": 1}, 300)]
    assert h.clock.sleeps and h.clock.sleeps[0] == 0.25


def test_stopped_empty_manager_rebuilds_without_waiting():
    old = _Manager(servers=[])
    old._stopped = True
    new = _Manager({"ok": True}, servers=["s"])
    h = _h(manager=old, managers=[old, new], env={"GAMA_MCP_EMPTY_WAIT": "20"})

    assert m.ext_mcp_call(h, "x", {}) == {"ok": True, "via": "ext_mcp"}
    assert h.resets == ["empty-rebuild"]
    assert h.clock.sleeps == []


def test_empty_rebuild_reset_error_is_wrapped():
    h = _h(manager=_Manager(servers=[]), reset_error=RuntimeError("reset broke"))
    assert m.ext_mcp_call(h, "x", {}) == {
        "ok": False,
        "err": "ext MCP: reset broke",
    }


@pytest.mark.parametrize("result,expected", [
    ({"ok": True, "result": {"n": 1}}, {"ok": True, "result": {"n": 1}, "via": "ext_mcp"}),
    ({"ok": False, "err": "nope"}, {"ok": False, "err": "nope", "via": "ext_mcp"}),
    (None, {"ok": True, "result": None, "via": "ext_mcp"}),
    ([1, "č"], {"ok": True, "result": [1, "č"], "via": "ext_mcp"}),
])
def test_call_result_shapes(result, expected):
    manager = _Manager(result)
    h = _h(manager=manager)
    assert m.ext_mcp_call(h, "tool", {}) == expected


def test_call_tool_is_not_used_when_call_is_available():
    manager = _Manager("call-result", call_tool_result="tool-result")
    h = _h(manager=manager)

    assert m.ext_mcp_call(h, "tool", {})["result"] == "call-result"
    assert manager.calls and manager.call_tool_calls == []


def test_unknown_tool_resets_and_retries_once():
    first = _Manager({"ok": False, "err": "nepoznat MCP alat: x"}, servers=["s"])
    second = _Manager({"ok": True, "result": "recovered"}, servers=["s"])
    h = _h(managers=[first, second])

    assert m.ext_mcp_call(h, "x", {"a": 1}) == {
        "ok": True,
        "result": "recovered",
        "via": "ext_mcp",
    }
    assert h.resets == ["unknown-tool-reinit"]
    assert first.calls == [("x", {"a": 1}, 300)]
    assert second.calls == [("x", {"a": 1}, 300)]


def test_unknown_tool_reset_or_second_manager_errors_are_swallowed():
    first = _Manager({"ok": False, "err": "nepoznat MCP alat"}, servers=["s"])
    h = _h(manager=first, reset_error=RuntimeError("cannot reset"))
    assert m.ext_mcp_call(h, "x", {}) == {
        "ok": False,
        "err": "nepoznat MCP alat",
        "via": "ext_mcp",
    }


def test_timeout_environment_and_empty_timeout_fallback():
    manager = _Manager("ok")
    h = _h(manager=manager, env={"GAMA_MCP_TIMEOUT": "7"})
    assert m.ext_mcp_call(h, "x", {})["result"] == "ok"
    assert manager.calls[-1][2] == 7

    manager2 = _Manager("ok")
    h2 = _h(manager=manager2, env={"GAMA_MCP_TIMEOUT": ""})
    m.ext_mcp_call(h2, "x", {})
    assert manager2.calls[-1][2] == 180


def test_manager_call_error_is_truncated_and_normalized():
    manager = _Manager(error=RuntimeError("é" * 300))
    h = _h(manager=manager)
    result = m.ext_mcp_call(h, "x", {})
    assert result == {"ok": False, "err": "ext MCP: " + ("é" * 300)[:160]}


def test_invalid_timeout_is_outer_error():
    h = _h(manager=_Manager("ok"), env={"GAMA_MCP_TIMEOUT": "not-an-int"})
    assert m.ext_mcp_call(h, "x", {}) == {
        "ok": False,
        "err": "ext MCP: invalid literal for int() with base 10: 'not-an-int'",
    }


def test_harness_wrapper_forwards_to_extracted_core(monkeypatch):
    seen = []
    monkeypatch.setattr(
        g,
        "_ext_mcp_call_core",
        lambda harness, name, args: seen.append((harness, name, args)) or "wrapped",
    )

    assert g._ext_mcp_call("n", {"a": 1}) == "wrapped"
    assert seen == [(g, "n", {"a": 1})]
