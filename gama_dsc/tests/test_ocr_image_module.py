"""Offline characterization tests for gama_ocr_image.ocr_image and g.ocr_image."""
import base64
import os
import re
import sys
import types

import gama_harness as g
import gama_ocr_image as mod


RAW = b"fake-png"
B64 = base64.b64encode(RAW).decode("ascii")


class _Response:
    def __init__(self, payload=None, ok=True, json_exc=None):
        self.payload = payload
        self.ok = ok
        self.json_exc = json_exc

    def json(self):
        if self.json_exc:
            raise self.json_exc
        return self.payload


class _Requests:
    def __init__(self, response=None, exc=None):
        self.response = response
        self.exc = exc
        self.calls = []

    def post(self, url, **kwargs):
        self.calls.append((url, kwargs))
        if self.exc:
            raise self.exc
        return self.response


class _Clock:
    def __init__(self, now=10.0):
        self.now = now
        self.calls = []

    def time(self):
        self.calls.append(self.now)
        return self.now


def _ns(*, requests, fs_ok=lambda path: path, now=10.0, bad_until=0.0):
    clock = _Clock(now)
    ns = types.SimpleNamespace(
        _OCR_REMOTE={"bad_until": bad_until},
        _fs_ok=fs_ok,
        _re=re,
        os=os,
        requests=requests,
        time=clock,
    )
    ns.clock = clock
    return ns


def _fake_local(monkeypatch, stdout="local text", returncode=0, exc=None):
    calls = []

    class _Proc:
        def __init__(self):
            self.stdout = stdout

    def run(args, **kwargs):
        calls.append((args, kwargs))
        if exc:
            raise exc
        return _Proc()

    monkeypatch.setitem(sys.modules, "subprocess", types.SimpleNamespace(run=run))
    return calls


def test_requests_missing_is_immediate():
    ns = _ns(requests=None)
    assert mod.ocr_image(ns, B64) == {"ok": False, "err": "requests is not installed"}


def test_path_is_allowed_and_encoded_before_remote_call(tmp_path):
    path = tmp_path / "image.png"
    path.write_bytes(RAW)
    req = _Requests(_Response({"items": [1], "text": "GAMA | OCR"}))
    fs_calls = []

    def fs_ok(value):
        fs_calls.append(value)
        return str(value)

    ns = _ns(requests=req, fs_ok=fs_ok)
    assert mod.ocr_image(ns, str(path)) == {
        "ok": True, "text": "GAMA OCR", "raw_text": "GAMA | OCR", "count": 1,
    }
    assert fs_calls == [str(path)]
    assert req.calls[0][1] == {
        "json": {"img_b64": B64, "lang": "bos+eng", "psm": 11}, "timeout": 8,
    }


def test_denied_path_is_forwarded_as_text_and_b64_and_data_url_skip_fs(tmp_path):
    path = tmp_path / "denied.png"
    path.write_bytes(RAW)
    req = _Requests(_Response({"items": [1], "text": "ok"}))
    fs_calls = []

    def deny(value):
        fs_calls.append(value)
        return None

    ns = _ns(requests=req, fs_ok=deny)
    assert mod.ocr_image(ns, str(path))["text"] == "ok"
    assert req.calls[-1][1]["json"]["img_b64"] == str(path)

    req.response = _Response({"items": [1], "text": "b64"})
    assert mod.ocr_image(ns, B64)["text"] == "b64"
    req.response = _Response({"items": [1], "text": "url"})
    data_url = "data:image/png;base64," + B64
    assert mod.ocr_image(ns, data_url)["text"] == "url"
    assert fs_calls == [str(path)]
    assert [c[1]["json"]["img_b64"] for c in req.calls] == [str(path), B64, data_url]


def test_defaults_custom_and_invalid_lang_psm_are_forwarded():
    req = _Requests(_Response({"items": [1], "text": "x"}))
    ns = _ns(requests=req)
    mod.ocr_image(ns, B64)
    mod.ocr_image(ns, B64, lang="eng", psm=6)
    mod.ocr_image(ns, B64, lang="", psm="bad")
    assert [c[1]["json"]["lang"] for c in req.calls] == ["bos+eng", "eng", ""]
    assert [c[1]["json"]["psm"] for c in req.calls] == [11, 6, "bad"]


def test_remote_success_preserves_raw_text_and_counts_items():
    req = _Requests(_Response({"items": ["a", "b"], "text": " A | B "}))
    assert mod.ocr_image(_ns(requests=req), B64) == {
        "ok": True, "text": "A B", "raw_text": " A | B ", "count": 2,
    }


def test_remote_error_marks_remote_bad_and_returns_local_fallback(monkeypatch):
    req = _Requests(_Response({"items": [], "text": "ignored"}, ok=False))
    local_calls = _fake_local(monkeypatch, stdout="from tesseract")
    ns = _ns(requests=req)
    assert mod.ocr_image(ns, B64, lang="eng") == {
        "ok": True, "text": "from tesseract", "via": "local_tesseract", "count": 2,
    }
    assert ns._OCR_REMOTE["bad_until"] == 130.0
    assert local_calls[0][0][0] == "tesseract"
    assert local_calls[0][0][2:] == ["stdout", "-l", "eng"]
    assert local_calls[0][1]["timeout"] == 120


def test_timeout_bad_json_and_empty_remote_payloads_use_local(monkeypatch):
    cases = [
        _Requests(exc=TimeoutError("slow")),
        _Requests(_Response(json_exc=ValueError("bad json"))),
        _Requests(_Response(None)),
        _Requests(_Response("not a dict")),
    ]
    for req in cases:
        local_calls = _fake_local(monkeypatch, stdout="fallback")
        ns = _ns(requests=req)
        assert mod.ocr_image(ns, B64)["text"] == "fallback"
        assert ns._OCR_REMOTE["bad_until"] == 130.0
        assert local_calls


def test_remote_failure_with_empty_local_output_is_unavailable(monkeypatch):
    req = _Requests(_Response({"items": []}))
    _fake_local(monkeypatch, stdout="")
    assert mod.ocr_image(_ns(requests=req), B64) == {"ok": False, "err": "ocr nedostupan"}


def test_bad_remote_window_skips_post_and_still_allows_local(monkeypatch):
    req = _Requests(_Response({"items": [1], "text": "should not happen"}))
    _fake_local(monkeypatch, stdout="local")
    ns = _ns(requests=req, now=50.0, bad_until=100.0)
    assert mod.ocr_image(ns, B64)["via"] == "local_tesseract"
    assert req.calls == []
    assert ns._OCR_REMOTE["bad_until"] == 100.0


def test_local_fallback_handles_decode_or_subprocess_failure(monkeypatch):
    req = _Requests(_Response({"items": []}))
    _fake_local(monkeypatch, exc=RuntimeError("tesseract unavailable"))
    assert mod.ocr_image(_ns(requests=req), "not-valid-base64") == {
        "ok": False, "err": "ocr nedostupan",
    }


def test_harness_wrapper_uses_defaults_and_forwards_keywords(monkeypatch):
    calls = []

    def fake_core(harness, value, *, lang, psm):
        calls.append((harness, value, lang, psm))
        return {"shape": "dict"}

    monkeypatch.setattr(g, "ocr_image_core", fake_core)
    assert g.ocr_image("payload") == {"shape": "dict"}
    assert g.ocr_image("payload", lang="deu", psm=4) == {"shape": "dict"}
    assert calls == [(g, "payload", "bos+eng", 11), (g, "payload", "deu", 4)]
