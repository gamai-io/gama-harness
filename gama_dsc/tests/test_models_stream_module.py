"""Offline characterization tests for gama_models_stream and the harness wrapper."""
import contextvars
import json
import os
import re
import time
import types

import pytest

import gama_models_stream as ms
import gama_harness as g


class FakeResp:
    def __init__(self, lines=(), status=200, text=""):
        self.lines = list(lines)
        self.status_code = status
        self.text = text
        self.closed = False

    def iter_lines(self, decode_unicode=True):
        for ln in self.lines:
            yield ln

    def close(self):
        self.closed = True


def sse(obj):
    return "data: " + json.dumps(obj)


def delta(**dl):
    return sse({"choices": [{"delta": dl}]})


def _ns(resp=None, **over):
    calls = {"post": [], "events": [], "usage": [], "logs": [], "opts": [], "effort": []}
    sid = contextvars.ContextVar("sid", default="")
    if resp is None:
        resp = FakeResp([delta(content="hi"), "data: [DONE]"])

    def post(url, body, headers, to):
        calls["post"].append((url, body, headers, to))
        r = resp.pop(0) if isinstance(resp, list) else resp
        if isinstance(r, Exception):
            raise r
        return r

    h = types.SimpleNamespace(
        _CUR_SID_V=sid,
        _collapse_system_messages=lambda m, base="", name="", model="": (list(m), False),
        _cost_usd_for=lambda m, p, c: (0.5, 0),
        _cur_sid_now=lambda: "sess",
        _fix_mojibake=lambda s: s,
        _llm_apply_effort=lambda b, base, m: calls["effort"].append((base, m)),
        _llm_apply_opts=lambda b, t, s, default_temp=None: (
            calls["opts"].append((t, s, default_temp)), b.update({"temperature": t if t is not None else default_temp}))[0],
        _llm_post_stream=post,
        _local_tools_compact=lambda t: [{"compact": True}],
        _prompt_cache_apply=lambda b, base, m, msgs, tl: b,
        _provider_name_or_base_is_local=lambda base, prov, m: "localhost" in base,
        _reason_from_payload=lambda d: d.get("reasoning_content") or "",
        _steer_pending=lambda s: False,
        _stop_flagged=lambda s: False,
        _stop_gen_get=lambda s: 0,
        _stream_json_fallback=lambda r, a, p, oc, orr: None,
        _trim_messages_for_local=lambda m, max_chars=0: m,
        _usage_add=lambda j, model=None: calls["usage"].append((j, model)),
        emit_event=lambda e: calls["events"].append(e),
        json=json,
        log=lambda *a, **k: calls["logs"].append(a),
        os=os,
        stop_requested=lambda s: False,
        time=time,
        re=re,
    )
    for k, v in over.items():
        setattr(h, k, v)
    h.calls = calls
    return h


RM = {"base": "https://api.example.com/v1/", "model": "m-actual", "provider": "prov", "key": "K"}
MSGS = [{"role": "user", "content": "x"}]


def run(h, rm=RM, **kw):
    return ms.models_map_stream_once(h, rm, "req-model", MSGS, **kw)


def test_invalid_rm_returns_none():
    h = _ns()
    assert run(h, rm=None) is None
    assert run(h, rm="str") is None
    assert run(h, rm={"model": "m"}) is None
    assert run(h, rm={"base": ""}) is None
    assert h.calls["post"] == []


def test_timeout_clamp_and_default(monkeypatch):
    monkeypatch.setenv("GAMA_LLM_MAX_TIMEOUT", "100")
    h = _ns()
    run(h, timeout=500)
    assert h.calls["post"][0][3] == (10, 100.0)
    h = _ns()
    run(h, timeout=20)
    assert h.calls["post"][0][3] == (10, 20.0)
    h = _ns()
    run(h, timeout=None)
    assert h.calls["post"][0][3] == (10, 65.0)
    h = _ns()
    run(h, timeout="bad")
    assert h.calls["post"][0][3] == (10, 45)


def test_body_headers_remote(monkeypatch):
    h = _ns()
    tools = [{"type": "function", "function": {"name": "t"}}]
    r = run(h, tools=tools, temperature=0.7, seed=3)
    url, body, headers, _ = h.calls["post"][0]
    assert url == "https://api.example.com/v1/chat/completions"
    assert body["model"] == "m-actual" and body["stream"] is True
    assert body["stream_options"] == {"include_usage": True}
    assert body["tools"] == tools and body["tool_choice"] == "auto"
    assert body["temperature"] == 0.7
    assert h.calls["opts"] == [(0.7, 3, 0.2)]
    assert h.calls["effort"] == [("https://api.example.com/v1", "m-actual")]
    assert headers["Authorization"] == "Bearer K"
    assert "x-opencode-session" not in headers
    assert r["ok"] and r["requested"] == "req-model" and r["model"] == "m-actual"


def test_body_explicit_tool_choice_and_no_tools():
    h = _ns()
    run(h, tools=[{"a": 1}], tool_choice="required")
    assert h.calls["post"][0][1]["tool_choice"] == "required"
    h = _ns()
    run(h)
    b = h.calls["post"][0][1]
    assert "tools" not in b and "tool_choice" not in b


def test_no_key_no_auth_and_opencode_header():
    h = _ns()
    run(h, rm={"base": "https://opencode.ai/zen/v1", "model": "m"})
    hd = h.calls["post"][0][2]
    assert "Authorization" not in hd
    assert hd["x-opencode-session"] == "sess"


def test_local_body(monkeypatch):
    monkeypatch.setenv("GAMA_LOCAL_MAX_TOKENS", "256")
    h = _ns()
    rm = {"base": "http://localhost:8080/v1", "model": "loc", "provider": "l"}
    run(h, rm=rm, tools=[{"x": 1}])
    body = h.calls["post"][0][1]
    assert "stream_options" not in body
    assert body["max_tokens"] == 256
    assert body["tools"] == [{"compact": True}]


def test_local_retry_without_tools():
    bad = FakeResp(status=400, text="tools not supported")
    good = FakeResp([delta(content="ok"), "data: [DONE]"])
    h = _ns([bad, good])
    rm = {"base": "http://localhost:8080/v1", "model": "loc"}
    r = run(h, rm=rm, tools=[{"x": 1}])
    assert r["ok"] and r["message"]["content"] == "ok"
    assert bad.closed
    b2 = h.calls["post"][1][1]
    assert "tools" not in b2 and "tool_choice" not in b2 and b2["max_tokens"] <= 512


def test_local_retry_still_failing():
    h = _ns([FakeResp(status=500, text="boom"), FakeResp(status=503, text="down")])
    r = run(h, rm={"base": "http://localhost:1/v1", "model": "loc"})
    assert not r["ok"] and r["http_status"] == 503 and "down" in r["err"]


def test_http_error_remote():
    h = _ns(FakeResp(status=429, text="rate limited"))
    r = run(h)
    assert r == {"ok": False, "err": "models_map HTTP 429: rate limited", "http_status": 429,
                 "model": "m-actual", "provider": "prov", "requested": "req-model"}
    assert len(h.calls["post"]) == 1


def test_post_exception():
    h = _ns([RuntimeError("conn refused")])
    r = run(h)
    assert r["ok"] is False and r["err"] == "models_map: conn refused"
    assert r["model"] == "m-actual"


def test_json_fallback_short_circuit():
    sentinel = {"ok": True, "message": {"content": "fb"}}
    h = _ns(_stream_json_fallback=lambda r, a, p, oc, orr: sentinel)
    assert run(h) is sentinel


def test_stream_content_reason_callbacks_usage_cost():
    lines = [
        "", ": keepalive", "garbage", "data: {not json",
        delta(reasoning_content="think"),
        delta(content="Hel"),
        delta(content="lo"),
        sse({"choices": [{"delta": {}, "finish_reason": "length"}],
             "usage": {"prompt_tokens": 7, "completion_tokens": 3}}),
        "data: [DONE]",
        delta(content="ignored"),
    ]
    h = _ns(FakeResp(lines))
    got_c, got_r = [], []
    r = run(h, on_content=got_c.append, on_reason=got_r.append)
    assert got_c == ["Hel", "lo"] and got_r == ["think"]
    assert r["ok"] and r["message"] == {"content": "Hello", "reasoning_content": "think"}
    assert r["finish_reason"] == "length"
    assert r["usage"] == {"prompt_tokens": 7, "completion_tokens": 3, "cost_usd": 0.5}
    assert r["via"] == "m-actual"
    assert len(h.calls["usage"]) == 1 and h.calls["usage"][0][1] == "m-actual"
    ps = [e for e in h.calls["events"] if e["type"] == "provider_stream"]
    assert len(ps) == 1 and ps[0]["provider"] == "prov"


def test_callback_exceptions_swallowed_and_cost_failure():
    def boom(_):
        raise ValueError("x")

    def badcost(*a):
        raise ValueError("c")

    h = _ns(FakeResp([delta(reasoning_content="r"), delta(content="c"), "data: [DONE]"]),
            _cost_usd_for=badcost)
    r = run(h, on_content=boom, on_reason=boom)
    assert r["ok"] and r["message"]["content"] == "c"
    assert r["usage"]["cost_usd"] == 0.0


def test_tool_call_deltas_assembled_sorted():
    lines = [
        delta(tool_calls=[{"index": 1, "id": "b", "function": {"name": "two", "arguments": "{\"y\":"}}]),
        delta(tool_calls=[{"index": 0, "id": "a", "function": {"name": "on", "arguments": "{}"}}]),
        delta(tool_calls=[{"index": 0, "function": {"name": "e"}}]),
        delta(tool_calls=[{"index": 1, "function": {"arguments": "2}"}}]),
        "data: [DONE]",
    ]
    h = _ns(FakeResp(lines))
    r = run(h)
    tcs = r["message"]["tool_calls"]
    assert [t["id"] for t in tcs] == ["a", "b"]
    assert tcs[0]["function"] == {"name": "one", "arguments": "{}"}
    assert tcs[1]["function"] == {"name": "two", "arguments": "{\"y\":2}"}
    assert r["message"]["content"] == ""
    assert any(e["type"] == "tool_progress" for e in h.calls["events"])


def test_stream_error_payload():
    h = _ns(FakeResp([delta(content="a"), sse({"error": {"message": "bad"}})]))
    r = run(h)
    assert not r["ok"] and r["err"].startswith("models_map stream:") and "bad" in r["err"]


def test_iter_exception():
    class Boom(FakeResp):
        def iter_lines(self, decode_unicode=True):
            raise OSError("reset")
            yield

    r = run(_ns(Boom()))
    assert not r["ok"] and r["err"] == "models_map stream: reset"


def test_empty_stream():
    r = run(_ns(FakeResp(["data: [DONE]"])))
    assert not r["ok"] and r["err"] == "models_map: empty stream (m-actual)"


def test_stop_requested():
    resp = FakeResp([delta(content="a"), delta(content="b"), "data: [DONE]"])
    h = _ns(resp, stop_requested=lambda s: True)
    h._CUR_SID_V.set("S1")
    r = run(h)
    assert r["ok"] is False and r["stopped"] is True and r["err"] == "stopped"
    assert r["message"] == {"content": "", "reasoning_content": ""}
    assert resp.closed


def test_stop_flagged_and_gen_change():
    h = _ns(FakeResp([delta(content="a")]), _stop_flagged=lambda s: True)
    h._CUR_SID_V.set("S")
    assert run(h)["stopped"] is True
    gens = iter([0, 1, 1, 1])
    h = _ns(FakeResp([delta(content="a")]), _stop_gen_get=lambda s: next(gens))
    h._CUR_SID_V.set("S")
    assert run(h)["stopped"] is True


def test_stop_midstream_keeps_partial():
    state = {"n": 0}

    def sr(s):
        state["n"] += 1
        return state["n"] > 1

    h = _ns(FakeResp([delta(content="a"), delta(content="b")]), stop_requested=sr)
    h._CUR_SID_V.set("S")
    r = run(h)
    assert r["stopped"] and r["message"]["content"] == "a"


def test_steer_interrupt():
    resp = FakeResp([delta(content="a")])
    h = _ns(resp, _steer_pending=lambda s: True)
    h._CUR_SID_V.set("S")
    r = run(h)
    assert r["ok"] is False and r["steer_interrupt"] is True and r["err"] == "steer"
    assert resp.closed


def test_no_sid_skips_stop_checks():
    h = _ns(FakeResp([delta(content="a"), "data: [DONE]"]), stop_requested=lambda s: 1 / 0)
    assert run(h)["ok"]


def test_wrapper_forwards_kwargs(monkeypatch):
    seen = {}

    def fake(harness, rm, model, messages, **kw):
        seen.update(harness=harness, rm=rm, model=model, messages=messages, kw=kw)
        return "sentinel"

    monkeypatch.setattr(g, "_models_map_stream_once_core", fake)
    cb = lambda x: None
    cr = lambda x: None
    out = g._models_map_stream_once(RM, "m", MSGS, tools=[1], tool_choice="none", timeout=9,
                                    on_content=cb, on_reason=cr, temperature=0.1, seed=5)
    assert out == "sentinel"
    assert seen["harness"] is g and seen["rm"] is RM and seen["model"] == "m"
    assert seen["messages"] is MSGS
    assert seen["kw"] == {"tools": [1], "tool_choice": "none", "timeout": 9, "on_content": cb,
                          "on_reason": cr, "temperature": 0.1, "seed": 5}


def test_wrapper_defaults(monkeypatch):
    seen = {}
    monkeypatch.setattr(g, "_models_map_stream_once_core",
                        lambda h, rm, model, msgs, **kw: seen.update(kw=kw))
    g._models_map_stream_once(RM, "m", MSGS)
    assert seen["kw"] == {"tools": None, "tool_choice": None, "timeout": 65, "on_content": None,
                          "on_reason": None, "temperature": None, "seed": None}


def test_wrapper_invalid_rm_real_harness():
    assert g._models_map_stream_once(None, "m", MSGS) is None
    assert g._models_map_stream_once({"base": ""}, "m", MSGS) is None


def test_wrapper_live_with_monkeypatched_post(monkeypatch):
    monkeypatch.setattr(g, "_llm_post_stream",
                        lambda url, body, headers, to: FakeResp([delta(content="yo"), "data: [DONE]"]))
    monkeypatch.setattr(g, "_stream_json_fallback", lambda *a, **k: None)
    r = g._models_map_stream_once(RM, "m", MSGS)
    assert r["ok"] and r["message"]["content"] == "yo"
