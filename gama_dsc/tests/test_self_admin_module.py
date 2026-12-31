"""Offline characterization tests for gama_self_admin.self_admin and wrapper."""
import os
import re
import types

import pytest

import gama_harness as g
import gama_self_admin as m


class _Popen:
    def __init__(self, value="active", error=None):
        self.value = value
        self.error = error

    def read(self):
        if self.error:
            raise self.error
        return self.value


class _FakeOS:
    def __init__(self, env=None, pid=4321, service="active\n", popen_error=None):
        self.environ = dict(env or {})
        self._pid = pid
        self._popen = _Popen(service, popen_error)
        self.popen_calls = []

    def getpid(self):
        return self._pid

    def popen(self, command):
        self.popen_calls.append(command)
        return self._popen


def _ns(*, owner=True, env=None, profile=None, schedule=(True, "timer"),
        env_error=None, schedule_error=None, service="active\n"):
    calls = []
    fake_os = _FakeOS(env, service=service)
    env_file = {}

    def env_file_set(key, value):
        calls.append(("env_file_set", key, value))
        if env_error:
            raise env_error
        env_file[key] = value
        return False

    def owner_token_ok():
        calls.append("owner_token_ok")
        return owner

    def get_profile():
        calls.append("profile")
        return profile if profile is not None else {"mode": "test"}

    def schedule_restart(delay):
        calls.append(("schedule", delay))
        if schedule_error:
            raise schedule_error
        return schedule

    ns = types.SimpleNamespace(
        _env_file_set=env_file_set,
        _owner_token_ok=owner_token_ok,
        _profile=get_profile,
        _re=re,
        _schedule_self_restart=schedule_restart,
        os=fake_os,
    )
    ns.calls = calls
    ns.env_file = env_file
    return ns


@pytest.mark.parametrize("args", [None, "status", {}, {"action": ""}, {"action": " STATUS "}])
def test_none_string_empty_and_status_args_return_status(args):
    ns = _ns(env={"GAMA_DISABLED_TOOLS": "one, ,two,,"}, profile={"mode": "offline"})

    assert m.self_admin(ns, args) == {
        "ok": True,
        "owner": True,
        "pid": 4321,
        "profile": {"mode": "offline"},
        "service": "active",
        "disabled_tools": ["one", "two"],
    }
    assert ns.calls == ["owner_token_ok", "profile"]
    assert ns.os.popen_calls == ["systemctl is-active gama-harness 2>/dev/null"]


def test_owner_token_failure_gates_everything():
    ns = _ns(owner=False)

    assert m.self_admin(ns, {"action": "env_set", "key": "ABC", "value": "x"}) == {
        "ok": False,
        "err": "self_admin trazi owner token (GAMA_OWNER_TOKEN)",
    }
    assert ns.calls == ["owner_token_ok"]
    assert ns.env_file == {}


@pytest.mark.parametrize("action", ["get", "set", "reload", "profile", "unknown"])
def test_unrecognized_actions_have_exact_error(action):
    ns = _ns()

    assert m.self_admin(ns, {"action": action}) == {
        "ok": False,
        "err": "Unknown action (status|restart|env_set|env_get|tool_disable|tool_enable)",
    }
    assert ns.calls == ["owner_token_ok"]


@pytest.mark.parametrize("key", ["", "ab", "A", "1ABC", "A-B", "A" * 62])
def test_env_key_validation_rejects_invalid_keys(key):
    ns = _ns()

    assert m.self_admin(ns, {"action": "env_get", "key": key}) == {
        "ok": False,
        "err": "neispravan kljuc (A-Z_0-9)",
    }
    assert ns.calls == ["owner_token_ok"]


def test_env_get_returns_value_and_masks_sensitive_keys():
    ns = _ns(env={"ABC": "value", "API_KEY": "secret"})

    assert m.self_admin(ns, {"action": "env_get", "key": "ABC"}) == {
        "ok": True, "key": "ABC", "value": "value",
    }
    assert m.self_admin(ns, {"action": "env_get", "key": "API_KEY"}) == {
        "ok": True, "key": "API_KEY", "value": "[skriveno]",
    }


def test_env_set_writes_file_and_process_environment_even_if_helper_returns_false():
    ns = _ns()

    assert m.self_admin(ns, {"action": "env_set", "key": "ABC", "value": "new"}) == {
        "ok": True,
        "key": "ABC",
        "note": "upisano u /etc/gama-harness.env; restart za trajno",
    }
    assert ns.env_file == {"ABC": "new"}
    assert ns.os.environ["ABC"] == "new"
    assert ns.calls == ["owner_token_ok", ("env_file_set", "ABC", "new")]


def test_env_set_propagates_helper_error_before_environment_mutation():
    ns = _ns(env_error=RuntimeError("disk full"))

    with pytest.raises(RuntimeError, match="disk full"):
        m.self_admin(ns, {"action": "env_set", "key": "ABC", "value": "new"})
    assert "ABC" not in ns.os.environ
    assert ns.env_file == {}


def test_tool_disable_enable_updates_deduplicated_list_and_persists():
    ns = _ns(env={"GAMA_DISABLED_TOOLS": "one,two,one"})

    assert m.self_admin(ns, {"action": "tool_disable", "name": "three"}) == {
        "ok": True, "disabled": ["one", "two", "one", "three"],
    }
    assert ns.os.environ["GAMA_DISABLED_TOOLS"] == "one,two,one,three"
    assert m.self_admin(ns, {"action": "tool_enable", "name": "one"}) == {
        "ok": True, "disabled": ["two", "three"],
    }
    assert ns.env_file["GAMA_DISABLED_TOOLS"] == "two,three"


def test_tool_actions_require_name():
    ns = _ns()

    assert m.self_admin(ns, {"action": "tool_disable"}) == {"ok": False, "err": "missing name"}
    assert m.self_admin(ns, {"action": "tool_enable", "name": "  "}) == {
        "ok": False, "err": "missing name",
    }


def test_restart_forbidden_by_measurement_flag():
    ns = _ns(env={"GAMA_NO_SELF_RESTART": "yes"})

    assert m.self_admin(ns, {"action": "restart"}) == {
        "ok": False,
        "err": "restart is forbidden while measuring (GAMA_NO_SELF_RESTART=1);"
        "config promijeni i javi korisniku da restartuje rucno",
    }
    assert ns.calls == ["owner_token_ok"]


def test_restart_schedules_and_reports_via_and_delay():
    ns = _ns(schedule=(True, "systemd"))

    assert m.self_admin(ns, {"action": "restart"}) == {
        "ok": True,
        "restart": "scheduled",
        "via": "systemd",
        "note": "servis se restartuje za ~1s",
    }
    assert ns.calls == ["owner_token_ok", ("schedule", 1.0)]


def test_restart_schedule_failure_and_exception_shapes():
    failed = _ns(schedule=(False, "not available"))
    assert m.self_admin(failed, {"action": "restart"}) == {"ok": False, "err": "not available"}

    raised = _ns(schedule_error=RuntimeError("x" * 200))
    result = m.self_admin(raised, {"action": "restart"})
    assert result == {"ok": False, "err": "x" * 160}


def test_wrapper_forwards_args_to_extracted_core(monkeypatch):
    seen = []
    expected = {"ok": True, "wrapped": True}

    def fake_core(harness, args):
        seen.append((harness, args))
        return expected

    monkeypatch.setattr(g, "_self_admin_core", fake_core)
    args = {"action": "status"}

    assert g._self_admin(args) is expected
    assert seen == [(g, args)]
