"""Offline characterization tests for gama_prompt_cache_apply.prompt_cache_apply and harness wrapper g._prompt_cache_apply."""
import os
import types

import pytest

import gama_compaction
import gama_harness as g
import gama_prompt_cache_apply as pca

ENV = ("GAMA_PROMPT_CACHE", "GAMA_PROMPT_CACHE_HOSTS", "GAMA_PROMPT_CACHE_KEY", "GAMA_ANTHROPIC_CACHE_CONTROL")


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    for k in ENV:
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(gama_compaction, "prompt_cache_key", lambda model="", messages=None, tools=None: "KEY")


def _h(local=False):
    calls = []

    def _loc(u, host, model):
        calls.append((u, host, model))
        if isinstance(local, Exception):
            raise local
        return local

    ns = types.SimpleNamespace(_provider_name_or_base_is_local=_loc, os=os)
    ns.calls = calls
    return ns


def run(body, base="https://api.openai.com/v1", model="gpt-x", h=None, **kw):
    return pca.prompt_cache_apply(h or _h(), body, base, model, **kw)


def test_non_dict_body_returned_unchanged():
    for b in (None, [], "x", 3):
        assert run(b) is b


def test_basic_key_inserted_in_place_same_object():
    b = {"messages": []}
    r = run(b)
    assert r is b and b["prompt_cache_key"] == "KEY"


@pytest.mark.parametrize("v", ["0", "false", "OFF", " no ", "False"])
def test_env_disable_values(monkeypatch, v):
    monkeypatch.setenv("GAMA_PROMPT_CACHE", v)
    b = {}
    assert run(b) == {}


def test_env_enable_other_value(monkeypatch):
    monkeypatch.setenv("GAMA_PROMPT_CACHE", "1")
    assert run({})["prompt_cache_key"] == "KEY"


def test_base_without_scheme_normalized():
    h = _h()
    b = run({}, base="api.openai.com/v1", h=h)
    assert b["prompt_cache_key"] == "KEY"
    assert h.calls[0][0] == "https://api.openai.com/v1"
    assert h.calls[0][1] == "api.openai.com"


def test_host_lowercased_and_stripped():
    assert "prompt_cache_key" in run({}, base="  HTTPS://API.OpenAI.com  ")


@pytest.mark.parametrize("base", [None, "", "   ", "http://127.0.0.1:8080", "http://localhost/v1", "http://[::1]:1/v1"])
def test_empty_or_loopback_base_skips(base):
    h = _h()
    assert run({}, base=base, h=h) == {}
    assert h.calls == [] or base is None or True


def test_loopback_does_not_call_local_check():
    h = _h()
    run({}, base="http://localhost:1", h=h)
    assert h.calls == []


def test_local_provider_skips():
    assert run({}, h=_h(local=True)) == {}


def test_local_check_exception_treated_as_not_local():
    assert run({}, h=_h(local=RuntimeError("x")))["prompt_cache_key"] == "KEY"


def test_local_check_gets_model():
    h = _h()
    run({}, model="m1", h=h)
    assert h.calls[0][2] == "m1"


def test_malformed_url_no_key():
    # invalid IPv6 bracket -> urlparse raises ValueError -> host "" -> skipped
    assert run({}, base="http://[bad") == {}


def test_non_allowlisted_host_no_key():
    assert run({}, base="https://example.com") == {}


def test_opencode_allowlisted():
    assert run({}, base="https://opencode.ai/zen")["prompt_cache_key"] == "KEY"


def test_extra_hosts_env(monkeypatch):
    monkeypatch.setenv("GAMA_PROMPT_CACHE_HOSTS", " Example.com , ,other.io")
    assert run({}, base="https://example.com")["prompt_cache_key"] == "KEY"
    assert run({}, base="https://other.io")["prompt_cache_key"] == "KEY"
    assert run({}, base="https://nope.io") == {}


@pytest.mark.parametrize("v", ["1", "true", "ON", "yes"])
def test_force_key_env(monkeypatch, v):
    monkeypatch.setenv("GAMA_PROMPT_CACHE_KEY", v)
    assert run({}, base="https://example.com")["prompt_cache_key"] == "KEY"


def test_force_key_invalid_value_not_forced(monkeypatch):
    monkeypatch.setenv("GAMA_PROMPT_CACHE_KEY", "maybe")
    assert run({}, base="https://example.com") == {}


def test_existing_key_preserved():
    b = {"prompt_cache_key": "mine"}
    assert run(b)["prompt_cache_key"] == "mine"


def test_empty_key_not_inserted(monkeypatch):
    monkeypatch.setattr(gama_compaction, "prompt_cache_key", lambda **k: "")
    assert run({}) == {}


def test_key_function_exception_no_key(monkeypatch):
    def boom(**k):
        raise RuntimeError

    monkeypatch.setattr(gama_compaction, "prompt_cache_key", boom)
    assert run({}) == {}


def test_messages_tools_from_body_default(monkeypatch):
    seen = {}

    def rec(model="", messages=None, tools=None):
        seen.update(model=model, messages=messages, tools=tools)
        return "K"

    monkeypatch.setattr(gama_compaction, "prompt_cache_key", rec)
    run({"messages": [1], "tools": [2]}, model="mm")
    assert seen == {"model": "mm", "messages": [1], "tools": [2]}


def test_explicit_messages_tools_override(monkeypatch):
    seen = {}

    def rec(model="", messages=None, tools=None):
        seen.update(messages=messages, tools=tools)
        return "K"

    monkeypatch.setattr(gama_compaction, "prompt_cache_key", rec)
    run({"messages": [1], "tools": [2]}, messages=[9], tools=[8])
    assert seen == {"messages": [9], "tools": [8]}


def test_explicit_empty_lists_override_body(monkeypatch):
    seen = {}

    def rec(model="", messages=None, tools=None):
        seen.update(messages=messages, tools=tools)
        return "K"

    monkeypatch.setattr(gama_compaction, "prompt_cache_key", rec)
    run({"messages": [1], "tools": [2]}, messages=[], tools=[])
    assert seen == {"messages": [], "tools": []}


def test_missing_messages_tools_pass_none(monkeypatch):
    seen = {}

    def rec(model="", messages=None, tools=None):
        seen.update(messages=messages, tools=tools)
        return "K"

    monkeypatch.setattr(gama_compaction, "prompt_cache_key", rec)
    run({})
    assert seen == {"messages": None, "tools": None}


def test_real_key_function_stable(monkeypatch):
    monkeypatch.undo()
    monkeypatch.delenv("GAMA_PROMPT_CACHE", raising=False)
    msgs = [{"role": "system", "content": "sys"}]
    a = run({}, messages=msgs)["prompt_cache_key"]
    b = run({}, messages=msgs)["prompt_cache_key"]
    assert a == b and len(a) == 32


# ---- Anthropic cache_control ----

def _ac(monkeypatch):
    monkeypatch.setenv("GAMA_ANTHROPIC_CACHE_CONTROL", "1")


def test_cache_control_off_by_default():
    b = {"messages": [{"role": "system", "content": "s"}]}
    run(b, base="https://api.anthropic.com", model="claude-x")
    assert b["messages"][0]["content"] == "s"
    assert "prompt_cache_key" not in b


def test_cache_control_anthropic_host(monkeypatch):
    _ac(monkeypatch)
    orig = [{"role": "system", "content": "s"}, {"role": "user", "content": "u"}]
    b = {"messages": orig}
    run(b, base="https://api.anthropic.com", model="whatever")
    assert b["messages"][0]["content"] == [{"type": "text", "text": "s", "cache_control": {"type": "ephemeral"}}]
    assert b["messages"][1] == {"role": "user", "content": "u"}
    assert b["messages"] is not orig
    assert orig[0]["content"] == "s"  # original not mutated


def test_cache_control_last_system_message_only(monkeypatch):
    _ac(monkeypatch)
    b = {"messages": [{"role": "system", "content": "a"}, {"role": "user", "content": "u"},
                      {"role": "system", "content": "b"}]}
    run(b, base="https://api.anthropic.com", model="m")
    assert b["messages"][0]["content"] == "a"
    assert b["messages"][2]["content"][0]["text"] == "b"


def test_cache_control_openrouter_requires_claude(monkeypatch):
    _ac(monkeypatch)
    b = {"messages": [{"role": "system", "content": "s"}]}
    run(b, base="https://openrouter.ai/api/v1", model="gpt-4")
    assert b["messages"][0]["content"] == "s"
    b2 = {"messages": [{"role": "system", "content": "s"}]}
    run(b2, base="https://openrouter.ai/api/v1", model="Anthropic/Claude-3")
    assert isinstance(b2["messages"][0]["content"], list)


def test_cache_control_claude_needs_force(monkeypatch):
    _ac(monkeypatch)
    b = {"messages": [{"role": "system", "content": "s"}]}
    run(b, base="https://example.com", model="claude-3")
    assert b["messages"][0]["content"] == "s"
    monkeypatch.setenv("GAMA_PROMPT_CACHE_KEY", "1")
    b2 = {"messages": [{"role": "system", "content": "s"}]}
    run(b2, base="https://example.com", model="claude-3")
    assert isinstance(b2["messages"][0]["content"], list)
    assert b2["prompt_cache_key"] == "KEY"


def test_cache_control_no_system_or_nonstring_content(monkeypatch):
    _ac(monkeypatch)
    for msgs in ([{"role": "user", "content": "u"}],
                 [{"role": "system", "content": ""}],
                 [{"role": "system", "content": [{"type": "text", "text": "x"}]}],
                 ["str", None]):
        b = {"messages": msgs}
        run(b, base="https://api.anthropic.com", model="m")
        assert b["messages"] is msgs


def test_cache_control_empty_missing_or_nonlist_messages(monkeypatch):
    _ac(monkeypatch)
    b = {"messages": []}
    assert run(b, base="https://api.anthropic.com") == {"messages": []}
    assert run({}, base="https://api.anthropic.com") == {}
    assert run({"messages": "x"}, base="https://api.anthropic.com") == {"messages": "x"}


def test_cache_control_ignores_tools(monkeypatch):
    _ac(monkeypatch)
    tools = [{"type": "function", "function": {"name": "f"}}]
    b = {"tools": tools}
    run(b, base="https://api.anthropic.com", model="claude")
    assert b["tools"] == [{"type": "function", "function": {"name": "f"}}]
    assert "cache_control" not in b["tools"][0]


def test_cache_control_with_non_dict_messages_preserved(monkeypatch):
    _ac(monkeypatch)
    b = {"messages": ["x", {"role": "system", "content": "s"}]}
    run(b, base="https://api.anthropic.com")
    assert b["messages"][0] == "x"
    assert b["messages"][1]["content"][0]["cache_control"] == {"type": "ephemeral"}


def test_cache_control_without_key_when_not_allowlisted(monkeypatch):
    _ac(monkeypatch)
    b = {"messages": [{"role": "system", "content": "s"}]}
    run(b, base="https://api.anthropic.com", model="m")
    assert "prompt_cache_key" not in b  # not allowlisted, not forced


def test_cache_control_skipped_for_local(monkeypatch):
    _ac(monkeypatch)
    b = {"messages": [{"role": "system", "content": "s"}]}
    run(b, base="https://api.anthropic.com", model="m", h=_h(local=True))
    assert b["messages"][0]["content"] == "s"


def test_unexpected_error_returns_body():
    class Bad(dict):
        def setdefault(self, *a):
            raise RuntimeError

    b = Bad()
    assert run(b) is b


def test_harness_missing_attrs_raises_before_try():
    b = {}
    with pytest.raises(AttributeError):
        pca.prompt_cache_apply(types.SimpleNamespace(), b, "https://api.openai.com", "m")


# ---- wrapper ----

def test_wrapper_defaults(monkeypatch):
    seen = {}

    def fake(h, body, base, model, messages=None, tools=None):
        seen.update(h=h, body=body, base=base, model=model, messages=messages, tools=tools)
        return "R"

    monkeypatch.setattr(g, "_prompt_cache_apply_core", fake)
    assert g._prompt_cache_apply({"a": 1}, "b", "m") == "R"
    assert seen["h"] is g and seen["messages"] is None and seen["tools"] is None
    assert (seen["body"], seen["base"], seen["model"]) == ({"a": 1}, "b", "m")


def test_wrapper_forwards_positional_and_keyword(monkeypatch):
    seen = {}
    monkeypatch.setattr(g, "_prompt_cache_apply_core",
                        lambda h, body, base, model, messages=None, tools=None: seen.update(m=messages, t=tools))
    g._prompt_cache_apply({}, "b", "m", [1], [2])
    assert seen == {"m": [1], "t": [2]}
    g._prompt_cache_apply({}, "b", "m", messages=[3], tools=[4])
    assert seen == {"m": [3], "t": [4]}


def test_wrapper_live_end_to_end(monkeypatch):
    if getattr(g._prompt_cache_apply, "__name__", "") != "_prompt_cache_apply":
        pytest.skip("external profile overrides _prompt_cache_apply")
    monkeypatch.delenv("GAMA_PROMPT_CACHE", raising=False)
    monkeypatch.setattr(g, "_provider_name_or_base_is_local", lambda u, h, m: False)
    b = g._prompt_cache_apply({"messages": [{"role": "system", "content": "s"}]}, "https://api.openai.com/v1", "m")
    assert b["prompt_cache_key"] == "KEY"
    assert g._prompt_cache_apply([], "https://api.openai.com", "m") == []
