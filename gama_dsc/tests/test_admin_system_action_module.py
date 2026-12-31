"""Offline characterization tests for gama_admin_system_action and its wrapper."""
import types

import pytest

import gama_admin_system_action as m
import gama_harness as g


class _Completed:
    def __init__(self, returncode=0, stdout="", stderr=""):
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr


class _Subprocess:
    def __init__(self, results=None, error=None):
        self.results = list(results or [])
        self.error = error
        self.calls = []

    def run(self, *args, **kwargs):
        self.calls.append((args, kwargs))
        if self.error:
            raise self.error
        if not self.results:
            raise AssertionError("unexpected subprocess.run call")
        result = self.results.pop(0)
        if isinstance(result, BaseException):
            raise result
        return result


class _OS:
    def __init__(self, env=None):
        self.environ = dict(env or {})


def _ns(*, owner=True, owner_error=None, env=None, schedule=(True, "timer"),
        schedule_error=None, subprocess=None):
    calls = []
    logs = []
    fake_os = _OS(env)
    fake_subprocess = subprocess or _Subprocess()

    def owner_token_ok(tok=None):
        calls.append(("owner", tok))
        if owner_error:
            raise owner_error
        return owner

    def schedule_restart(delay):
        calls.append(("schedule", delay))
        if schedule_error:
            raise schedule_error
        return schedule

    ns = types.SimpleNamespace(
        _owner_token_ok=owner_token_ok,
        _schedule_self_restart=schedule_restart,
        log=logs.append,
        os=fake_os,
        subprocess=fake_subprocess,
    )
    ns.calls = calls
    ns.logs = logs
    return ns


@pytest.mark.parametrize("action, expected", [
    (None, "unknown action (update|restart|doctor)"),
    ("", "unknown action (update|restart|doctor)"),
    (" status ", "unknown action (update|restart|doctor)"),
    ("STATUS", "unknown action (update|restart|doctor)"),
    (" ažuriraj ", "unknown action (update|restart|doctor)"),
])
def test_none_empty_string_unicode_status_and_unknown_actions(action, expected):
    ns = _ns()

    assert m.admin_system_action(ns, action, tok="owner") == {
        "ok": False, "err": expected,
    }
    assert ns.calls == [("owner", "owner")]


@pytest.mark.parametrize("tok", [None, "", "owner-token", "ž-token"])
def test_owner_auth_gate_passes_exact_token_and_blocks_action(tok):
    subprocess = _Subprocess([_Completed()])
    ns = _ns(owner=False, subprocess=subprocess)

    assert m.admin_system_action(ns, "doctor", tok=tok) == {
        "ok": False, "err": "potreban owner token",
    }
    assert ns.calls == [("owner", tok)]
    assert subprocess.calls == []


def test_owner_auth_exception_is_caught_and_truncated():
    ns = _ns(owner_error=RuntimeError("x" * 250))

    assert m.admin_system_action(ns, "doctor", tok="bad") == {
        "ok": False, "err": "x" * 200,
    }


def test_update_clean_pull_success_logs_and_returns_output():
    subprocess = _Subprocess([
        _Completed(stdout=""),
        _Completed(returncode=0, stdout="fast-forward", stderr="warning"),
    ])
    ns = _ns(subprocess=subprocess)

    assert m.admin_system_action(ns, " UPDATE ", tok="t") == {
        "ok": True,
        "rc": 0,
        "out": "fast-forward\nwarning",
        "note": "update primijenjen; restart potreban za novi kod",
    }
    assert subprocess.calls == [
        ((["git", "status", "--porcelain"],), {
            "cwd": "workspace", "capture_output": True, "text": True, "timeout": 15,
        }),
        ((["git", "pull", "--ff-only", "local", "master"],), {
            "cwd": "workspace", "capture_output": True, "text": True, "timeout": 90,
        }),
    ]
    assert ns.logs == ["ADMIN_SYSTEM_UPDATE_V1: rc=0 fast-forward\nwarning"]


def test_update_dirty_returns_first_ten_lines_without_pulling():
    dirty = "\n".join(" M file%d" % i for i in range(12))
    subprocess = _Subprocess([_Completed(stdout=dirty)])
    ns = _ns(subprocess=subprocess)

    result = m.admin_system_action(ns, "update", tok="t")

    assert result == {
        "ok": False,
        "err": "working directory is not clean (12 changes); commit/stash first",
        "dirty": [" M file%d" % i for i in range(10)],
    }
    assert len(subprocess.calls) == 1
    assert ns.logs == []


@pytest.mark.parametrize("pull_result, expected", [
    (_Completed(returncode=2, stdout="out", stderr="err"), {
        "ok": False, "rc": 2, "out": "out\nerr",
        "note": "update nije uspio",
    }),
    (TimeoutError("pull timed out"), {"ok": False, "err": "pull timed out"}),
])
def test_update_pull_failure_and_timeout_shapes(pull_result, expected):
    ns = _ns(subprocess=_Subprocess([_Completed(stdout=""), pull_result]))

    assert m.admin_system_action(ns, "update", tok="t") == expected


def test_update_exception_is_truncated_and_none_streams_are_supported():
    ns = _ns(subprocess=_Subprocess([RuntimeError("e" * 250)]))

    assert m.admin_system_action(ns, "update", tok="t") == {
        "ok": False, "err": "e" * 200,
    }


def test_restart_disabled_does_not_schedule_or_log():
    ns = _ns(env={"GAMA_NO_SELF_RESTART": " YeS "})

    assert m.admin_system_action(ns, "restart", tok="t") == {
        "ok": False, "err": "restart is disabled (GAMA_NO_SELF_RESTART=1)",
    }
    assert ns.calls == [("owner", "t")]
    assert ns.logs == []


def test_restart_schedule_success_failure_and_exception():
    success = _ns(schedule=(True, "systemd"))
    assert m.admin_system_action(success, "restart", tok="t") == {
        "ok": True, "restart": "scheduled", "via": "systemd",
        "note": "servis se restartuje za ~1s",
    }
    assert success.calls == [("owner", "t"), ("schedule", 1.0)]
    assert success.logs == ["ADMIN_SYSTEM_RESTART_V1: zakazan restart (systemd)"]

    failed = _ns(schedule=(False, "unavailable"))
    assert m.admin_system_action(failed, "restart", tok="t") == {
        "ok": False, "err": "unavailable",
    }

    raised = _ns(schedule_error=RuntimeError("r" * 250))
    assert m.admin_system_action(raised, "restart", tok="t") == {
        "ok": False, "err": "r" * 200,
    }


def test_restart_none_reason_uses_local_and_doctor_preserves_result_shape():
    restart = _ns(schedule=(True, None))
    assert m.admin_system_action(restart, "restart") == {
        "ok": True, "restart": "scheduled", "via": "local",
        "note": "servis se restartuje za ~1s",
    }

    subprocess = _Subprocess([_Completed(returncode=3, stdout="out\n", stderr="err\n")])
    doctor = _ns(subprocess=subprocess)
    assert m.admin_system_action(doctor, "doctor", tok=None) == {
        "ok": True, "rc": 3, "out": "out\n\nerr\n",
    }
    assert subprocess.calls == [( 
        (["/usr/local/bin/gama", "doctor"],),
        {"capture_output": True, "text": True, "timeout": 75},
    )]


@pytest.mark.parametrize("error", [TimeoutError("doctor timeout"), RuntimeError("d" * 250)])
def test_doctor_subprocess_errors_are_safe(error):
    ns = _ns(subprocess=_Subprocess([error]))

    assert m.admin_system_action(ns, "doctor", tok="t") == {
        "ok": False, "err": str(error)[:200],
    }


def test_wrapper_defaults_tok_to_none_and_forwards_keyword_tok(monkeypatch):
    seen = []
    expected = {"ok": True, "wrapped": True}

    def fake_core(harness, action, tok=None):
        seen.append((harness, action, tok))
        return expected

    monkeypatch.setattr(g, "_admin_system_action_core", fake_core)

    assert g._admin_system_action("doctor") is expected
    assert g._admin_system_action("restart", tok="unicode-ž") is expected
    assert seen == [(g, "doctor", None), (g, "restart", "unicode-ž")]
