"""Offline characterization tests for gama_policy_ask_result and its harness wrapper."""

import contextvars
import re
import types

import pytest

import gama_harness as g
import gama_policy_ask_result as par


class _Clock:
    def __init__(self, now=100):
        self.now = now
        self.calls = []

    def time(self):
        self.calls.append(("time", (), {}))
        return self.now


def _h(*, approvals=False, dangerous=False, pattern=(True, None), first="", now=100,
       sid="sid-test", pattern_error=None, dangerous_error=None,
       first_error=None, approvals_error=None):
    calls = []
    logs = []
    sid_v = contextvars.ContextVar("policy_ask_result_sid", default="")
    sid_v.set(sid)
    clock = _Clock(now)

    def approvals_enabled():
        calls.append(("approvals_enabled", (), {}))
        if approvals_error:
            raise approvals_error
        return approvals

    def perm_dangerous(tool, glob):
        calls.append(("perm_dangerous", (tool, glob), {}))
        if dangerous_error:
            raise dangerous_error
        return dangerous

    def perm_pattern_valid(pattern_value):
        calls.append(("perm_pattern_valid", (pattern_value,), {}))
        if pattern_error:
            raise pattern_error
        return pattern

    def policy_first_string(args):
        calls.append(("policy_first_string", (args,), {}))
        if first_error:
            raise first_error
        return first

    return types.SimpleNamespace(
        _CUR_SID_V=sid_v,
        _approvals_enabled=approvals_enabled,
        _perm_dangerous=perm_dangerous,
        _perm_pattern_valid=perm_pattern_valid,
        _policy_first_string=policy_first_string,
        time=clock,
        calls=calls,
        logs=logs,
        clock=clock,
    )


def test_preamble_has_exact_six_harness_dependencies():
    src = open(par.__file__, encoding="utf-8").read()
    deps = re.findall(r"^    (\w+) = h\.(\w+)$", src, re.M)
    assert sorted(deps) == sorted([
        ("_CUR_SID_V", "_CUR_SID_V"),
        ("_approvals_enabled", "_approvals_enabled"),
        ("_perm_dangerous", "_perm_dangerous"),
        ("_perm_pattern_valid", "_perm_pattern_valid"),
        ("_policy_first_string", "_policy_first_string"),
        ("time", "time"),
    ])


@pytest.mark.parametrize("tool,rule,managed", [
    ("shell", "write", False),
    ("managed_tool", "managed-rule", True),
    (None, None, False),
    ("", "", True),
])
def test_result_shape_and_tool_rule_managed_variants(tool, rule, managed):
    result = par.policy_ask_result(_h(), tool, rule, managed=managed)
    assert result["ok"] is False
    assert result["policy"] == "ask"
    assert result["needs_approval"] is True
    assert result["tool"] == tool
    assert result["rule"] == rule
    assert result["ask"] == rule
    assert (result.get("managed") is True) is managed
    assert "err" in result
    assert ("MANAGED_POLICY ask:" in result["err"]) is managed


def test_pattern_success_uses_first_policy_string_and_normalizes_it():
    h = _h(first="  /tmp/a   b\n c  ")
    result = par.policy_ask_result(h, "  Run_Command  ", "rule", args={"x": 1})
    assert result["permission_pattern"] == "run_command:/tmp/a b c"
    assert ("policy_first_string", ({"x": 1},), {}) in h.calls
    assert ("perm_pattern_valid", ("run_command:/tmp/a b c",), {}) in h.calls
    assert ("perm_dangerous", ("run_command", "/tmp/a b c"), {}) in h.calls


@pytest.mark.parametrize("pattern,dangerous,expected", [
    (False, False, None),
    (True, True, None),
    ((False, "bad pattern"), False, None),
])
def test_pattern_failure_or_dangerous_result_omits_permission_pattern(pattern, dangerous, expected):
    h = _h(pattern=pattern, dangerous=dangerous, first="cmd arg", now=10)
    result = par.policy_ask_result(h, "Tool", "rule", args={"command": "cmd arg"})
    assert result.get("permission_pattern", expected) is expected


@pytest.mark.parametrize("field,error", [
    ("first_error", RuntimeError("first")),
    ("pattern_error", RuntimeError("pattern")),
    ("dangerous_error", RuntimeError("dangerous")),
])
def test_permission_pattern_errors_are_swallowed(field, error):
    h = _h(**{field: error}, first="cmd")
    result = par.policy_ask_result(h, "tool", "rule", args={"command": "cmd"})
    assert result["policy"] == "ask"
    assert "permission_pattern" not in result


@pytest.mark.parametrize("args", [None, [], "text", {}, {"x": 1}])
def test_args_variants_are_safe_and_only_dict_uses_policy_first_string(args):
    h = _h(first="value")
    result = par.policy_ask_result(h, "tool", "rule", args=args)
    assert result["ok"] is False
    first_calls = [call for call in h.calls if call[0] == "policy_first_string"]
    assert len(first_calls) == (1 if isinstance(args, dict) else 0)
    if isinstance(args, dict):
        assert result["permission_pattern"] == "tool:value"
    else:
        assert result["permission_pattern"] == "tool:*"


def test_rec_adds_approval_id_ttl_sid_and_approval_post_message():
    h = _h(sid="live-sid", now=125, approvals=False)
    result = par.policy_ask_result(
        h, "tool", "rule", rec={"id": "a-1", "expires": "150"}, args=None
    )
    assert result["approval_id"] == "a-1"
    assert result["approval_ttl_s"] == 25
    assert '"id":"a-1","sid":"live-sid"' in result["err"]
    assert "nema sid-a" not in result["err"]
    assert not any(call[0] == "approvals_enabled" for call in h.calls)
    assert h.clock.calls == [("time", (), {})]


@pytest.mark.parametrize("rec", [None, {}, {"id": ""}])
def test_missing_or_empty_rec_uses_approval_setting_and_default_ttl_is_zero(rec):
    h = _h(approvals=True, sid="sid")
    result = par.policy_ask_result(h, "tool", "rule", rec=rec)
    assert "approval_id" not in result
    assert "approval_ttl_s" not in result
    assert "(approval flow: nema sid-a ili zahtjev nije upisan.)" in result["err"]
    assert any(call[0] == "approvals_enabled" for call in h.calls)


def test_record_without_expiry_keeps_id_and_zero_ttl():
    result = par.policy_ask_result(_h(), "tool", "rule", rec={"id": "x", "expires": None})
    assert result["approval_id"] == "x"
    assert result["approval_ttl_s"] == 0


def test_rec_expired_ttl_is_clamped_and_time_errors_are_swallowed():
    h = _h(now=500)
    result = par.policy_ask_result(h, "tool", "rule", rec={"id": "x", "expires": 1})
    assert result["approval_ttl_s"] == 0

    class BadClock:
        def time(self):
            raise RuntimeError("clock unavailable")

    h.time = BadClock()
    result = par.policy_ask_result(h, "tool", "rule", rec={"id": "y", "expires": 2})
    assert result["approval_id"] == "y"
    assert "approval_ttl_s" not in result


@pytest.mark.parametrize("approvals,expected", [(True, True), (False, False)])
def test_approval_setting_changes_only_no_record_error_suffix(approvals, expected):
    h = _h(approvals=approvals)
    result = par.policy_ask_result(h, "tool", "rule")
    assert ("(approval flow: nema sid-a ili zahtjev nije upisan.)" in result["err"]) is expected


def test_live_contextvar_is_read_at_call_time():
    h = _h(sid="first")
    h._CUR_SID_V.set("second")
    result = par.policy_ask_result(h, "tool", "rule", rec={"id": "rec"})
    assert '"sid":"second"' in result["err"]


def test_harness_wrapper_defaults_and_keyword_forwarding(monkeypatch):
    seen = []

    def fake_core(*args, **kwargs):
        seen.append((args, kwargs))
        return {"ok": "wrapper"}

    monkeypatch.setattr(g, "_policy_ask_result_core", fake_core)
    assert g._policy_ask_result("tool", "rule") == {"ok": "wrapper"}
    assert seen[-1] == ((g, "tool", "rule"),
                        {"managed": False, "rec": None, "args": None})

    assert g._policy_ask_result(
        "t2", "r2", managed=True, rec={"id": "r"}, args={"x": 1}
    ) == {"ok": "wrapper"}
    assert seen[-1] == ((g, "t2", "r2"),
                        {"managed": True, "rec": {"id": "r"}, "args": {"x": 1}})
