"""Offline characterization tests for gama_nt_llm.nt_llm and the harness wrapper."""
import json
import os as real_os
import types

import gama_harness as g
import gama_nt_llm as mod


class FakeTime:
    def __init__(self, now=1000.0):
        self.now = now
        self.calls = []

    def time(self):
        self.calls.append(self.now)
        return self.now


class Response:
    def __init__(self, status=200, text="{}"):
        self.status_code = status
        self.text = text


class FakeRequests:
    def __init__(self, outcomes):
        self.outcomes = list(outcomes)
        self.calls = []

    def post(self, url, json=None, timeout=None, headers=None):
        self.calls.append({"url": url, "json": json, "timeout": timeout,
                           "headers": headers})
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome


class FakeJSON:
    loads = staticmethod(json.loads)


def harness(outcomes=(), *, key="master-key", environ=None, now=1000.0):
    clock = FakeTime(now)
    requests = FakeRequests(outcomes)
    env = {} if environ is None else dict(environ)
    logs = []

    def key_stub():
        logs.append("_litellm_master_key")
        return key

    h = types.SimpleNamespace(
        _litellm_master_key=key_stub,
        json=FakeJSON,
        os=types.SimpleNamespace(environ=env),
        requests=requests,
        time=clock,
        log=lambda *args, **kwargs: logs.append((args, kwargs)),
    )
    h.clock, h.req, h.logs = clock, requests, logs
    return h


def test_missing_key_returns_without_request_and_default_url_is_used_when_present():
    h = harness(key="")
    assert mod.nt_llm(h, "hello") == {"ok": False, "err": "no litellm key"}
    assert h.req.calls == []

    h = harness([Response(text='{"choices":[{"message":{"content":"ok"}}]}')])
    result = mod.nt_llm(h, "hello")
    assert result["ok"] is True
    assert h.req.calls[0]["url"] == "http://127.0.0.1:4000/v1/chat/completions"


def test_environment_model_url_and_request_shape():
    h = harness(
        [Response(text='{"choices":[{"message":{"content":"  answer  "}}]}')],
        environ={"GAMA_LLM_URL": "http://llm.test/chat", "GAMA_SUMMARY_MODEL": "custom-model"},
    )
    result = mod.nt_llm(h, "question", timeout=12, max_tokens="77", temperature="0.35")
    assert result["text"] == "answer"
    call = h.req.calls[0]
    assert call["url"] == "http://llm.test/chat"
    assert call["json"] == {
        "model": "custom-model",
        "messages": [{"role": "user", "content": "question"}],
        "temperature": 0.35,
        "max_tokens": 77,
        "stream": False,
    }
    assert call["headers"] == {
        "Authorization": "Bearer master-key",
        "Content-Type": "application/json",
    }
    assert call["timeout"] == (3, 12.0)


def test_timeout_is_clamped_to_three_seconds():
    h = harness([Response(text='{"choices":[{"message":{"content":"ok"}}]}')])
    assert mod.nt_llm(h, "x", timeout=0) ["ok"] is True
    assert h.req.calls[0]["timeout"] == (3, 3.0)


def test_http_error_and_timeout_exception_are_returned_as_result_dicts():
    h = harness([Response(503, "backend down")])
    result = mod.nt_llm(h, "x")
    assert result["ok"] is False and result["err"] == "http 503: backend down"
    assert result["ms"] == 0

    h = harness([TimeoutError("socket timed out")])
    result = mod.nt_llm(h, "x")
    assert result["ok"] is False and result["err"] == "http: socket timed out"
    assert result["ms"] == 0


def test_bad_json_and_non_dict_json_shapes_are_errors():
    for text, prefix in (("not-json", "json: "), ('"a string"', "json: "), ("null", "json: ")):
        h = harness([Response(text=text)])
        result = mod.nt_llm(h, "x")
        assert result["ok"] is False and result["err"].startswith(prefix)


def test_empty_choices_and_message_content_variants():
    cases = [
        {"choices": []},
        {"choices": [{}]},
        {"choices": [{"message": None}]},
        {"choices": [{"message": {"content": None}}]},
    ]
    for payload in cases:
        h = harness([Response(text=json.dumps(payload))])
        result = mod.nt_llm(h, "x")
        assert result["ok"] is False and result["err"] == "prazan odgovor"

    h = harness([Response(text=json.dumps({"choices": [{"message": {"content": 123}}]}))])
    result = mod.nt_llm(h, "x")
    assert result == {"ok": True, "text": "123", "model": "deepseek-flash", "ms": 0}


def test_success_result_is_trimmed_and_limited_to_20000_chars():
    content = "  " + ("x" * 20001) + "  "
    h = harness([Response(text=json.dumps({"choices": [{"message": {"content": content}}]}))])
    result = mod.nt_llm(h, "x")
    assert result["ok"] is True and len(result["text"]) == 20000
    assert result["text"] == "x" * 20000


def test_wrapper_uses_defaults_and_forwards_keywords(monkeypatch):
    seen = {}

    def fake_core(harness_ns, prompt, **kwargs):
        seen["args"] = (harness_ns, prompt, kwargs)
        return {"sentinel": True}

    monkeypatch.setattr(g, "_nt_llm_core", fake_core)
    assert g._nt_llm("prompt") == {"sentinel": True}
    assert seen["args"] == (g, "prompt", {
        "timeout": 45.0, "max_tokens": 900, "temperature": 0.2,
    })

    assert g._nt_llm("p", timeout=8, max_tokens=12, temperature=0.7) == {"sentinel": True}
    assert seen["args"] == (g, "p", {
        "timeout": 8, "max_tokens": 12, "temperature": 0.7,
    })


def test_fake_namespace_does_not_depend_on_real_network_or_os(monkeypatch):
    monkeypatch.setattr(real_os, "environ", {"GAMA_LLM_URL": "real-env-must-not-win"})
    h = harness([Response(text='{"choices":[{"message":{"content":"ok"}}]}')],
                environ={"GAMA_LLM_URL": "fake-env"})
    assert mod.nt_llm(h, "x")["ok"] is True
    assert h.req.calls[0]["url"] == "fake-env"
