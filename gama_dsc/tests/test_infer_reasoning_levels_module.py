"""Offline characterization tests for gama_infer_reasoning_levels and its wrapper."""
import re
import types

import pytest

import gama_infer_reasoning_levels as m
import gama_harness as g

L3 = ["low", "medium", "high"]
L4 = ["low", "medium", "high", "max"]


def _ns():
    return types.SimpleNamespace(_re=re)


def _infer(mid):
    return m.infer_reasoning_levels(_ns(), mid)


@pytest.mark.parametrize("mid", [None, "", "   ", "\t\n", 0, False, [], {}])
def test_empty_or_falsy_ids_return_empty(mid):
    assert _infer(mid) == []


@pytest.mark.parametrize("mid", ["gpt-4o", "llama-3-70b", "mistral-large", "unknown", "日本語モデル", "🤖", "mixtral"])
def test_unknown_models_return_empty(mid):
    assert _infer(mid) == []


@pytest.mark.parametrize("mid", [
    "claude-3-opus", "anthropic/claude-sonnet-4", "claude", "CLAUDE-3", "  Claude-Opus  ",
    "gpt-5", "gpt5", "openai/gpt-5.1", "gpt-5.2-codex", "GPT-5",
    "o1", "o3-mini", "o4-mini", "openai/o3",
    "grok-4", "xai/grok", "glm-5", "glm5", "zhipu/glm-5-air",
    "deepseek-reasoner", "deepseek-r1", "deepseek/deepseek-v4", "deepseek-v3.2", "deepseek-chat-3.2",
])
def test_max_families(mid):
    assert _infer(mid) == L4


@pytest.mark.parametrize("mid", [
    "deepseek-chat", "deepseek", "deepseek-v3", "DeepSeek-Coder",
    "qwen3", "qwen3-coder", "qwq-32b", "kimi-k2", "moonshot/kimi", "magistral-medium",
    "r1", "my-thinking-model", "reasoner", "gemini-2.5-pro", "gemini2.5-flash", "gemini-3-pro", "google/gemini-3",
])
def test_three_level_families(mid):
    assert _infer(mid) == L3


@pytest.mark.parametrize("mid", [
    "notclaude", "claudex", "xclaude-1", "gpt-50", "gpt-5x", "o2", "o5", "o10", "foo-o3x",
    "grokker", "glm-55", "qwen2", "qwen30", "gemini-1.5", "gemini-2.0", "gemini-2.50",
    "deepseekx", "mykimi", "unthinking",
])
def test_boundary_aware_non_matches(mid):
    assert _infer(mid) == []


def test_deepseek_without_max_marker_is_three_levels():
    assert _infer("deepseek-v2") == L3


def test_case_and_whitespace_normalised():
    assert _infer("  GPT-5  ") == L4
    assert _infer("\tDeepSeek-R1\n") == L4


def test_non_string_id_is_stringified():
    class X:
        def __str__(self):
            return "claude-x"

    assert _infer(X()) == L4
    assert _infer(5) == []


def test_separators_for_boundaries():
    assert _infer("vendor/claude/x") == L4
    assert _infer("a_claude_b") == L4
    assert _infer("a.claude.b") == L4


def test_max_overrides_three_level():
    assert _infer("claude-qwen3") == L4
    assert _infer("kimi-gpt-5") == L4


def test_result_shape_is_fresh_list_of_str():
    a = _infer("claude")
    b = _infer("claude")
    assert isinstance(a, list) and all(isinstance(x, str) for x in a)
    assert a == b and a is not b
    a.append("x")
    assert _infer("claude") == L4


def test_regex_error_returns_empty():
    class BadRe:
        def search(self, pat, s):
            raise re.error("boom")

    assert m.infer_reasoning_levels(types.SimpleNamespace(_re=BadRe()), "claude") == []


def test_str_failure_returns_empty():
    class Bad:
        def __str__(self):
            raise RuntimeError("x")

    assert _infer(Bad()) == []


def test_uses_harness_re_module():
    calls = []

    class FakeRe:
        def search(self, pat, s):
            calls.append((pat, s))
            return None

    assert m.infer_reasoning_levels(types.SimpleNamespace(_re=FakeRe()), " ABC ") == []
    assert calls and all(s == "abc" for _, s in calls)


def test_fake_re_truthy_everywhere_gives_max():
    class AllRe:
        def search(self, pat, s):
            return object()

    assert m.infer_reasoning_levels(types.SimpleNamespace(_re=AllRe()), "zzz") == L4


def test_missing_re_attribute_raises():
    with pytest.raises(AttributeError):
        m.infer_reasoning_levels(types.SimpleNamespace(), "claude")


def test_wrapper_forwards_harness_module_and_mid(monkeypatch):
    seen = []

    def fake(harness, mid):
        seen.append((harness, mid))
        return ["sentinel"]

    monkeypatch.setattr(g, "_infer_reasoning_levels_core", fake)
    assert g._infer_reasoning_levels("some-model") == ["sentinel"]
    assert seen == [(g, "some-model")]


@pytest.mark.parametrize("ret", [None, 7, {"a": 1}, "str", []])
def test_wrapper_passes_through_any_result(monkeypatch, ret):
    monkeypatch.setattr(g, "_infer_reasoning_levels_core", lambda h, mid: ret)
    assert g._infer_reasoning_levels("x") is ret


def test_wrapper_real_behaviour():
    assert g._infer_reasoning_levels("claude-3") == L4
    assert g._infer_reasoning_levels("qwen3") == L3
    assert g._infer_reasoning_levels(None) == []
    assert g._infer_reasoning_levels("llama") == []
