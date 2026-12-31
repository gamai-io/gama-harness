"""Offline characterization tests for gama_stream_json_fallback.stream_json_fallback
and the harness wrapper g._stream_json_fallback."""
import json as _json
import types

import pytest

import gama_stream_json_fallback as mod
import gama_harness as g


class _Resp:
    def __init__(self, text="", headers=None):
        self.text = text
        self.headers = headers if headers is not None else {}


def _ns(logs=None):
    logs = [] if logs is None else logs
    return types.SimpleNamespace(json=_json, log=lambda m: logs.append(m)), logs


def _body(content="hi", reason="", tcs=None, finish="stop", usage=None):
    msg = {"role": "assistant", "content": content}
    if reason:
        msg["reasoning_content"] = reason
    if tcs:
        msg["tool_calls"] = tcs
    d = {"choices": [{"message": msg, "finish_reason": finish}]}
    if usage is not None:
        d["usage"] = usage
    return _json.dumps(d)


def test_basic_success_shape():
    h, logs = _ns()
    out = mod.stream_json_fallback(h, _Resp(_body("hello", usage={"prompt_tokens": 3, "completion_tokens": 5})),
                                   model="m", provider="p")
    assert out == {"ok": True, "message": {"content": "hello"}, "via": "m", "model": "m", "provider": "p",
                   "finish_reason": "stop",
                   "usage": {"prompt_tokens": 3, "completion_tokens": 5, "cost_usd": 0.0}}
    assert logs == ["PROVIDER_NONSTREAM_FALLBACK_V1: model=m provider=p"]


def test_defaults_and_missing_usage():
    h, _ = _ns()
    out = mod.stream_json_fallback(h, _Resp(_body("x")))
    assert out["model"] == "" and out["provider"] == "" and out["via"] == ""
    assert out["usage"] == {"prompt_tokens": 0, "completion_tokens": 0, "cost_usd": 0.0}


def test_reasoning_and_tool_calls_in_message():
    h, _ = _ns()
    tcs = [{"id": "1", "function": {"name": "f"}}]
    out = mod.stream_json_fallback(h, _Resp(_body("", reason="think", tcs=tcs)))
    assert out["message"] == {"content": "", "reasoning_content": "think", "tool_calls": tcs}


def test_tool_calls_only_ok():
    h, _ = _ns()
    out = mod.stream_json_fallback(h, _Resp(_body("", tcs=[{"id": "a"}], finish="tool_calls")))
    assert out["finish_reason"] == "tool_calls"
    assert "reasoning_content" not in out["message"]


def test_missing_finish_reason_empty_string():
    h, _ = _ns()
    d = {"choices": [{"message": {"content": "x"}}]}
    assert mod.stream_json_fallback(h, _Resp(_json.dumps(d)))["finish_reason"] == ""


@pytest.mark.parametrize("hdr", [{"Content-Type": "text/event-stream"},
                                 {"content-type": "text/event-stream; charset=utf-8"},
                                 {"Content-Type": "TEXT/EVENT-STREAM"}])
def test_event_stream_header_returns_none(hdr):
    h, _ = _ns()
    assert mod.stream_json_fallback(h, _Resp(_body("x"), hdr)) is None


def test_lowercase_json_header_ok():
    h, _ = _ns()
    out = mod.stream_json_fallback(h, _Resp(_body("x"), {"content-type": "application/json"}))
    assert out["ok"] is True


def test_headers_none_and_missing_attr():
    h, _ = _ns()
    r = _Resp(_body("x"))
    r.headers = None
    assert mod.stream_json_fallback(h, r)["ok"] is True
    r2 = types.SimpleNamespace(text=_body("x"))
    assert mod.stream_json_fallback(h, r2)["ok"] is True


def test_bad_headers_object_tolerated():
    h, _ = _ns()

    class BadHdr:
        def get(self, *a):
            raise RuntimeError("boom")

        def __bool__(self):
            return True

    assert mod.stream_json_fallback(h, _Resp(_body("x"), BadHdr()))["ok"] is True


@pytest.mark.parametrize("txt", ["", "   \n", None])
def test_empty_text_none(txt):
    h, _ = _ns()
    assert mod.stream_json_fallback(h, _Resp(txt)) is None


def test_sse_data_prefix_none():
    h, _ = _ns()
    assert mod.stream_json_fallback(h, _Resp('  data: {"choices": []}\n\n')) is None


def test_missing_text_attr_none():
    h, _ = _ns()
    assert mod.stream_json_fallback(h, types.SimpleNamespace(headers={})) is None


@pytest.mark.parametrize("txt", ["{not json", "[1,2]", '"str"', "123", "null"])
def test_malformed_or_non_dict_none(txt):
    h, _ = _ns()
    assert mod.stream_json_fallback(h, _Resp(txt)) is None


@pytest.mark.parametrize("d", [
    {},
    {"choices": []},
    {"choices": [None]},
    {"choices": [{}]},
    {"choices": [{"message": None}]},
    {"choices": [{"message": {"content": ""}}]},
    {"choices": [{"message": {"content": None, "reasoning_content": None, "tool_calls": None}}]},
])
def test_missing_fields_none(d):
    h, _ = _ns()
    assert mod.stream_json_fallback(h, _Resp(_json.dumps(d))) is None


def test_choices_not_list_returns_none():
    h, _ = _ns()
    assert mod.stream_json_fallback(h, _Resp(_json.dumps({"choices": 5}))) is None


def test_non_string_content_coerced():
    h, _ = _ns()
    d = {"choices": [{"message": {"content": 42}}]}
    assert mod.stream_json_fallback(h, _Resp(_json.dumps(d)))["message"]["content"] == "42"


def test_bad_usage_returns_none():
    h, _ = _ns()
    d = {"choices": [{"message": {"content": "x"}}], "usage": {"prompt_tokens": "abc"}}
    assert mod.stream_json_fallback(h, _Resp(_json.dumps(d))) is None


def test_usage_none_ok():
    h, _ = _ns()
    d = {"choices": [{"message": {"content": "x"}}], "usage": None}
    assert mod.stream_json_fallback(h, _Resp(_json.dumps(d)))["usage"]["prompt_tokens"] == 0


def test_callbacks_invoked():
    h, _ = _ns()
    c, r = [], []
    mod.stream_json_fallback(h, _Resp(_body("C", reason="R")), on_content=c.append, on_reason=r.append)
    assert c == ["C"] and r == ["R"]


def test_callbacks_not_invoked_for_empty_parts():
    h, _ = _ns()
    c, r = [], []
    mod.stream_json_fallback(h, _Resp(_body("", tcs=[{"id": "1"}])), on_content=c.append, on_reason=r.append)
    assert c == [] and r == []


def test_callback_errors_swallowed():
    h, _ = _ns()
    r = []

    def boom(_):
        raise ValueError("x")

    out = mod.stream_json_fallback(h, _Resp(_body("C", reason="R")), on_content=boom, on_reason=r.append)
    assert out["ok"] is True and r == ["R"]
    out = mod.stream_json_fallback(h, _Resp(_body("C", reason="R")), on_content=lambda s: None, on_reason=boom)
    assert out["ok"] is True


def test_log_failure_swallowed_and_truncation():
    logs = []

    def bad_log(m):
        logs.append(m)
        raise RuntimeError("nolog")

    h = types.SimpleNamespace(json=_json, log=bad_log)
    out = mod.stream_json_fallback(h, _Resp(_body("x")), model="m" * 100, provider="p" * 50)
    assert out["ok"] is True
    assert logs == ["PROVIDER_NONSTREAM_FALLBACK_V1: model=%s provider=%s" % ("m" * 60, "p" * 30)]
    assert out["model"] == "m" * 100  # result keeps untruncated values


def test_no_log_on_none_paths():
    h, logs = _ns()
    mod.stream_json_fallback(h, _Resp(""))
    mod.stream_json_fallback(h, _Resp("{bad"))
    assert logs == []


def test_harness_json_used_from_namespace():
    calls = []

    class FJ:
        @staticmethod
        def loads(s):
            calls.append(s)
            return {"choices": [{"message": {"content": "z"}}]}

    h = types.SimpleNamespace(json=FJ, log=lambda m: None)
    out = mod.stream_json_fallback(h, _Resp("  anything  "))
    assert calls == ["anything"] and out["message"]["content"] == "z"


def test_missing_namespace_attrs_raise():
    with pytest.raises(AttributeError):
        mod.stream_json_fallback(types.SimpleNamespace(), _Resp(_body("x")))


# ---- harness wrapper ----

def test_wrapper_defaults(monkeypatch):
    seen = {}

    def fake(h, r, **kw):
        seen["h"], seen["r"], seen["kw"] = h, r, kw
        return "sentinel"

    monkeypatch.setattr(g, "_stream_json_fallback_core", fake)
    r = _Resp("")
    assert g._stream_json_fallback(r) == "sentinel"
    assert seen["h"] is g
    assert seen["r"] is r
    assert seen["kw"] == {"model": "", "provider": "", "on_content": None, "on_reason": None}


def test_wrapper_forwards_args(monkeypatch):
    seen = {}
    monkeypatch.setattr(g, "_stream_json_fallback_core", lambda h, r, **kw: seen.update(kw) or None)
    cb1, cb2 = (lambda s: None), (lambda s: None)
    g._stream_json_fallback(_Resp(""), "mod", "prov", cb1, cb2)
    assert seen == {"model": "mod", "provider": "prov", "on_content": cb1, "on_reason": cb2}


def test_wrapper_end_to_end(monkeypatch):
    logs = []
    monkeypatch.setattr(g, "log", lambda m: logs.append(m))
    c = []
    out = g._stream_json_fallback(_Resp(_body("yo")), "m", "p", c.append, None)
    assert out["ok"] is True and out["message"] == {"content": "yo"} and c == ["yo"]
    assert logs == ["PROVIDER_NONSTREAM_FALLBACK_V1: model=m provider=p"]


def test_wrapper_core_is_module_function():
    assert g._stream_json_fallback_core is mod.stream_json_fallback
