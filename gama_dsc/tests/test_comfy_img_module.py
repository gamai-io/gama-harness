"""Offline characterization tests for gama_comfy_img.comfy_img and g._comfy_img."""
import json
import os
import sys
import time
import types
import urllib.request

import pytest

import gama_comfy_img as mod
import gama_harness as g


PNG = b"\x89PNG\r\n\x1a\nimage"
JPEG = b"\xff\xd8image"
NOT_IMAGE = b"not an image"


@pytest.fixture(autouse=True)
def _no_real_sleep(monkeypatch):
    monkeypatch.setattr(time, "sleep", lambda seconds: None)


class _Response:
    def __init__(self, value):
        self.value = value

    def read(self):
        if isinstance(self.value, bytes):
            return self.value
        return json.dumps(self.value).encode()


class _URLLib:
    def __init__(self, *, prompt=None, histories=None, view=PNG, prompt_exc=None,
                 history_excs=None, view_exc=None):
        self.prompt = prompt if prompt is not None else {"prompt_id": "pid-1"}
        self.histories = list(histories or [])
        self.view = view
        self.prompt_exc = prompt_exc
        self.history_excs = list(history_excs or [])
        self.view_exc = view_exc
        self.calls = []

    class Request:
        def __init__(self, url, data=None, headers=None):
            self.full_url = url
            self.data = data
            self.headers = headers

    def urlopen(self, request, timeout=None):
        url = request if isinstance(request, str) else request.full_url
        self.calls.append((url, timeout, request))
        if url.endswith("/prompt"):
            if self.prompt_exc:
                raise self.prompt_exc
            return _Response(self.prompt)
        if "/history/" in url:
            if self.history_excs:
                exc = self.history_excs.pop(0)
                if exc is not None:
                    raise exc
            value = self.histories.pop(0) if self.histories else {}
            return _Response(value)
        if "/view?" in url:
            if self.view_exc:
                raise self.view_exc
            return _Response(self.view)
        raise AssertionError("unexpected URL: %s" % url)


class _Clock:
    def __init__(self):
        self.sleeps = []

    def sleep(self, seconds):
        self.sleeps.append(seconds)

    def time(self):
        return 123456.0


def _harness(tmp_path, *, url="http://env.example", clock=None):
    return types.SimpleNamespace(
        DATA_DIR=str(tmp_path),
        _LAST_FILE=["old-file"],
        os=os,
        env_url=url,
        clock=clock or _Clock(),
    )


def _install_urlopen(monkeypatch, fake):
    monkeypatch.setattr(urllib.request, "urlopen", fake.urlopen)
    return fake


def _success_history():
    return {"pid-1": {"outputs": {"9": {"images": [
        {"filename": "result.png", "subfolder": "nested", "type": "output"}
    ]}}}}


def test_prompt_none_empty_and_whitespace_return_no_description_without_network(tmp_path, monkeypatch):
    fake = _install_urlopen(monkeypatch, _URLLib())
    h = _harness(tmp_path)
    for prompt in (None, "", "  \t"):
        assert mod.comfy_img(h, prompt) == {"ok": False, "err": "no description"}
    assert fake.calls == []


def test_success_builds_prompt_uses_defaults_creates_output_and_updates_last_file(tmp_path, monkeypatch):
    fake = _install_urlopen(monkeypatch, _URLLib(histories=[{}, _success_history()]))
    h = _harness(tmp_path)
    result = mod.comfy_img(h, "  blue mountain  ")

    output = os.path.join(str(tmp_path), "out", "ai_result.png")
    assert result == {
        "ok": True,
        "file": output,
        "bytes": len(PNG),
        "file_marker": "[FILE: %s]" % output,
        "say": "AI slika (GPU).\n\n[FILE: %s]" % output,
        "download": "/download?path=" + output,
        "via": "comfyui",
    }
    assert open(output, "rb").read() == PNG
    assert h._LAST_FILE == [output]
    assert [call[0] for call in fake.calls if "/history/" in call[0]] == [
        "http://127.0.0.1:18188/history/pid-1", "http://127.0.0.1:18188/history/pid-1"
    ]

    prompt_call = fake.calls[0]
    assert prompt_call[0] == "http://127.0.0.1:18188/prompt"
    assert prompt_call[1] == 15
    payload = json.loads(prompt_call[2].data.decode())
    assert payload["client_id"]
    assert payload["prompt"]["6"]["inputs"]["text"] == "blue mountain"
    assert payload["prompt"]["3"]["inputs"]["steps"] == 18
    assert fake.calls[-1][0] == (
        "http://127.0.0.1:18188/view?filename=result.png&subfolder=nested&type=output"
    )
    assert fake.calls[-1][1] == 20


def test_custom_base_steps_and_timeout_are_forwarded_exactly(tmp_path, monkeypatch):
    fake = _install_urlopen(monkeypatch, _URLLib(histories=[_success_history()]))
    h = _harness(tmp_path)
    result = mod.comfy_img(h, "scene", base="http://custom:999", steps=7.5, timeout=1)

    assert result["ok"] is True
    assert fake.calls[0][0] == "http://custom:999/prompt"
    payload = json.loads(fake.calls[0][2].data.decode())
    assert payload["prompt"]["3"]["inputs"]["steps"] == 7.5
    assert [call[0] for call in fake.calls] == [
        "http://custom:999/prompt",
        "http://custom:999/history/pid-1",
        "http://custom:999/view?filename=result.png&subfolder=nested&type=output",
    ]


def test_empty_base_uses_environment_url(tmp_path, monkeypatch):
    monkeypatch.setenv("GAMA_COMFY_URL", "http://from-env")
    fake = _install_urlopen(monkeypatch, _URLLib(histories=[_success_history()]))
    assert mod.comfy_img(_harness(tmp_path), "x", base="")["ok"] is True
    assert fake.calls[0][0] == "http://from-env/prompt"


def test_invalid_timeout_is_comfy_error_after_prompt_request(tmp_path, monkeypatch):
    fake = _install_urlopen(monkeypatch, _URLLib())
    h = _harness(tmp_path)
    for timeout in (None, "", "bad"):
        assert mod.comfy_img(h, "x", timeout=timeout) == {
            "ok": False, "err": "comfy: %s" % ("int() argument must be a string, a bytes-like object or a real number, not 'NoneType'" if timeout is None else "invalid literal for int() with base 10: '%s'" % timeout)
        }
    assert len(fake.calls) == 3


def test_zero_timeout_returns_timeout_without_polling(tmp_path, monkeypatch):
    fake = _install_urlopen(monkeypatch, _URLLib())
    assert mod.comfy_img(_harness(tmp_path), "x", timeout=0) == {
        "ok": False, "err": "comfy: timeout"
    }
    assert [call[0] for call in fake.calls] == ["http://127.0.0.1:18188/prompt"]


def test_prompt_http_failure_and_bad_prompt_json_are_wrapped(tmp_path, monkeypatch):
    for failure in (RuntimeError("offline"), ValueError("bad json")):
        fake = _install_urlopen(monkeypatch, _URLLib(prompt_exc=failure) if isinstance(failure, RuntimeError)
                                else _URLLib(prompt={"not": "a prompt id"}))
        if isinstance(failure, ValueError):
            original = fake.urlopen

            def bad_json(request, timeout=None):
                if str(request.full_url if hasattr(request, "full_url") else request).endswith("/prompt"):
                    fake.calls.append((request.full_url, timeout, request))
                    return types.SimpleNamespace(read=lambda: b"{")
                return original(request, timeout)

            fake.urlopen = bad_json
            monkeypatch.setattr(urllib.request, "urlopen", bad_json)
        expected = ("comfy: Expecting property name enclosed in double quotes: line 1 column 2 (char 1)"
                    if isinstance(failure, ValueError) else "comfy: offline")
        assert mod.comfy_img(_harness(tmp_path), "x") == {"ok": False, "err": expected}


def test_history_http_failures_bad_json_and_missing_output_end_in_timeout(tmp_path, monkeypatch):
    cases = [
        _URLLib(history_excs=[RuntimeError("history down")]),
        _URLLib(histories=["bad-history-shape"]),
        _URLLib(histories=[{"pid-1": {"outputs": {}}}]),
    ]
    for fake in cases:
        _install_urlopen(monkeypatch, fake)
        expected = "comfy: timeout" if not fake.histories or isinstance(fake.histories[0], dict) else "comfy: 'str' object has no attribute 'get'"
        assert mod.comfy_img(_harness(tmp_path), "x", timeout=2) == {"ok": False, "err": expected}


def test_bad_history_json_is_ignored_and_later_success_is_used(tmp_path, monkeypatch):
    fake = _install_urlopen(monkeypatch, _URLLib(histories=[_success_history()]))
    original = fake.urlopen
    first_history = [True]

    def bad_history_json(request, timeout=None):
        url = request if isinstance(request, str) else request.full_url
        if "/history/" in url and first_history[0]:
            first_history[0] = False
            fake.calls.append((url, timeout, request))
            return _Response(b"{")
        return original(request, timeout)

    monkeypatch.setattr(urllib.request, "urlopen", bad_history_json)
    h = _harness(tmp_path)
    assert mod.comfy_img(h, "x", timeout=2)["ok"] is True


def test_invalid_image_bytes_and_view_failure_return_timeout(tmp_path, monkeypatch):
    for fake in (_URLLib(histories=[{"pid-1": {"outputs": {"9": {"images": [{"filename": "x"}]}}}}], view=NOT_IMAGE),
                 _URLLib(histories=[_success_history()], view_exc=OSError("view down"))):
        _install_urlopen(monkeypatch, fake)
        h = _harness(tmp_path)
        expected = "comfy: timeout" if fake.view is NOT_IMAGE else "comfy: view down"
        assert mod.comfy_img(h, "x", timeout=1) == {"ok": False, "err": expected}
        assert h._LAST_FILE == ["old-file"]


def test_jpeg_output_is_saved_and_defaulted_subfolder_and_type_are_used(tmp_path, monkeypatch):
    history = {"pid-1": {"outputs": {"9": {"images": [{"filename": "photo.jpg"}]}}}}
    fake = _install_urlopen(monkeypatch, _URLLib(histories=[history], view=JPEG))
    result = mod.comfy_img(_harness(tmp_path), "photo", timeout=1)
    output = os.path.join(str(tmp_path), "out", "ai_photo.jpg")
    assert result["file"] == output and result["bytes"] == len(JPEG)
    assert fake.calls[-1][0] == "http://127.0.0.1:18188/view?filename=photo.jpg&subfolder=&type=output"


def test_harness_wrapper_defaults_and_keyword_forwarding(monkeypatch):
    calls = []

    def fake_core(harness, prompt, base=None, steps=18, timeout=60):
        calls.append((harness, prompt, base, steps, timeout))
        return None if prompt == "none" else {"shape": "dict"}

    monkeypatch.setattr(g, "_comfy_img_core", fake_core)
    assert g._comfy_img("first") == {"shape": "dict"}
    assert g._comfy_img("second", base=None, steps=4, timeout=9) == {"shape": "dict"}
    assert g._comfy_img("none") is None
    assert calls == [
        (g, "first", None, 18, 60),
        (g, "second", None, 4, 9),
        (g, "none", None, 18, 60),
    ]
