"""Offline characterization tests for gama_vision_local_vl and its harness wrapper."""

import os
import types

import pytest

import gama_harness as harness_module
import gama_vision_local_vl as mod


class _Clock:
    def __init__(self, value=100.0):
        self.value = value

    def time(self):
        return self.value


class _Response:
    def __init__(self, payload, status_code=200):
        self.payload = payload
        self.status_code = status_code

    def json(self):
        if isinstance(self.payload, BaseException):
            raise self.payload
        return self.payload


def _ns(*, response=None, post_error=None, bbox=False, now=100.0,
        env=None, requests_present=True, down=0.0):
    calls = {"post": [], "bbox": []}
    logs = []

    class _Requests:
        def post(self, url, *, json, timeout):
            calls["post"].append((url, json, timeout))
            if post_error is not None:
                raise post_error
            return response

    def _reg_bbox(text):
        calls["bbox"].append(text)
        return bbox

    ns = types.SimpleNamespace(
        _VLM_DOWN=[down],
        _reg_bbox=_reg_bbox,
        log=logs.append,
        os=types.SimpleNamespace(environ=dict(env or {})),
        requests=_Requests() if requests_present else None,
        time=_Clock(now),
    )
    ns.calls = calls
    ns.logs = logs
    return ns


def test_empty_or_none_b64_skips_without_request_and_logs():
    for b64 in (None, ""):
        ns = _ns()

        assert mod.vision_local_vl(ns, None, b64) == {}
        assert ns.calls["post"] == []
        assert ns.logs == [f"local_VL_SKIP_V1: requests=True b64=False"]


def test_none_requests_skips_even_with_b64():
    ns = _ns(requests_present=False)

    assert mod.vision_local_vl(ns, "describe", "abc") == {}
    assert ns.logs == ["local_VL_SKIP_V1: requests=False b64=True"]


def test_down_cache_skips_and_preserves_flag():
    ns = _ns(down=250.0, now=100.0)

    assert mod.vision_local_vl(ns, "p", "abc") == {}
    assert ns._VLM_DOWN == [250.0]
    assert ns.calls["post"] == []
    assert ns.logs == ["local_VL_SKIP_V1: down-cache aktivan (150s)"]


@pytest.mark.parametrize(
    ("b64", "expected_mime", "expected_raw"),
    [("data:image/jpeg;base64,/9j/AAA", "image/jpeg", "/9j/AAA"),
     ("plain-base64", "image/png", "plain-base64")],
)
def test_success_builds_body_for_data_url_and_normal_b64(b64, expected_mime, expected_raw):
    response = _Response({"choices": [{"message": {"content": "[{\"label\":\"button\"}]"}}]})
    ns = _ns(response=response, bbox=True, env={"GAMA_VLM_URL": "http://vlm.test/chat",
                                                "GAMA_VLM": "test-model"})

    result = mod.vision_local_vl(ns, "look", b64, timeout=7, system="system text")

    assert result == {"ok": True, "text": "[{\"label\":\"button\"}]", "via": "local-vl",
                     "bbox": True, "ms": 0}
    assert ns.calls["bbox"] == [result["text"]]
    url, body, sent_timeout = ns.calls["post"][0]
    assert url == "http://vlm.test/chat"
    assert sent_timeout == 7.0
    assert body["model"] == "test-model"
    assert body["max_tokens"] == 220 and body["temperature"] == 0.2
    assert body["messages"][0] == {"role": "system", "content": "system text"}
    assert body["messages"][1]["content"][0] == {"type": "text", "text": "look"}
    assert body["messages"][1]["content"][1]["image_url"]["url"] == (
        f"data:{expected_mime};base64,{expected_raw}"
    )


def test_defaults_prompt_system_url_model_and_timeout_are_exact():
    response = _Response({"choices": [{"message": {"content": "plain answer"}}]})
    ns = _ns(response=response)

    result = mod.vision_local_vl(ns, None, "abc", timeout=40)

    assert result == {"ok": True, "text": "plain answer", "via": "local-vl", "ms": 0}
    url, body, sent_timeout = ns.calls["post"][0]
    assert url == "http://127.0.0.1:8102/v1/chat/completions"
    assert sent_timeout == 20.0
    assert body["model"] == "local-vl"
    assert body["messages"][0]["content"].startswith("Ti si CUA vizuelni model.")
    assert body["messages"][1]["content"][0] == {"type": "text", "text": "Opiši šta vidiš."}


def test_timeout_is_clamped_to_twenty_and_env_empty_values_use_defaults():
    response = _Response({"choices": [{"message": {"content": "ok"}}]})
    ns = _ns(response=response, env={"GAMA_VLM_URL": "", "GAMA_VLM": ""})

    mod.vision_local_vl(ns, "p", "abc", timeout=99)

    url, body, sent_timeout = ns.calls["post"][0]
    assert url == "http://127.0.0.1:8102/v1/chat/completions"
    assert body["model"] == "local-vl"
    assert sent_timeout == 20.0


def test_response_json_parsing_handles_none_and_missing_nested_fields():
    for payload in (None, {}, {"choices": []}, {"choices": [{"message": {}}]}):
        ns = _ns(response=_Response(payload))

        result = mod.vision_local_vl(ns, "p", "abc")

        assert result == {"ok": False, "text": "", "via": "local-vl", "ms": 0}
        assert any("local_VL_CALL_V1 status=200 len=0 ms=0" in message for message in ns.logs)


def test_nonempty_content_without_bbox_has_plain_result_shape():
    ns = _ns(response=_Response({"choices": [{"message": {"content": "answer"}}]}), bbox=False)

    assert mod.vision_local_vl(ns, "p", "abc") == {
        "ok": True, "text": "answer", "via": "local-vl", "ms": 0
    }
    assert ns.calls["bbox"] == ["answer"]


def test_request_failure_sets_down_cache_logs_and_returns_empty():
    ns = _ns(post_error=ConnectionError("offline endpoint"), now=100.0)

    assert mod.vision_local_vl(ns, "p", "abc") == {}
    assert ns._VLM_DOWN == [400.0]
    assert any("VLM_DOWN_CACHE_V1:" in message and "offline endpoint" in message for message in ns.logs)


def test_timeout_exception_uses_same_down_cache_path():
    ns = _ns(post_error=TimeoutError("timed out"), now=10.0)

    assert mod.vision_local_vl(ns, "p", "abc") == {}
    assert ns._VLM_DOWN == [310.0]
    assert any("timed out" in message for message in ns.logs)


def test_response_json_error_is_outer_error_shape_and_does_not_mark_down():
    ns = _ns(response=_Response(ValueError("bad json")))

    assert mod.vision_local_vl(ns, "p", "abc") == {
        "ok": False, "err": "bad json", "via": "local-vl"
    }
    assert ns._VLM_DOWN == [0.0]


def test_unexpected_body_or_dependency_error_is_bounded_error_shape():
    ns = _ns(response=_Response({"choices": [{"message": {"content": "ok"}}]}))
    ns._reg_bbox = lambda text: (_ for _ in ()).throw(RuntimeError("bbox exploded"))

    assert mod.vision_local_vl(ns, "p", "abc") == {
        "ok": False, "err": "bbox exploded", "via": "local-vl"
    }


def test_harness_wrapper_defaults_and_keyword_forwarding(monkeypatch):
    seen = []

    def fake_core(harness, prompt, b64, timeout=40, system=None):
        seen.append((harness, prompt, b64, timeout, system))
        return {"sent": True}

    monkeypatch.setattr(harness_module, "_vision_local_vl_core", fake_core)

    assert harness_module._vision_local_vl("p", "b64") == {"sent": True}
    assert seen[-1] == (harness_module, "p", "b64", 40, None)

    assert harness_module._vision_local_vl(
        prompt="custom", b64="data", timeout=3, system="sys"
    ) == {"sent": True}
    assert seen[-1] == (harness_module, "custom", "data", 3, "sys")

