# -*- coding: utf-8 -*-
"""Offline tests for gama_provider_adapters (pure stdlib, no network)."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import gama_provider_adapters as pa  # noqa: E402


# ---------------------------------------------------------------------------
# adapter_kind
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "prov, expected",
    [
        ({"api": "anthropic"}, "anthropic"),
        ({"api": "Anthropic"}, "anthropic"),
        ({"api": "  CLAUDE "}, "anthropic"),
        ({"kind": "claude"}, "anthropic"),
        ({"api": "gemini"}, "gemini"),
        ({"api": "Google"}, "gemini"),
        ({"kind": "gemini"}, "gemini"),
        ({"api": "no-tools"}, "openai"),
        ({"api": "openai"}, "openai"),
        ({"api": None}, "openai"),
        ({"api": ""}, "openai"),
        ({}, "openai"),
        ({"api": "unknown-x"}, "openai"),
        ({"kind": "no-tools", "api": "gemini"}, "gemini"),
        (None, "openai"),
    ],
)
def test_adapter_kind(prov, expected):
    assert pa.adapter_kind(prov) == expected


# ---------------------------------------------------------------------------
# build_request — Anthropic
# ---------------------------------------------------------------------------


def test_anthropic_url_variants():
    url, _, _ = pa.build_request("anthropic", "https://api.anthropic.com", "claude-x", [])
    assert url == "https://api.anthropic.com/v1/messages"
    url, _, _ = pa.build_request("anthropic", "https://api.anthropic.com/", "claude-x", [])
    assert url == "https://api.anthropic.com/v1/messages"
    url, _, _ = pa.build_request("anthropic", "https://proxy.local/v1", "claude-x", [])
    assert url == "https://proxy.local/v1/messages"
    url, _, _ = pa.build_request("anthropic", "https://proxy.local/v1/", "claude-x", [])
    assert url == "https://proxy.local/v1/messages"


def test_anthropic_golden_basic():
    msgs = [
        {"role": "system", "content": "You are terse."},
        {"role": "user", "content": "Hello"},
    ]
    url, body, headers = pa.build_request(
        "anthropic",
        "https://api.anthropic.com",
        "claude-sonnet-4",
        msgs,
        max_tokens=1024,
        temperature=0.2,
        key="sk-ant-validsecret123456",
        stream=True,
    )
    assert url == "https://api.anthropic.com/v1/messages"
    assert body == {
        "model": "claude-sonnet-4",
        "max_tokens": 1024,
        "system": "You are terse.",
        "messages": [{"role": "user", "content": "Hello"}],
        "temperature": 0.2,
        "stream": True,
    }
    assert headers == {
        "content-type": "application/json",
        "anthropic-version": "2023-06-01",
        "x-api-key": "sk-ant-validsecret123456",
    }


def test_anthropic_defaults_and_no_system_key():
    _, body, headers = pa.build_request("anthropic", "", "claude-x", [{"role": "user", "content": "hi"}])
    assert body["max_tokens"] == 4096
    assert body["stream"] is False
    assert "system" not in body
    assert "temperature" not in body
    assert "tools" not in body
    assert "tool_choice" not in body
    assert "x-api-key" not in headers


def test_anthropic_system_lift_multiple():
    msgs = [
        {"role": "system", "content": "S1"},
        {"role": "developer", "content": "S2"},
        {"role": "user", "content": "hi"},
    ]
    _, body, _ = pa.build_request("anthropic", "https://a", "m", msgs)
    assert body["system"] == "S1\n\nS2"
    assert all(m["role"] != "system" for m in body["messages"])
    assert body["messages"] == [{"role": "user", "content": "hi"}]


def test_anthropic_tool_call_conversion_and_tool_result():
    msgs = [
        {"role": "system", "content": "sys"},
        {"role": "user", "content": "weather in Paris?"},
        {
            "role": "assistant",
            "content": "Let me check.",
            "tool_calls": [
                {
                    "id": "toolu_1",
                    "type": "function",
                    "function": {"name": "get_weather", "arguments": '{"city": "Paris", "days": 2}'},
                },
                {
                    "id": "toolu_2",
                    "type": "function",
                    "function": {"name": "broken_json", "arguments": "{not json"},
                },
            ],
        },
        {"role": "tool", "tool_call_id": "toolu_1", "content": "sunny 21C"},
        {"role": "tool", "tool_call_id": "toolu_2", "content": "bad"},
        {"role": "user", "content": "thanks"},
    ]
    _, body, _ = pa.build_request("anthropic", "https://a", "claude-x", msgs)
    out = body["messages"]
    assert [m["role"] for m in out] == ["user", "assistant", "user"]
    assert out[0] == {"role": "user", "content": "weather in Paris?"}
    assert out[1]["content"] == [
        {"type": "text", "text": "Let me check."},
        {"type": "tool_use", "id": "toolu_1", "name": "get_weather", "input": {"city": "Paris", "days": 2}},
        {"type": "tool_use", "id": "toolu_2", "name": "broken_json", "input": {}},
    ]
    # two tool results + trailing user text merged into one user message
    assert out[2]["content"] == [
        {"type": "tool_result", "tool_use_id": "toolu_1", "content": "sunny 21C"},
        {"type": "tool_result", "tool_use_id": "toolu_2", "content": "bad"},
        {"type": "text", "text": "thanks"},
    ]


def test_anthropic_merge_consecutive_same_role():
    msgs = [
        {"role": "user", "content": "a"},
        {"role": "user", "content": "b"},
        {"role": "assistant", "content": "c"},
        {"role": "assistant", "content": "d"},
        {"role": "user", "content": "e"},
    ]
    _, body, _ = pa.build_request("anthropic", "https://a", "m", msgs)
    out = body["messages"]
    assert [m["role"] for m in out] == ["user", "assistant", "user"]
    assert out[0]["content"] == "a\nb"
    assert out[1]["content"] == "c\nd"
    assert out[2]["content"] == "e"


def test_anthropic_tools_mapping_and_tool_choice():
    tools = [
        {
            "type": "function",
            "function": {
                "name": "get_weather",
                "description": "Weather lookup",
                "parameters": {"type": "object", "properties": {"city": {"type": "string"}}, "required": ["city"]},
            },
        },
        {"name": "flat_tool", "description": "flat", "input_schema": {"type": "object", "properties": {}}},
    ]
    _, body, _ = pa.build_request(
        "anthropic", "https://a", "m", [{"role": "user", "content": "x"}],
        tools=tools, tool_choice="auto",
    )
    assert body["tools"] == [
        {
            "name": "get_weather",
            "description": "Weather lookup",
            "input_schema": {"type": "object", "properties": {"city": {"type": "string"}}, "required": ["city"]},
        },
        {"name": "flat_tool", "description": "flat", "input_schema": {"type": "object", "properties": {}}},
    ]
    assert body["tool_choice"] == {"type": "auto"}

    for tc, expected in [
        ("auto", {"type": "auto"}),
        ("any", {"type": "any"}),
        ("required", {"type": "any"}),
        ("none", {"type": "none"}),
        ("get_weather", {"type": "tool", "name": "get_weather"}),
        ({"type": "function", "function": {"name": "get_weather"}}, {"type": "tool", "name": "get_weather"}),
        ({"type": "tool", "name": "flat_tool"}, {"type": "tool", "name": "flat_tool"}),
        ({"type": "any"}, {"type": "any"}),
    ]:
        _, b, _ = pa.build_request("anthropic", "https://a", "m", [{"role": "user", "content": "x"}], tool_choice=tc)
        assert b["tool_choice"] == expected, (tc, b.get("tool_choice"))


@pytest.mark.parametrize("badkey", ["", None, "none", "NONE", "null", "vertex", "gemini", "ollama", "worker", "  "])
def test_anthropic_placeholder_key_skipped(badkey):
    _, _, headers = pa.build_request("anthropic", "https://a", "m", [], key=badkey)
    assert "x-api-key" not in headers
    assert "authorization" not in {k.lower() for k in headers}


# ---------------------------------------------------------------------------
# build_request — Gemini
# ---------------------------------------------------------------------------


def test_gemini_url_variants_and_no_key_in_url():
    url, body, headers = pa.build_request(
        "gemini", "https://generativelanguage.googleapis.com", "gemini-2.5-flash",
        [{"role": "user", "content": "hi"}], key="AIzaSySuperSecretKey1234567890",
    )
    assert url == "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent"
    assert "key" not in url.lower() and "AIza" not in url
    assert headers["x-goog-api-key"] == "AIzaSySuperSecretKey1234567890"
    assert headers["content-type"] == "application/json"
    assert "systemInstruction" not in body
    assert "generationConfig" not in body

    url2, _, _ = pa.build_request(
        "gemini", "https://proxy.local/v1beta/", "models/gemini-2.5-flash",
        [{"role": "user", "content": "hi"}], stream=True,
    )
    assert url2 == "https://proxy.local/v1beta/models/gemini-2.5-flash:streamGenerateContent?alt=sse"
    assert "AIza" not in url2


@pytest.mark.parametrize("badkey", ["", None, "none", "null", "vertex", "gemini", "ollama", "worker"])
def test_gemini_placeholder_key_skipped(badkey):
    url, _, headers = pa.build_request("gemini", "https://g", "m", [], key=badkey)
    assert "x-goog-api-key" not in headers
    assert "key=" not in url.lower()


def test_gemini_request_shape_tools_and_tool_result():
    msgs = [
        {"role": "system", "content": "Be brief."},
        {"role": "system", "content": "Use tools."},
        {"role": "user", "content": "weather?"},
        {"role": "user", "content": "in Paris please"},
        {
            "role": "assistant",
            "content": "Checking.",
            "tool_calls": [
                {
                    "id": "call_abc",
                    "type": "function",
                    "function": {"name": "get_weather", "arguments": '{"city":"Paris"}'},
                }
            ],
        },
        {"role": "tool", "tool_call_id": "call_abc", "content": "sunny"},
    ]
    tools = [
        {
            "type": "function",
            "function": {
                "name": "get_weather",
                "description": "Weather",
                "parameters": {"type": "object", "properties": {"city": {"type": "string"}}},
            },
        }
    ]
    url, body, _ = pa.build_request(
        "gemini", "https://g.example", "gemini-2.5-pro", msgs,
        tools=tools, tool_choice="required", max_tokens=512, temperature=0.0,
    )
    assert url == "https://g.example/v1beta/models/gemini-2.5-pro:generateContent"
    assert body["systemInstruction"] == {"parts": [{"text": "Be brief.\n\nUse tools."}]}
    assert body["contents"] == [
        {"role": "user", "parts": [{"text": "weather?"}, {"text": "in Paris please"}]},
        {
            "role": "model",
            "parts": [
                {"text": "Checking."},
                {"functionCall": {"name": "get_weather", "args": {"city": "Paris"}}},
            ],
        },
        {
            "role": "user",
            "parts": [
                {"functionResponse": {"name": "get_weather", "response": {"content": "sunny"}}}
            ],
        },
    ]
    assert body["tools"] == [
        {
            "functionDeclarations": [
                {
                    "name": "get_weather",
                    "description": "Weather",
                    "parameters": {"type": "object", "properties": {"city": {"type": "string"}}},
                }
            ]
        }
    ]
    assert body["toolConfig"] == {"functionCallingConfig": {"mode": "ANY"}}
    assert body["generationConfig"] == {"maxOutputTokens": 512, "temperature": 0.0}


def test_gemini_merge_consecutive_same_role():
    msgs = [
        {"role": "user", "content": "a"},
        {"role": "user", "content": "b"},
        {"role": "assistant", "content": "c"},
        {"role": "assistant", "content": "d"},
    ]
    _, body, _ = pa.build_request("gemini", "https://g", "m", msgs)
    assert body["contents"] == [
        {"role": "user", "parts": [{"text": "a"}, {"text": "b"}]},
        {"role": "model", "parts": [{"text": "c"}, {"text": "d"}]},
    ]


def test_gemini_tool_choice_mapping():
    base_msgs = [{"role": "user", "content": "x"}]
    cases = [
        ("auto", {"functionCallingConfig": {"mode": "AUTO"}}),
        ("any", {"functionCallingConfig": {"mode": "ANY"}}),
        ("required", {"functionCallingConfig": {"mode": "ANY"}}),
        ("none", {"functionCallingConfig": {"mode": "NONE"}}),
        ("get_weather", {"functionCallingConfig": {"mode": "ANY", "allowedFunctionNames": ["get_weather"]}}),
        ({"type": "function", "function": {"name": "get_weather"}},
         {"functionCallingConfig": {"mode": "ANY", "allowedFunctionNames": ["get_weather"]}}),
        ({"type": "none"}, {"functionCallingConfig": {"mode": "NONE"}}),
    ]
    for tc, expected in cases:
        _, body, _ = pa.build_request("gemini", "https://g", "m", base_msgs, tool_choice=tc)
        assert body["toolConfig"] == expected, (tc, body.get("toolConfig"))


def test_gemini_tool_response_json_parsed_when_object():
    msgs = [
        {"role": "user", "content": "q"},
        {"role": "assistant", "tool_calls": [
            {"id": "call_1", "type": "function", "function": {"name": "lookup", "arguments": "{}"}}
        ]},
        {"role": "tool", "tool_call_id": "call_1", "content": '{"temp": 21, "unit": "C"}'},
    ]
    _, body, _ = pa.build_request("gemini", "https://g", "m", msgs)
    fr = body["contents"][-1]["parts"][0]["functionResponse"]
    assert fr == {"name": "lookup", "response": {"temp": 21, "unit": "C"}}


# ---------------------------------------------------------------------------
# parse_response
# ---------------------------------------------------------------------------


def test_parse_openai_text_usage_finish():
    obj = {
        "choices": [{"message": {"role": "assistant", "content": "hi there"}, "finish_reason": "stop"}],
        "usage": {"prompt_tokens": 7, "completion_tokens": 3, "total_tokens": 10},
    }
    msg, usage, fr = pa.parse_response("openai", obj)
    assert msg == {"role": "assistant", "content": "hi there"}
    assert usage == {"prompt_tokens": 7, "completion_tokens": 3, "total_tokens": 10}
    assert fr == "stop"


def test_parse_openai_tool_calls_and_reasoning():
    obj = {
        "choices": [{
            "message": {
                "role": "assistant",
                "content": None,
                "reasoning_content": "thinking...",
                "tool_calls": [
                    {"id": "c1", "type": "function", "function": {"name": "f", "arguments": '{"a":1}'}},
                    {"type": "function", "function": {"name": "g", "arguments": {"b": 2}}},
                ],
            },
            "finish_reason": "tool_calls",
        }],
        "usage": {"prompt_tokens": 1, "completion_tokens": 2, "total_tokens": 3},
    }
    msg, usage, fr = pa.parse_response("openai", obj)
    assert msg["content"] == ""
    assert msg["reasoning_content"] == "thinking..."
    assert msg["tool_calls"][0] == {
        "id": "c1", "type": "function", "function": {"name": "f", "arguments": '{"a":1}'}
    }
    assert msg["tool_calls"][1]["id"] == "call_2"
    assert json.loads(msg["tool_calls"][1]["function"]["arguments"]) == {"b": 2}
    assert fr == "tool_calls"


def test_parse_anthropic_text_tool_thinking_usage():
    obj = {
        "id": "msg_1",
        "type": "message",
        "role": "assistant",
        "content": [
            {"type": "thinking", "thinking": "let me think"},
            {"type": "text", "text": "Hello "},
            {"type": "text", "text": "world"},
            {"type": "tool_use", "id": "toolu_9", "name": "get_weather", "input": {"city": "Paris"}},
            {"type": "tool_use", "name": "second", "input": {"x": 1}},
        ],
        "stop_reason": "tool_use",
        "usage": {"input_tokens": 12, "output_tokens": 34, "cache_read_input_tokens": 5},
    }
    msg, usage, fr = pa.parse_response("anthropic", obj)
    assert msg["content"] == "Hello world"
    assert msg["reasoning_content"] == "let me think"
    assert msg["tool_calls"][0] == {
        "id": "toolu_9", "type": "function",
        "function": {"name": "get_weather", "arguments": '{"city": "Paris"}'},
    }
    assert msg["tool_calls"][1]["id"] == "call_2"
    assert json.loads(msg["tool_calls"][1]["function"]["arguments"]) == {"x": 1}
    assert usage == {"input_tokens": 12, "output_tokens": 34, "cache_read_input_tokens": 5}
    assert fr == "tool_calls"


@pytest.mark.parametrize(
    "stop_reason, expected",
    [("end_turn", "stop"), ("stop_sequence", "stop"), ("max_tokens", "length"), ("tool_use", "tool_calls")],
)
def test_parse_anthropic_finish_mapping(stop_reason, expected):
    msg, usage, fr = pa.parse_response("anthropic", {"content": [{"type": "text", "text": "x"}], "stop_reason": stop_reason})
    assert fr == expected
    assert msg["content"] == "x"


def test_parse_gemini_text_usage_finish():
    obj = {
        "candidates": [{
            "content": {"role": "model", "parts": [{"text": "Hi "}, {"text": "there"}]},
            "finishReason": "STOP",
        }],
        "usageMetadata": {"promptTokenCount": 11, "candidatesTokenCount": 4, "totalTokenCount": 15},
    }
    msg, usage, fr = pa.parse_response("gemini", obj)
    assert msg == {"role": "assistant", "content": "Hi there"}
    assert usage["promptTokenCount"] == 11
    assert usage["candidatesTokenCount"] == 4
    assert fr == "stop"


def test_parse_gemini_function_call_stop_maps_to_tool_calls():
    obj = {
        "candidates": [{
            "content": {
                "role": "model",
                "parts": [
                    {"text": "calling"},
                    {"functionCall": {"name": "get_weather", "args": {"city": "Paris"}}},
                    {"functionCall": {"id": "fc_2", "name": "other", "args": {}}},
                ],
            },
            "finishReason": "STOP",
        }],
        "usageMetadata": {"promptTokenCount": 5, "candidatesTokenCount": 6},
    }
    msg, usage, fr = pa.parse_response("gemini", obj)
    assert msg["content"] == "calling"
    assert msg["tool_calls"][0]["id"] == "call_1"
    assert msg["tool_calls"][0]["type"] == "function"
    assert msg["tool_calls"][0]["function"]["name"] == "get_weather"
    assert json.loads(msg["tool_calls"][0]["function"]["arguments"]) == {"city": "Paris"}
    assert msg["tool_calls"][1]["id"] == "fc_2"
    assert fr == "tool_calls"


def test_parse_gemini_tool_calls_finish_and_max_tokens():
    obj = {
        "candidates": [{
            "content": {"parts": [{"functionCall": {"name": "f", "args": {}}}]},
            "finishReason": "TOOL_CALLS",
        }],
        "usageMetadata": {"promptTokenCount": 1, "candidatesTokenCount": 2},
    }
    _, _, fr = pa.parse_response("gemini", obj)
    assert fr == "tool_calls"
    _, _, fr2 = pa.parse_response(
        "gemini",
        {"candidates": [{"content": {"parts": [{"text": "cut"}]}, "finishReason": "MAX_TOKENS"}]},
    )
    assert fr2 == "length"


def test_parse_gemini_thought_part_as_reason():
    obj = {
        "candidates": [{
            "content": {"parts": [{"text": "hmm", "thought": True}, {"text": "answer"}]},
            "finishReason": "STOP",
        }]
    }
    msg, _, _ = pa.parse_response("gemini", obj)
    assert msg["content"] == "answer"
    assert msg["reasoning_content"] == "hmm"


@pytest.mark.parametrize("bad", [None, {}, [], "garbage", {"content": None}, {"choices": []}, {"candidates": []}])
def test_parse_response_malformed_safe(bad):
    for kind in ("openai", "anthropic", "gemini"):
        msg, usage, fr = pa.parse_response(kind, bad)
        assert isinstance(msg, dict)
        assert msg.get("role") == "assistant"
        assert isinstance(msg.get("content"), str)
        assert isinstance(usage, dict)


# ---------------------------------------------------------------------------
# StreamParser — Anthropic
# ---------------------------------------------------------------------------


def _anthropic_stream_lines():
    return [
        "event: message_start",
        'data: {"type":"message_start","message":{"id":"msg_1","usage":{"input_tokens":25,"cache_read_input_tokens":3}}}',
        "",
        ": keep-alive comment",
        "",
        "event: content_block_start",
        'data: {"type":"content_block_start","index":0,"content_block":{"type":"thinking","thinking":""}}',
        "event: content_block_delta",
        'data: {"type":"content_block_delta","index":0,"delta":{"type":"thinking_delta","thinking":"Hmm "}}',
        'data: {"type":"content_block_delta","index":0,"delta":{"type":"thinking_delta","thinking":"ok"}}',
        "event: content_block_stop",
        'data: {"type":"content_block_stop","index":0}',
        "event: content_block_start",
        'data: {"type":"content_block_start","index":1,"content_block":{"type":"text","text":""}}',
        "event: content_block_delta",
        'data: {"type":"content_block_delta","index":1,"delta":{"type":"text_delta","text":"Hello"}}',
        'data: {"type":"content_block_delta","index":1,"delta":{"type":"text_delta","text":" world"}}',
        "event: content_block_stop",
        'data: {"type":"content_block_stop","index":1}',
        "event: content_block_start",
        'data: {"type":"content_block_start","index":2,"content_block":{"type":"tool_use","id":"toolu_1","name":"get_weather","input":{}}}',
        "event: content_block_delta",
        'data: {"type":"content_block_delta","index":2,"delta":{"type":"input_json_delta","partial_json":"{\\"city\\":"}}',
        'data: {"type":"content_block_delta","index":2,"delta":{"type":"input_json_delta","partial_json":"\\"Paris\\"}"}}',
        "event: content_block_stop",
        'data: {"type":"content_block_stop","index":2}',
        "event: message_delta",
        'data: {"type":"message_delta","delta":{"stop_reason":"tool_use"},"usage":{"output_tokens":17}}',
        "event: message_stop",
        'data: {"type":"message_stop"}',
    ]


def test_anthropic_stream_events_and_assembly():
    p = pa.StreamParser("anthropic")
    events = []
    for line in _anthropic_stream_lines():
        events.extend(p.feed(line + "\n"))
    events.extend(p.end())

    assert ("content", "Hello") in events
    assert ("content", " world") in events
    assert ("reason", "Hmm ") in events
    assert ("reason", "ok") in events

    # usage accumulated (input from message_start, output from message_delta)
    usage = {}
    for ev in events:
        if ev[0] == "usage":
            usage.update(ev[1])
    assert usage["input_tokens"] == 25
    assert usage["output_tokens"] == 17

    finishes = [e[1] for e in events if e[0] == "finish"]
    assert finishes == ["tool_calls"]
    assert events.count(("done",)) == 1

    # tool json assembly from delta fragments
    tool_events = [e for e in events if e[0] == "tool"]
    assert tool_events[0] == ("tool", 2, "toolu_1", "get_weather", "")
    assembled = "".join(e[4] for e in tool_events if e[3] == "get_weather")
    assert json.loads(assembled) == {"city": "Paris"}


def test_anthropic_stream_line_by_line_without_newlines_and_crlf():
    p = pa.StreamParser("claude")
    events = []
    for line in _anthropic_stream_lines():
        events.extend(p.feed(line))  # no trailing newline per line
    events.extend(p.end())
    assert ("content", "Hello") in events
    assert ("content", " world") in events
    assert events.count(("done",)) == 1

    p2 = pa.StreamParser("anthropic")
    raw = "\r\n".join(_anthropic_stream_lines()) + "\r\n"
    ev2 = []
    # feed in small chunks splitting inside JSON lines
    for i in range(0, len(raw), 7):
        ev2.extend(p2.feed(raw[i:i + 7]))
    ev2.extend(p2.end())
    assert ("content", "Hello") in ev2
    assert ("content", " world") in ev2
    assert ("finish", "tool_calls") in ev2
    assert ev2.count(("done",)) == 1


def test_anthropic_stream_error_and_malformed():
    p = pa.StreamParser("anthropic")
    ev = []
    ev.extend(p.feed("event: error\n"))
    ev.extend(p.feed('data: {"type":"error","error":{"type":"overloaded_error","message":"Overloaded sk-secret1234567890"}}\n'))
    assert any(e[0] == "error" for e in ev)
    err = [e[1] for e in ev if e[0] == "error"][0]
    assert "Overloaded" in err
    assert "sk-secret1234567890" not in err
    p.end()

    p2 = pa.StreamParser("anthropic")
    ev2 = p2.feed("data: {broken json\n")
    assert ev2 and ev2[0][0] == "error"
    ev2b = p2.end()
    assert ev2b == [("done",)]  # done emitted once by end()


# ---------------------------------------------------------------------------
# StreamParser — Gemini
# ---------------------------------------------------------------------------


def test_gemini_sse_stream_text_tool_usage_finish_done():
    lines = [
        "data: " + json.dumps({"candidates": [{"content": {"role": "model", "parts": [{"text": "Hi "}]}}]}),
        "",
        "data: " + json.dumps({"candidates": [{"content": {"role": "model", "parts": [
            {"text": "there", "thought": True},
            {"text": " world"},
        ]}}]}),
        "data: " + json.dumps({"candidates": [{"content": {"role": "model", "parts": [
            {"functionCall": {"name": "get_weather", "args": {"city": "Paris"}}}
        ]}, "finishReason": "STOP"}], "usageMetadata": {"promptTokenCount": 9, "candidatesTokenCount": 4}}),
        "data: " + json.dumps({"candidates": [{"content": {"role": "model", "parts": [{"functionCall": {"name": "second", "args": {}}}]}, "finishReason": "TOOL_CALLS"}]}),
        "",
        ": comment",
        "data: [DONE]",
    ]
    p = pa.StreamParser("gemini")
    events = []
    for line in lines:
        events.extend(p.feed(line + "\n"))
    assert p.end() == []  # [DONE] already emitted done

    assert ("content", "Hi ") in events
    assert ("content", " world") in events
    assert ("reason", "there") in events
    tools = [e for e in events if e[0] == "tool"]
    assert tools == [
        ("tool", 0, "call_1", "get_weather", '{"city": "Paris"}'),
        ("tool", 1, "call_2", "second", "{}"),
    ]
    assert ("finish", "tool_calls") in events
    usage = {}
    for e in events:
        if e[0] == "usage":
            usage.update(e[1])
    assert usage["promptTokenCount"] == 9
    assert usage["candidatesTokenCount"] == 4
    assert events.count(("done",)) == 1


def test_gemini_stream_plain_stop_and_end_done():
    p = pa.StreamParser("google")
    ev = []
    ev.extend(p.feed('data: {"candidates":[{"content":{"parts":[{"text":"done"}]},"finishReason":"STOP"}]}\n'))
    assert ("content", "done") in ev
    assert ("finish", "stop") in ev
    ev.extend(p.end())
    assert ev[-1] == ("done",)


def test_gemini_stream_malformed_and_error_payload():
    p = pa.StreamParser("gemini")
    ev = p.feed('data: {"error": {"code": 429, "message": "quota exceeded with key sk-abcdefgh12345678"}}\n')
    assert ev[0][0] == "error"
    assert "quota exceeded" in ev[0][1]
    assert "sk-abcdefgh12345678" not in ev[0][1]

    p2 = pa.StreamParser("gemini")
    assert p2.feed("data: not-json\n")[0][0] == "error"
    assert p2.end() == [("done",)]


def test_openai_stream_parser_bonus():
    p = pa.StreamParser("openai")
    ev = []
    ev.extend(p.feed('data: {"choices":[{"delta":{"reasoning_content":"r","content":"c"}}]}\n'))
    ev.extend(p.feed('data: {"choices":[{"delta":{"tool_calls":[{"index":0,"id":"call_9","function":{"name":"f","arguments":"{\\"a\\":"}}]}}]}\n'))
    ev.extend(p.feed('data: {"choices":[{"delta":{"tool_calls":[{"index":0,"function":{"arguments":"1}"}}]},"finish_reason":"tool_calls"}],"usage":{"prompt_tokens":1,"completion_tokens":2}}\n'))
    ev.extend(p.feed("data: [DONE]\n"))
    assert ("reason", "r") in ev
    assert ("content", "c") in ev
    tools = [e for e in ev if e[0] == "tool"]
    assert tools[0][1:4] == (0, "call_9", "f")
    assert json.loads("".join(t[4] for t in tools)) == {"a": 1}
    assert ("finish", "tool_calls") in ev
    assert ("usage", {"prompt_tokens": 1, "completion_tokens": 2}) in ev
    assert ("done",) in ev
    assert p.end() == []


# ---------------------------------------------------------------------------
# scrub
# ---------------------------------------------------------------------------


def test_scrub_sk_and_bearer_and_key_values():
    text = (
        "calling with sk-ant-api03-ABCDEF1234567890 and Bearer eyJhbGciOiJIUzI1NiJ9.payload.sig\n"
        "api_key=supersecretvalue123 [redact-me]\n"
        '{"api_key": "sk-live-abcdef1234567890", "max_tokens": 100, "model": "claude-x"}\n'
        "x-api-key: vertex\n"
        "x-goog-api-key: AIzaSyA1234567890abcdefghijklmnop\n"
        "https://generativelanguage.googleapis.com/v1beta/models/m:generateContent?key=AIzaSyA1234567890abcdefghijklmnop"
    )
    out = pa.scrub(text)
    for secret in (
        "sk-ant-api03-ABCDEF1234567890",
        "eyJhbGciOiJIUzI1NiJ9.payload.sig",
        "supersecretvalue123",
        "sk-live-abcdef1234567890",
        "AIzaSyA1234567890abcdefghijklmnop",
    ):
        assert secret not in out
    assert "[REDACTED]" in out
    assert "max_tokens" in out and "100" in out  # non-secret untouched
    assert "claude-x" in out


def test_scrub_authorization_header_keeps_shape():
    out = pa.scrub("Authorization: Bearer tok-abcdef1234567890")
    assert "tok-abcdef1234567890" not in out
    assert "[REDACTED]" in out
    out2 = pa.scrub("authorization=some-api-secret-12345")
    assert "some-api-secret-12345" not in out2


def test_scrub_url_credentials_and_private_key_and_env_name():
    key_block = "-----BEGIN RSA PRIVATE KEY-----\nMIIEowIBAAKCAQEA1234567890\n-----END RSA PRIVATE KEY-----"
    out = pa.scrub(key_block)
    assert "MIIEowIBAAKCAQEA1234567890" not in out
    assert "[REDACTED]" in out
    out2 = pa.scrub("postgres://user:topsecretpass@db.local:5432/app")
    assert "topsecretpass" not in out2
    assert "db.local" in out2
    out3 = pa.scrub("password=hunter2 secret: abcdef123")
    assert "hunter2" not in out3
    assert "abcdef123" not in out3


def test_scrub_recursive_and_plain_unchanged():
    assert pa.scrub("hello world, no secrets here") == "hello world, no secrets here"
    assert pa.scrub("") == ""
    assert pa.scrub(None) is None
    assert pa.scrub(42) == 42
    obj = {"headers": {"x-api-key": "plainsecretvalue"}, "note": "Bearer abcdef123456", "list": ["sk-1234567890abcdef", 5]}
    out = pa.scrub(obj)
    assert out["headers"]["x-api-key"] == "[REDACTED]"
    assert "abcdef123456" not in out["note"]
    assert out["list"][0] == "[REDACTED]"
    assert out["list"][1] == 5


def test_module_pure_stdlib_no_harness_import():
    src = Path(pa.__file__).read_text(encoding="utf-8")
    assert "import gama_harness" not in src
    assert "from gama_harness" not in src
    assert "urllib.request" not in src
    assert "print(" not in src
