# -*- coding: utf-8 -*-
import os
import gama_compaction as gc
import gama_harness as g
from gama_agent import context as ctx


def test_compaction_policy_windows_and_threshold(monkeypatch):
    monkeypatch.delenv("GAMA_CTX_TOKENS", raising=False)
    assert gc.window_tokens("deepseek-v4.1-flash") == 128000
    assert gc.window_tokens("mujo-9b") == 32768
    assert gc.window_tokens("unknown-model") == gc.DEFAULT_WINDOW
    assert gc.should_compact(120000, "deepseek") is True
    assert gc.should_compact(1000, "deepseek") is False
    assert ctx.budget("deepseek-v4.1-flash") > ctx.budget("mujo-9b")


def test_prompt_cache_key_stable_and_order_independent():
    msgs = [{"role": "system", "content": "stable system prefix"}, {"role": "user", "content": "hello"}]
    tools_a = [{"function": {"name": "b"}}, {"function": {"name": "a"}}]
    tools_b = [{"function": {"name": "a"}}, {"function": {"name": "b"}}]
    k1 = gc.prompt_cache_key("deepseek-flash", msgs, tools_a)
    k2 = gc.prompt_cache_key("deepseek-flash", msgs, tools_b)
    assert len(k1) == 32 and k1 == k2
    assert gc.prompt_cache_key("deepseek-flash", [{"role": "system", "content": "other"}], tools_a) != k1


def test_prompt_cache_apply_host_allowlist_and_optin(monkeypatch):
    monkeypatch.delenv("GAMA_PROMPT_CACHE", raising=False)
    monkeypatch.delenv("GAMA_PROMPT_CACHE_HOSTS", raising=False)
    monkeypatch.delenv("GAMA_PROMPT_CACHE_KEY", raising=False)
    monkeypatch.delenv("GAMA_ANTHROPIC_CACHE_CONTROL", raising=False)
    msgs = [{"role": "system", "content": "sys"}, {"role": "user", "content": "hi"}]
    body = {"model": "gpt-4o-mini", "messages": msgs}
    out = g._prompt_cache_apply(dict(body), "https://api.openai.com/v1", "gpt-4o-mini", msgs)
    assert out.get("prompt_cache_key")
    out2 = g._prompt_cache_apply(dict(body), "https://example.com/v1", "gpt-4o-mini", msgs)
    assert "prompt_cache_key" not in out2
    out3 = g._prompt_cache_apply(dict(body), "http://127.0.0.1:11434/v1", "local-9b", msgs)
    assert "prompt_cache_key" not in out3
    monkeypatch.setenv("GAMA_PROMPT_CACHE", "0")
    out4 = g._prompt_cache_apply(dict(body), "https://api.openai.com/v1", "gpt-4o-mini", msgs)
    assert "prompt_cache_key" not in out4
    monkeypatch.setenv("GAMA_PROMPT_CACHE", "1")
    monkeypatch.setenv("GAMA_ANTHROPIC_CACHE_CONTROL", "1")
    am = [{"role": "system", "content": "sys"}, {"role": "user", "content": "hi"}]
    ab = {"model": "claude-sonnet-5", "messages": am}
    out5 = g._prompt_cache_apply(ab, "https://api.anthropic.com/v1", "claude-sonnet-5", am)
    assert isinstance(out5["messages"][0]["content"], list)
    assert out5["messages"][0]["content"][0]["cache_control"]["type"] == "ephemeral"


def test_compact_messages_keeps_tool_pairs():
    msgs = [{"role": "system", "content": "s"}, {"role": "user", "content": "u"}]
    for i in range(4):
        msgs.append({"role": "assistant", "content": "", "tool_calls": [{"id": "c%d" % i, "type": "function",
                                                                         "function": {"name": "fs_read", "arguments": "{}"}}]})
        msgs.append({"role": "tool", "tool_call_id": "c%d" % i, "name": "fs_read", "content": "x" * 5000})
    out, n = ctx.compact_messages(msgs, max_chars=1000, keep_recent=2)
    assert n > 0
    ids = {tc.get("id") for m in out if m.get("role") == "assistant" for tc in (m.get("tool_calls") or []) if isinstance(tc, dict)}
    tids = {m.get("tool_call_id") for m in out if m.get("role") == "tool"}
    assert ids == tids


def test_official_compaction_thresholds_and_cache_summary(monkeypatch):
    monkeypatch.delenv("GAMA_CTX_TOKENS", raising=False)
    monkeypatch.delenv("GAMA_COMPACT_BUFFER", raising=False)
    monkeypatch.delenv("GAMA_COMPACT_KEEP_TOKENS", raising=False)
    assert gc.window_tokens("gpt-6.1-sol") == 500000
    assert gc.window_tokens("gpt-6.1-terra") == 500000
    assert gc.window_tokens("gpt-6.2-sol") == 500000
    assert gc.window_tokens("claude-sonnet-5") == 1000000
    assert gc.compact_threshold("claude-sonnet-5") == 367000
    assert gc.should_compact(367000, "claude-sonnet-5") is True
    assert gc.should_compact(300000, "claude-sonnet-5") is False
    assert gc.should_compact(430000, "gpt-6.1-sol") is True
    assert gc.should_compact(350000, "gpt-6.1-sol") is False
    monkeypatch.setenv("GAMA_COMPACT_BUFFER", "0.1")
    assert gc.compact_threshold("claude-sonnet-5") == 900000
    monkeypatch.delenv("GAMA_COMPACT_BUFFER", raising=False)

    from gama_cache_health import CacheHealthTracker
    tr = CacheHealthTracker()
    assert tr.update({"prompt_tokens": 1000, "prompt_tokens_details": {"cached_tokens": 800}}) is None
    ev = tr.update({"prompt_tokens": 1000, "prompt_tokens_details": {"cached_tokens": 100}})
    assert ev and ev["type"] == "cache_cold"
    sm = tr.summary()
    assert sm["samples"] == 2 and sm["prompt_tokens"] == 2000 and sm["cached_tokens"] == 900
    assert sm["hit_rate"] == 0.45 and sm["cold_events"] == 1
