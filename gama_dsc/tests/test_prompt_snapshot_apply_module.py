# -*- coding: utf-8 -*-
"""Offline characterization tests for prompt_snapshot_apply and its wrapper."""
import contextvars
import os
import types

import pytest

import gama_harness as g
import gama_prompt_prefix as pp
import gama_prompt_snapshot_apply as psa


def _harness(*, sid="ctx-sid", plan="plan", canonical="canonical-model",
             profile="profile", rules=None, toolmode="tool-mode", cwd="/fake/cwd",
             errors=()):
    """Make the complete extracted-module namespace, including live contextvars."""
    errors = set(errors)
    rules = {"text": "RULES"} if rules is None else rules
    calls = {"canonical": 0, "profile": 0, "rules": 0, "toolmode": 0}
    cur_sid = contextvars.ContextVar("test_cur_sid", default=sid)
    plan_mode = contextvars.ContextVar("test_plan_mode", default=plan)

    def canonical_fn():
        calls["canonical"] += 1
        if "canonical" in errors:
            raise RuntimeError("canonical failed")
        return canonical

    def profile_fn():
        calls["profile"] += 1
        if "profile" in errors:
            raise RuntimeError("profile failed")
        return profile

    def rules_fn():
        calls["rules"] += 1
        if "rules" in errors:
            raise RuntimeError("rules failed")
        return rules

    def toolmode_fn(model):
        calls["toolmode"] += 1
        if "toolmode" in errors:
            raise RuntimeError("toolmode failed")
        return toolmode

    fake_os = types.SimpleNamespace(getcwd=lambda: cwd)
    if "cwd" in errors:
        fake_os.getcwd = lambda: (_ for _ in ()).throw(RuntimeError("cwd failed"))
    h = types.SimpleNamespace(
        _CUR_SID_V=cur_sid,
        _PLAN_MODE_V=plan_mode,
        _model_canonical=canonical_fn,
        _profile=profile_fn,
        _rules_load=rules_fn,
        _tool_mode_current=toolmode_fn,
        os=fake_os,
    )
    h.calls = calls
    return h


def _stub_prefix(monkeypatch, result=None, error=None):
    seen = {}

    def apply(sid, messages, tools=None, context_key="", reset=False):
        seen.update(sid=sid, messages=messages, tools=tools,
                    context_key=context_key, reset=reset)
        if error:
            raise error
        return result if result is not None else (messages, {"active": True})

    monkeypatch.setattr(pp, "apply_snapshot", apply)
    return seen


def test_no_sid_returns_messages_without_snapshot_call(monkeypatch):
    seen = _stub_prefix(monkeypatch)
    h = _harness(sid="")
    for sid in (None, ""):
        messages = [{"role": "user", "content": "x"}]
        assert psa.prompt_snapshot_apply(h, messages, sid=sid) is messages
    assert seen == {}


@pytest.mark.parametrize("messages", [None, {}, "tekst", [], [{"role": "user", "content": "ž"}]])
@pytest.mark.parametrize("tools", [None, {}, [], "alat-ž"])
def test_message_and_tool_variants_are_forwarded_unchanged(monkeypatch, messages, tools):
    h = _harness()
    seen = _stub_prefix(monkeypatch, result=([], {"active": False}))
    assert psa.prompt_snapshot_apply(h, messages, tools=tools, sid="sesija-ž") == []
    assert seen["messages"] is messages
    assert seen["tools"] is tools
    assert seen["sid"] == "sesija-ž"


@pytest.mark.parametrize("model", [None, "", {}, [], "model-ž"])
def test_model_variants_and_context_key(monkeypatch, model):
    monkeypatch.setattr("gama_permission_modes.current_mode", lambda sid: "")
    h = _harness(canonical="kanon-ž", toolmode="tm-ž", profile="profil-ž",
                 rules={"text": "pravilo-ž"}, cwd="/tmp/ž")
    seen = _stub_prefix(monkeypatch, result=([], None))
    psa.prompt_snapshot_apply(h, [{"role": "user"}], sid="S", model=model)
    expected_model = str(model or "kanon-ž")
    assert seen["context_key"] == (
        "%s|tm-ž|profil-ž||/tmp/ž|" % expected_model
        + pp.hashlib.sha256("pravilo-ž".encode("utf-8", "replace")).hexdigest()[:12]
        + "|plan"
    )
    assert seen["sid"] == "S"


@pytest.mark.parametrize("failed", ["toolmode", "profile", "canonical", "rules", "cwd"])
def test_context_dependency_failures_fall_back_without_escaping(monkeypatch, failed):
    h = _harness(errors={failed})
    seen = _stub_prefix(monkeypatch, result=(["ok"], {"active": True}))
    assert psa.prompt_snapshot_apply(h, [{"role": "user"}], sid="S", model="M") == ["ok"]
    assert seen["context_key"]  # failure is represented by that dependency's empty fallback
    if failed == "canonical":
        assert seen["context_key"].startswith("M|")
    if failed == "cwd":
        assert "||" in seen["context_key"]


def test_non_list_prefix_result_and_none_result_return_original(monkeypatch):
    h = _harness()
    original = [{"role": "user", "content": "x"}]
    _stub_prefix(monkeypatch, result=(None, {"active": True}))
    assert psa.prompt_snapshot_apply(h, original, sid="S") is original
    _stub_prefix(monkeypatch, result=({"not": "a-list"}, None))
    assert psa.prompt_snapshot_apply(h, original, sid="S") is original
    _stub_prefix(monkeypatch, error=RuntimeError("prefix failure"))
    assert psa.prompt_snapshot_apply(h, original, sid="S") is original


def test_live_contextvars_supply_sid_and_plan_mode(monkeypatch):
    h = _harness(sid="live-sid", plan="live-plan")
    seen = _stub_prefix(monkeypatch, result=(["changed"], None))
    assert psa.prompt_snapshot_apply(h, [{"role": "user"}]) == ["changed"]
    assert seen["sid"] == "live-sid"
    assert seen["context_key"].endswith("|live-plan")


def test_real_snapshot_create_restore_and_unicode(monkeypatch, tmp_path):
    monkeypatch.setenv("GAMA_PROMPT_SNAPSHOT_DIR", str(tmp_path))
    monkeypatch.setenv("GAMA_PROMPT_SNAPSHOT", "1")
    h = _harness(cwd=str(tmp_path), plan="default")
    first = [{"role": "system", "content": "stabilni ž", "extra": 1},
             {"role": "user", "content": "prvi"}]
    out1 = psa.prompt_snapshot_apply(h, first, tools=None, sid="S-ž", model="M")
    assert out1 is first
    second = [{"role": "system", "content": "novi sistem"},
              {"role": "user", "content": "drugi"}]
    out2 = psa.prompt_snapshot_apply(h, second, tools=None, sid="S-ž", model="M")
    assert out2[0] == first[0] and out2[1] == second[1]


def test_real_snapshot_context_and_tools_update_snapshot(monkeypatch, tmp_path):
    monkeypatch.setenv("GAMA_PROMPT_SNAPSHOT_DIR", str(tmp_path))
    h = _harness(cwd=str(tmp_path), plan="p1")
    msg1 = [{"role": "system", "content": "one"}, {"role": "user", "content": "u"}]
    first = psa.prompt_snapshot_apply(h, msg1, tools=[{"function": {"name": "a"}}], sid="S", model="M")
    assert first[0]["content"] == "one"
    h._PLAN_MODE_V.set("p2")
    msg2 = [{"role": "system", "content": "two"}, {"role": "user", "content": "u2"}]
    updated = psa.prompt_snapshot_apply(h, msg2, tools=[{"function": {"name": "a"}}], sid="S", model="M")
    assert updated[0]["content"] == "two"
    msg3 = [{"role": "system", "content": "three"}, {"role": "user", "content": "u3"}]
    changed_tools = psa.prompt_snapshot_apply(h, msg3, tools=[{"function": {"name": "b"}}], sid="S", model="M")
    assert changed_tools[0]["content"] == "three"


def test_wrapper_defaults_and_keyword_forwarding(monkeypatch):
    seen = {}

    def core(harness, messages, tools=None, sid=None, model=""):
        seen.update(harness=harness, messages=messages, tools=tools, sid=sid, model=model)
        return "wrapped"

    monkeypatch.setattr(g, "_prompt_snapshot_apply_core", core)
    messages = [{"role": "user", "content": "x"}]
    assert g._prompt_snapshot_apply(messages) == "wrapped"
    assert seen == {"harness": g, "messages": messages, "tools": None, "sid": None, "model": ""}
    tools = [{"type": "function"}]
    assert g._prompt_snapshot_apply(messages, tools=tools, sid="S", model="M") == "wrapped"
    assert seen == {"harness": g, "messages": messages, "tools": tools, "sid": "S", "model": "M"}
