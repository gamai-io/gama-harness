"""Offline characterization tests for gama_nt4_llm.nt4_llm and g._nt4_llm."""
import contextvars
import json as _json
import types

import pytest

import gama_harness as g
import gama_nt4_llm as mod


class FakeResponse:
    def __init__(self, status_code=200, text=""):
        self.status_code = status_code
        self.text = text


class Clock:
    def __init__(self, step=0.0):
        self.value = 1000.0
        self.step = step

    def time(self):
        value = self.value
        self.value += self.step
        return value


def _ns(responses=None, *, key="sk-test", precheck=None, sid=None, clock=None,
        env=None, requests_none=False):
    calls = []
    prechecks = []
    response_queue = list(responses or [])
    sid_var = contextvars.ContextVar("nt4_sid", default=None)
    if sid is not None:
        sid_var.set(sid)

    def post(url, json=None, timeout=None, headers=None):
        calls.append({"url": url, "json": json, "timeout": timeout, "headers": headers})
        response = response_queue.pop(0) if response_queue else FakeResponse(
            200, _json.dumps({"choices": [{"message": {"content": "ok"}}]})
        )
        if isinstance(response, BaseException):
            raise response
        return response

    def budget(messages, model=None, sid=None, max_out=None):
        prechecks.append({"messages": messages, "model": model, "sid": sid,
                          "max_out": max_out})
        if isinstance(precheck, BaseException):
            raise precheck
        return precheck

    environ = dict(env or {})
    ns = types.SimpleNamespace(
        _CUR_SID_V=sid_var,
        _budget_precheck=budget,
        _litellm_master_key=lambda: key,
        json=_json,
        os=types.SimpleNamespace(environ=types.SimpleNamespace(
            get=lambda name, default=None: environ.get(name, default)
        )),
        requests=None if requests_none else types.SimpleNamespace(post=post),
        time=clock or Clock(),
    )
    ns.calls = calls
    ns.prechecks = prechecks
    return ns


def _success(content="answer"):
    return FakeResponse(200, _json.dumps({
        "choices": [{"message": {"content": content}}]
    }))


def test_success_prompt_defaults_and_request_contract():
    ns = _ns([_success("  answer  ")], sid="sid-1")

    result = mod.nt4_llm(ns, "hello")

    assert result["ok"] is True
    assert result["text"] == "answer"
    assert result["model"] == "deepseek-flash"
    assert isinstance(result["ms"], int)
    assert ns.prechecks == [{
        "messages": [{"role": "user", "content": "hello"}],
        "model": "deepseek-flash", "sid": "sid-1", "max_out": 1500,
    }]
    call = ns.calls[0]
    assert call["url"] == "http://127.0.0.1:4000/v1/chat/completions"
    assert call["json"] == {
        "model": "deepseek-flash",
        "messages": [{"role": "user", "content": "hello"}],
        "temperature": 0.0,
        "max_tokens": 1500,
        "stream": False,
    }
    assert call["headers"] == {
        "Authorization": "Bearer sk-test",
        "Content-Type": "application/json",
    }
    assert call["timeout"] == (3, 45.0)


def test_prompt_and_max_tokens_variants_are_forwarded_and_coerced():
    ns = _ns([_success()])

    mod.nt4_llm(ns, None, max_tokens="27", timeout=20)

    assert ns.prechecks[0]["messages"] == [{"role": "user", "content": None}]
    assert ns.prechecks[0]["max_out"] == 27
    assert ns.calls[0]["json"]["messages"] == [{"role": "user", "content": None}]
    assert ns.calls[0]["json"]["max_tokens"] == 27
    assert ns.calls[0]["timeout"] == (3, 20.0)


def test_url_environment_override_and_model_environment_is_ignored():
    ns = _ns([_success()], env={
        "GAMA_LLM_URL": "http://llm.internal/v1/chat/completions",
        "GAMA_LLM_MODEL": "model-from-env",
    })

    result = mod.nt4_llm(ns, "p", max_tokens=9)

    assert result["model"] == "deepseek-flash"
    assert ns.calls[0]["url"] == "http://llm.internal/v1/chat/completions"
    assert ns.calls[0]["json"]["model"] == "deepseek-flash"


def test_requests_missing_key_and_missing_url_shapes():
    ns = _ns(requests_none=True)
    assert mod.nt4_llm(ns, "p") == {
        "ok": False, "err": "requests is not installed", "ms": 0
    }
    assert ns.calls == [] and ns.prechecks == []

    ns = _ns(key="")
    assert mod.nt4_llm(ns, "p") == {"ok": False, "err": "no litellm key", "ms": 0}
    assert ns.calls == [] and ns.prechecks == []


def test_budget_allow_block_and_result_shapes():
    ns = _ns([_success()], precheck=None)
    assert mod.nt4_llm(ns, "p") ["ok"] is True
    assert len(ns.calls) == 1

    for blocked in ({"ok": False, "err": "budget"}, "blocked"):
        ns = _ns(precheck=blocked)
        result = mod.nt4_llm(ns, "p")
        assert result is blocked
        assert ns.calls == []


def test_budget_precheck_exception_propagates():
    ns = _ns(precheck=ValueError("budget lookup failed"))

    with pytest.raises(ValueError, match="budget lookup failed"):
        mod.nt4_llm(ns, "p")

    assert ns.calls == []


def test_timeout_deadline_is_clamped_and_can_break_before_http():
    ns = _ns([_success()], clock=Clock(step=4.0))

    result = mod.nt4_llm(ns, "p", timeout=0)

    assert ns.calls == []
    assert result["ok"] is False
    assert result["err"] == "llm nije odgovorio"
    assert isinstance(result["ms"], int)


@pytest.mark.parametrize("response", [
    FakeResponse(500, "server down"),
    FakeResponse(429, "too many requests"),
])
def test_http_failure_status(response):
    ns = _ns([response])

    result = mod.nt4_llm(ns, "p")

    assert result["ok"] is False
    assert result["err"] == "http %s: %s" % (response.status_code, response.text)
    assert len(ns.calls) == 1


def test_http_exception_is_reported_and_requests_is_not_retried():
    ns = _ns([TimeoutError("socket timed out")])

    result = mod.nt4_llm(ns, "p")

    assert result["ok"] is False and result["err"] == "http: socket timed out"
    assert len(ns.calls) == 1


@pytest.mark.parametrize("text, expected", [
    ("not json", "json: "),
    (_json.dumps([]), "json: "),
    (_json.dumps(None), "json: "),
    (_json.dumps({"choices": []}), "prazan odgovor"),
    (_json.dumps({"choices": [None]}), "json: "),
    (_json.dumps({"choices": [{"message": None}]}), "prazan odgovor"),
    (_json.dumps({"choices": [{"message": {"content": None}}]}), "prazan odgovor"),
    (_json.dumps({"choices": [{"message": {"content": "   "}}]}), "prazan odgovor"),
])
def test_json_and_choices_content_variants(text, expected):
    ns = _ns([FakeResponse(200, text)])

    result = mod.nt4_llm(ns, "p")

    assert result["ok"] is False and result["err"].startswith(expected)


def test_content_is_stringified_trimmed_and_truncated():
    ns = _ns([_success(123)])
    # json encodes the numeric content; the function converts it to a string.
    assert mod.nt4_llm(ns, "p")["text"] == "123"

    long_content = " x " + ("a" * 50000)
    ns = _ns([_success(long_content)])
    result = mod.nt4_llm(ns, "p")
    assert len(result["text"]) == 40000
    assert result["text"].startswith("x ")


def test_requests_none_is_the_only_no_requests_fallback_shape(monkeypatch):
    ns = _ns(requests_none=True)
    monkeypatch.setattr(ns, "requests", None)

    result = mod.nt4_llm(ns, "p")

    assert result == {"ok": False, "err": "requests is not installed", "ms": 0}


def test_wrapper_defaults_and_live_harness_forwarding(monkeypatch):
    calls = []

    def fake_core(harness, prompt, **kwargs):
        calls.append((harness, prompt, kwargs))
        return {"ok": True, "shape": "dict"}

    monkeypatch.setattr(g, "_nt4_llm_core", fake_core)

    result = g._nt4_llm("hello")

    assert result == {"ok": True, "shape": "dict"}
    assert calls == [(g, "hello", {"max_tokens": 1500, "timeout": 45.0})]


def test_wrapper_keyword_forwarding_and_return_shapes(monkeypatch):
    calls = []

    def fake_core(harness, prompt, **kwargs):
        calls.append((harness, prompt, kwargs))
        return "string-result"

    monkeypatch.setattr(g, "_nt4_llm_core", fake_core)
    assert g._nt4_llm("p", max_tokens=12, timeout=3.5) == "string-result"
    assert calls == [(g, "p", {"max_tokens": 12, "timeout": 3.5})]

    monkeypatch.setattr(g, "_nt4_llm_core", lambda *args, **kwargs: None)
    assert g._nt4_llm("p") is None
