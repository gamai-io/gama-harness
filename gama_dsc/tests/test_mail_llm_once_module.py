"""Offline characterization tests for gama_mail_llm_once and its harness wrapper."""
import json
import os
import sys
import types

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import gama_mail_llm_once as mail_module  # noqa: E402


class FakeTime:
    def __init__(self, values):
        self.values = iter(values)
        self.calls = []

    def time(self):
        value = next(self.values)
        self.calls.append(value)
        return value


class FakeResponse:
    def __init__(self, status_code=200, text="{}"):
        self.status_code = status_code
        self.text = text


class FakeRequests:
    def __init__(self, response=None, error=None):
        self.response = response
        self.error = error
        self.calls = []

    def post(self, url, **kwargs):
        self.calls.append((url, kwargs))
        if self.error:
            raise self.error
        return self.response


def make_harness(key="secret", response=None, error=None, clock=(100.0, 100.5),
                 strip=None, env=None):
    logs = []
    fake_requests = FakeRequests(response=response, error=error)
    fake_time = FakeTime(clock)
    fake_os = types.SimpleNamespace(environ=dict(env or {}))
    fake_strip = strip or (lambda value: str(value or "").strip())
    harness = types.SimpleNamespace(
        _litellm_master_key=lambda: key,
        _strip_code_fence=fake_strip,
        json=json,
        os=fake_os,
        requests=fake_requests,
        time=fake_time,
    )
    harness.logs = logs
    harness.fake_requests = fake_requests
    harness.fake_time = fake_time
    return harness


def test_missing_key_returns_characterized_tuple_without_request():
    h = make_harness(key="")

    assert mail_module.mail_llm_once(h, "sys", "usr") == (
        False, "", "", "no litellm key"
    )
    assert h.fake_requests.calls == []


def test_default_url_model_payload_headers_and_timeout_clamp():
    response = FakeResponse(text=json.dumps({"choices": [{"message": {"content": " answer "}}]}))
    h = make_harness(response=response, clock=(10.0, 10.25))

    result = mail_module.mail_llm_once(h, "system text", "user text", timeout=0.1)

    assert result == (True, "answer", "deepseek-flash", "")
    assert len(h.fake_requests.calls) == 1
    url, kwargs = h.fake_requests.calls[0]
    assert url == "http://127.0.0.1:4000/v1/chat/completions"
    assert kwargs["timeout"] == (3, 2.0 - 0.25)
    assert kwargs["headers"] == {
        "Authorization": "Bearer secret",
        "Content-Type": "application/json",
    }
    assert kwargs["json"] == {
        "model": "deepseek-flash",
        "messages": [
            {"role": "system", "content": "system text"},
            {"role": "user", "content": "user text"},
        ],
        "temperature": 0.3,
        "max_tokens": 420,
        "stream": False,
    }


def test_environment_url_model_and_timeout_are_used(monkeypatch):
    monkeypatch.setenv("GAMA_MAIL_DRAFT_URL", "http://fake.test/v1/chat")
    monkeypatch.setenv("GAMA_MAIL_DRAFT_MODEL", "custom-model")
    response = FakeResponse(text=json.dumps({"choices": [{"message": {"content": "ok"}}]}))
    h = make_harness(response=response, clock=(20.0, 20.5), env=os.environ)

    assert mail_module.mail_llm_once(h, "s", "u", timeout=4) == (True, "ok", "custom-model", "")
    url, kwargs = h.fake_requests.calls[0]
    assert url == "http://fake.test/v1/chat"
    assert kwargs["timeout"] == (3, 3.5)
    assert kwargs["json"]["model"] == "custom-model"


@pytest.mark.parametrize("status, text, expected", [
    (500, "server failed", "http 500: server failed"),
    (404, "not found", "http 404: not found"),
])
def test_http_status_errors(status, text, expected):
    h = make_harness(response=FakeResponse(status, text))

    assert mail_module.mail_llm_once(h, "s", "u") == (False, "", "", expected)


def test_request_exception_is_reported_and_no_network_is_real():
    h = make_harness(error=TimeoutError("socket timed out"))

    assert mail_module.mail_llm_once(h, "s", "u") == (
        False, "", "", "http: socket timed out"
    )
    assert len(h.fake_requests.calls) == 1


@pytest.mark.parametrize("text, expected", [
    ("{bad", "json: Expecting property name enclosed in double quotes: line 1 column 2 (char 1)"),
    ("[]", "json: 'list' object has no attribute 'get'"),
    ('"text"', "json: 'str' object has no attribute 'get'"),
    ("null", "json: 'NoneType' object has no attribute 'get'"),
])
def test_bad_json_and_non_dict_json_shapes(text, expected):
    h = make_harness(response=FakeResponse(text=text))

    result = mail_module.mail_llm_once(h, "s", "u")

    assert result == (False, "", "", expected)


@pytest.mark.parametrize("payload", [
    {"choices": []},
    {"choices": [{}]},
    {"choices": [{"message": {}}]},
    {"choices": [{"message": {"content": ""}}]},
    {"choices": [{"message": {"content": None}}]},
])
def test_empty_choices_or_content_returns_empty_response_error(payload):
    h = make_harness(response=FakeResponse(text=json.dumps(payload)))

    assert mail_module.mail_llm_once(h, "s", "u") == (
        False, "", "", "prazan odgovor"
    )


def test_content_variants_are_passed_through_strip_and_stringified():
    seen = []

    def strip(value):
        seen.append(value)
        return "  cleaned  "

    h = make_harness(
        response=FakeResponse(text=json.dumps({"choices": [{"message": {"content": {"x": 1}}}]})),
        strip=strip,
    )

    assert mail_module.mail_llm_once(h, "s", "u") == (True, "cleaned", "deepseek-flash", "")
    assert seen == [{"x": 1}]


def test_code_fence_stripping_is_delegated_to_harness():
    h = make_harness(
        response=FakeResponse(text=json.dumps({
            "choices": [{"message": {"content": "```text\nhello\n```"}}]
        })),
        strip=lambda value: str(value).replace("```text\n", "").replace("\n```", ""),
    )

    assert mail_module.mail_llm_once(h, "s", "u") == (True, "hello", "deepseek-flash", "")


def test_deadline_before_request_returns_timeout_and_uses_no_request():
    h = make_harness(clock=(1.0, 3.5))

    assert mail_module.mail_llm_once(h, "s", "u", timeout=2) == (
        False, "", "", "timeout"
    )
    assert h.fake_requests.calls == []


def test_harness_wrapper_default_timeout_and_keyword_forwarding(monkeypatch):
    import gama_harness as harness_module

    calls = []

    def fake_core(harness, system, user, timeout=8.0):
        calls.append((harness, system, user, timeout))
        return "sentinel"

    monkeypatch.setattr(harness_module, "_mail_llm_once_core", fake_core)

    assert harness_module._mail_llm_once("sys", "usr") == "sentinel"
    assert harness_module._mail_llm_once("sys2", "usr2", timeout=3.25) == "sentinel"
    assert calls[0][0] is harness_module
    assert calls[0][1:] == ("sys", "usr", 8.0)
    assert calls[1][0] is harness_module
    assert calls[1][1:] == ("sys2", "usr2", 3.25)
