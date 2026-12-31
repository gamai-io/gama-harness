"""Offline characterization tests for native JSON fallback and its harness wrapper."""
import json as _json
import types

import pytest

import gama_harness as g
import gama_stream_native_json_fallback as mod


class _Resp:
    def __init__(self, text="", headers=None):
        self.text = text
        self.headers = {} if headers is None else headers


def _ns(logs=None, usage=None):
    logs = [] if logs is None else logs
    usage = _usage if usage is None else usage
    return types.SimpleNamespace(_native_usage_openai=usage, json=_json,
                                 log=lambda message: logs.append(message)), logs


def _usage(value):
    if not isinstance(value, dict):
        return {}
    if "prompt_tokens" in value or "completion_tokens" in value:
        out = dict(value)
        out["prompt_tokens"] = int(value.get("prompt_tokens") or 0)
        out["completion_tokens"] = int(value.get("completion_tokens") or 0)
        return out
    prompt = value.get("input_tokens")
    completion = value.get("output_tokens")
    if prompt is None:
        prompt = value.get("promptTokenCount")
    if completion is None:
        completion = value.get("candidatesTokenCount")
    out = {"prompt_tokens": int(prompt or 0), "completion_tokens": int(completion or 0)}
    for key in ("cache_read_input_tokens", "cache_creation_input_tokens"):
        if value.get(key):
            out[key] = int(value[key])
    return out


def _anthropic_body():
    return {
        "content": [
            {"type": "thinking", "thinking": "reason"},
            {"type": "text", "text": "hello"},
            {"type": "tool_use", "id": "call-1", "name": "lookup", "input": {"q": "x"}},
        ],
        "usage": {"input_tokens": 4, "output_tokens": 6, "cache_read_input_tokens": 2},
        "stop_reason": "tool_use",
    }


def test_anthropic_native_json_result_callbacks_usage_and_log():
    h, logs = _ns()
    content, reason = [], []

    out = mod.stream_native_json_fallback(
        h, _Resp(_json.dumps(_anthropic_body())), "anthropic", "claude", "anthropic-provider",
        content.append, reason.append,
    )

    assert out == {
        "ok": True,
        "message": {
            "content": "hello",
            "reasoning_content": "reason",
            "tool_calls": [{"id": "call-1", "type": "function",
                            "function": {"name": "lookup", "arguments": '{"q": "x"}'}}],
        },
        "via": "claude",
        "model": "claude",
        "provider": "anthropic-provider",
        "finish_reason": "tool_calls",
        "usage": {"prompt_tokens": 4, "completion_tokens": 6, "cache_read_input_tokens": 2},
    }
    assert content == ["hello"] and reason == ["reason"]
    assert logs == ["PROVIDER_NONSTREAM_FALLBACK_V1: model=claude provider=anthropic-provider"]


def test_gemini_native_json_reasoning_tool_and_usage():
    h, _ = _ns()
    body = {
        "candidates": [{
            "content": {"parts": [
                {"text": "think", "thought": True},
                {"text": "answer"},
                {"functionCall": {"name": "f", "args": {"n": 1}}},
            ]},
            "finishReason": "STOP",
        }],
        "usageMetadata": {"promptTokenCount": 3, "candidatesTokenCount": 5, "totalTokenCount": 8},
    }

    out = mod.stream_native_json_fallback(h, _Resp(_json.dumps(body)), "gemini", model="gm")

    assert out["message"]["content"] == "answer"
    assert out["message"]["reasoning_content"] == "think"
    assert out["message"]["tool_calls"][0]["function"] == {
        "name": "f", "arguments": '{"n": 1}'
    }
    assert out["finish_reason"] == "tool_calls"
    assert out["usage"] == {"prompt_tokens": 3, "completion_tokens": 5}


@pytest.mark.parametrize("response", [
    _Resp("", {"Content-Type": "application/json"}),
    _Resp("   \n"),
    _Resp(None),
    _Resp("data: {\"content\": \"x\"}"),
    _Resp("{not json}"),
    _Resp("[1, 2]"),
    _Resp("null"),
    None,
    object(),
])
def test_empty_malformed_sse_lines_and_non_string_response_return_none(response):
    h, _ = _ns()
    assert mod.stream_native_json_fallback(h, response, "anthropic") is None


@pytest.mark.parametrize("headers", [
    {"Content-Type": "text/event-stream"},
    {"content-type": "text/event-stream; charset=utf-8"},
    {"Content-Type": "TEXT/EVENT-STREAM"},
])
def test_event_stream_headers_return_none(headers):
    h, _ = _ns()
    assert mod.stream_native_json_fallback(h, _Resp(_json.dumps(_anthropic_body()), headers), "anthropic") is None


def test_headers_text_and_json_failures_are_tolerated():
    h, logs = _ns()

    class BadHeaders:
        def get(self, *args):
            raise RuntimeError("bad headers")

    assert mod.stream_native_json_fallback(h, _Resp(_json.dumps(_anthropic_body()), BadHeaders()), "anthropic")["ok"]
    assert mod.stream_native_json_fallback(h, types.SimpleNamespace(headers={}), "anthropic") is None
    assert logs == ["PROVIDER_NONSTREAM_FALLBACK_V1: model= provider="]


@pytest.mark.parametrize("body", [{}, {"content": []}, {"content": [{"type": "text", "text": ""}]}])
def test_valid_native_json_without_content_returns_none(body):
    h, _ = _ns()
    assert mod.stream_native_json_fallback(h, _Resp(_json.dumps(body)), "anthropic") is None


def test_callbacks_errors_are_swallowed_and_log_failure_is_swallowed():
    logs = []

    def bad_log(message):
        logs.append(message)
        raise RuntimeError("no log")

    h = types.SimpleNamespace(_native_usage_openai=_usage, json=_json, log=bad_log)

    def boom(_value):
        raise ValueError("callback")

    out = mod.stream_native_json_fallback(
        h, _Resp(_json.dumps(_anthropic_body())), "anthropic", on_content=boom, on_reason=boom,
    )
    assert out["ok"] is True
    assert logs == ["PROVIDER_NONSTREAM_FALLBACK_V1: model= provider="]


def test_custom_namespace_dependencies_and_usage_shape():
    calls = []

    class FakeJson:
        @staticmethod
        def loads(text):
            calls.append(text)
            return {"content": [{"type": "text", "text": "x"}], "usage": {"input_tokens": 9}}

    usage_calls = []
    h = types.SimpleNamespace(
        _native_usage_openai=lambda value: usage_calls.append(value) or {"normalized": True},
        json=FakeJson,
        log=lambda _message: None,
    )
    out = mod.stream_native_json_fallback(h, _Resp(" native json "), "anthropic")
    assert calls == ["native json"]
    assert usage_calls == [{"input_tokens": 9, "output_tokens": 0, "cache_read_input_tokens": 0}]
    assert out["usage"] == {"normalized": True}


def test_wrapper_defaults_and_keyword_forwarding(monkeypatch):
    seen = {}

    def fake(h, r, kind, **kwargs):
        seen.update(h=h, r=r, kind=kind, kwargs=kwargs)
        return "sentinel"

    monkeypatch.setattr(g, "_stream_native_json_fallback_core", fake)
    response = _Resp("")
    assert g._stream_native_json_fallback(response, "") == "sentinel"
    assert seen == {
        "h": g, "r": response, "kind": "",
        "kwargs": {"model": "", "provider": "", "on_content": None, "on_reason": None},
    }

    cb1, cb2 = (lambda value: value), (lambda value: value)
    g._stream_native_json_fallback(response, "anthropic", "m", "p", cb1, cb2)
    assert seen["kwargs"] == {"model": "m", "provider": "p", "on_content": cb1, "on_reason": cb2}

    g._stream_native_json_fallback(response, kind="gemini", model="kw-m", provider="kw-p",
                                   on_content=cb1, on_reason=cb2)
    assert seen["kind"] == "gemini"
    assert seen["kwargs"] == {"model": "kw-m", "provider": "kw-p", "on_content": cb1, "on_reason": cb2}


def test_wrapper_core_is_module_function():
    assert g._stream_native_json_fallback_core is mod.stream_native_json_fallback
