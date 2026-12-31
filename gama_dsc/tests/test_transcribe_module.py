"""Offline characterization tests for gama_transcribe.transcribe and the
harness wrapper g.transcribe. No real audio, no network."""
import base64
import os as _real_os
import types

import pytest

import gama_transcribe as gt
import gama_harness as g

RAW = b"RIFFfakeaudio"
B64 = base64.b64encode(RAW).decode()


class _Resp:
    def __init__(self, payload=None, exc=None):
        self._p, self._e = payload, exc

    def json(self):
        if self._e:
            raise self._e
        return self._p


class _FakeRequests:
    def __init__(self, payload=None, exc=None, json_exc=None):
        self.payload, self.exc, self.json_exc = payload, exc, json_exc
        self.calls = []

    def post(self, url, **kw):
        self.calls.append((url, kw))
        if self.exc:
            raise self.exc
        return _Resp(self.payload, self.json_exc)


def _ns(**kw):
    """Fake harness namespace with all 7 deps: CONFIG,_deepgram_stt,_fs_ok,_voice_stt,json,os,requests."""
    import json as _json
    calls = {"voice": [], "dg": [], "fs_ok": []}
    environ = kw.pop("environ", {})
    fs_ok = kw.pop("fs_ok", True)
    voice = kw.pop("voice", lambda p, timeout=30: {"ok": False})
    dg = kw.pop("dg", lambda raw, lang, ct: None)
    requests = kw.pop("requests", _FakeRequests({"result": {"text": "api text"}}))
    config = kw.pop("CONFIG", {})

    def _voice(p, timeout=30):
        calls["voice"].append((p, timeout))
        return voice(p, timeout=timeout)

    def _dg(raw, lang, ct):
        calls["dg"].append((raw, lang, ct))
        return dg(raw, lang, ct)

    def _fsok(p):
        calls["fs_ok"].append(p)
        return fs_ok

    fos = types.SimpleNamespace(path=_real_os.path, environ=environ, fdopen=_real_os.fdopen)
    ns = types.SimpleNamespace(CONFIG=config, _deepgram_stt=_dg, _fs_ok=_fsok, _voice_stt=_voice,
                               json=_json, os=fos, requests=requests)
    ns.calls = calls
    return ns


@pytest.fixture
def audio(tmp_path):
    p = tmp_path / "a.mp3"
    p.write_bytes(RAW)
    return str(p)


# ---- requests / input selection -------------------------------------------

def test_requests_missing():
    assert gt.transcribe(_ns(requests=None), b64=B64) == {"ok": False, "err": "requests is not installed"}


def test_none_given():
    assert gt.transcribe(_ns()) == {"ok": False, "err": "daj path ili b64 audio"}


def test_missing_path_no_b64():
    assert gt.transcribe(_ns(), path="/nonexistent/x.wav")["err"] == "daj path ili b64 audio"


def test_fs_denied_path():
    ns = _ns(fs_ok=False)
    assert gt.transcribe(ns, path=__file__) == {"ok": False, "err": "daj path ili b64 audio"}
    assert ns.calls["fs_ok"] == [__file__]


def test_path_allowed_reads_file(audio):
    ns = _ns(dg=lambda r, l, c: {"ok": True, "text": "dg"})
    out = gt.transcribe(ns, path=audio)
    assert out == {"ok": True, "text": "dg"}
    assert ns.calls["dg"] == [(RAW, "bs", "audio/mpeg")]


def test_b64_skips_fs_check():
    ns = _ns(dg=lambda r, l, c: {"ok": True, "text": "x"})
    gt.transcribe(ns, b64=B64)
    assert ns.calls["fs_ok"] == []
    assert ns.calls["dg"] == [(RAW, "bs", "audio/wav")]


def test_both_b64_wins(audio):
    other = base64.b64encode(b"OTHER").decode()
    ns = _ns(dg=lambda r, l, c: {"ok": True})
    gt.transcribe(ns, path=audio, b64=other)
    assert ns.calls["dg"][0][0] == b"OTHER"
    assert ns.calls["dg"][0][2] == "audio/mpeg"  # ext still from path
    assert ns.calls["fs_ok"] == []


# ---- quality ---------------------------------------------------------------

@pytest.mark.parametrize("q", ["cloud", "ACCURATE", "Deepgram"])
def test_cloud_quality_skips_voice(q):
    ns = _ns(voice=lambda p, timeout=30: {"ok": True, "text": "local"},
             dg=lambda r, l, c: {"ok": True, "text": "dg"})
    out = gt.transcribe(ns, b64=B64, quality=q)
    assert out["text"] == "dg" and ns.calls["voice"] == []


def test_default_quality_cloud_when_env_unset():
    ns = _ns(dg=lambda r, l, c: {"ok": True, "text": "dg"})
    gt.transcribe(ns, b64=B64)
    assert ns.calls["voice"] == []


def test_env_quality_local_used(audio):
    ns = _ns(environ={"GAMA_STT_QUALITY": "fast"},
             voice=lambda p, timeout=30: {"ok": True, "text": "loc", "ms": 5})
    out = gt.transcribe(ns, path=audio, lang="en")
    assert out == {"ok": True, "text": "loc", "via": "voice-service", "lang": "en", "ms": 5}
    assert ns.calls["voice"] == [(audio, 30)]


def test_custom_quality_local_b64_uses_tempfile():
    seen = {}

    def voice(p, timeout=30):
        seen["p"] = p
        seen["data"] = open(p, "rb").read()
        _real_os.remove(p)
        return {"ok": True, "text": " hi "}

    out = gt.transcribe(_ns(voice=voice), b64=B64, quality="fast")
    assert out["via"] == "voice-service" and out["ms"] is None and out["lang"] == "bs"
    assert seen["p"].endswith(".wav") and seen["data"] == RAW


def test_invalid_quality_treated_as_local_then_falls_through():
    ns = _ns(voice=lambda p, timeout=30: {"ok": False},
             dg=lambda r, l, c: {"ok": True, "text": "dg"})
    out = gt.transcribe(ns, b64=B64, quality="bogus")
    assert len(ns.calls["voice"]) == 1 and out["text"] == "dg"


# ---- local failure modes ----------------------------------------------------

@pytest.mark.parametrize("res", [{"ok": True, "text": "  "}, {"ok": True}, {"ok": False, "text": "t"}])
def test_voice_empty_or_not_ok_falls_to_deepgram(res, audio):
    ns = _ns(voice=lambda p, timeout=30: res, dg=lambda r, l, c: {"ok": True, "text": "dg"})
    assert gt.transcribe(ns, path=audio, quality="fast")["text"] == "dg"


def test_voice_exception_swallowed(audio):
    def boom(p, timeout=30):
        raise TimeoutError("slow")
    ns = _ns(voice=boom, dg=lambda r, l, c: {"ok": True, "text": "dg"})
    assert gt.transcribe(ns, path=audio, quality="fast")["text"] == "dg"


def test_invalid_b64_local_exception_then_api_fallback():
    fake = _FakeRequests({"result": {"text": "api"}})
    ns = _ns(requests=fake)
    out = gt.transcribe(ns, b64="!!notb64!!", quality="fast")
    assert ns.calls["dg"] == []  # empty raw -> deepgram skipped
    assert out["ok"] is True and out["text"] == "api"
    assert fake.calls[0][1]["json"]["arguments"]["params"]["file_b64"] == "!!notb64!!"


# ---- deepgram ---------------------------------------------------------------

@pytest.mark.parametrize("ext,ct", [("wav", "audio/wav"), ("mp3", "audio/mpeg"), ("ogg", "audio/ogg"),
                                    ("opus", "audio/opus"), ("m4a", "audio/mp4"), ("MP4", "audio/mp4"),
                                    ("webm", "audio/webm"), ("flac", "audio/flac"), ("xyz", "audio/wav")])
def test_content_type_map(tmp_path, ext, ct):
    p = tmp_path / ("f." + ext)
    p.write_bytes(RAW)
    ns = _ns(dg=lambda r, l, c: {"ok": True})
    gt.transcribe(ns, path=str(p), lang="de")
    assert ns.calls["dg"] == [(RAW, "de", ct)]


def test_deepgram_falsy_goes_to_api():
    fake = _FakeRequests({"result": {"text": "api"}})
    out = gt.transcribe(_ns(requests=fake), b64=B64)
    assert out["text"] == "api" and len(fake.calls) == 1


def test_deepgram_exception_propagates():
    def boom(r, l, c):
        raise RuntimeError("dg down")
    with pytest.raises(RuntimeError):
        gt.transcribe(_ns(dg=boom), b64=B64)


# ---- API fallback -----------------------------------------------------------

def test_api_request_shape_and_token_env():
    fake = _FakeRequests({"result": {"text": "t"}})
    ns = _ns(requests=fake, environ={"GAMA_HC_TOKEN": "envtok"}, CONFIG={"hc_tok": "cfg"})
    gt.transcribe(ns, b64=B64, lang="en")
    url, kw = fake.calls[0]
    assert url == "http://127.0.0.1:8079/call"
    assert kw["json"] == {"name": "media", "arguments": {"action": "stt", "params": {"file_b64": B64, "lang": "en"}}}
    assert kw["headers"] == {"X-Token": "envtok"} and kw["timeout"] == 120


def test_api_token_from_config_and_empty():
    f1 = _FakeRequests({"result": {"text": "t"}})
    gt.transcribe(_ns(requests=f1, CONFIG={"hc_tok": "cfg"}), b64=B64)
    assert f1.calls[0][1]["headers"] == {"X-Token": "cfg"}
    f2 = _FakeRequests({"result": {"text": "t"}})
    gt.transcribe(_ns(requests=f2), b64=B64)
    assert f2.calls[0][1]["headers"] == {"X-Token": ""}


def test_api_result_dict_nested_text():
    out = gt.transcribe(_ns(requests=_FakeRequests({"result": {"text": "top", "result": {"text": "inner"}}})), b64=B64)
    assert out["text"] == "top"
    out = gt.transcribe(_ns(requests=_FakeRequests({"result": {"result": {"text": "inner"}}})), b64=B64)
    assert out["text"] == "inner" and out["ok"] is True


def test_api_result_json_string():
    out = gt.transcribe(_ns(requests=_FakeRequests({"result": '{"text": "from json"}'})), b64=B64)
    assert out["ok"] is True and out["text"] == "from json"
    assert out["raw"] == str({"text": "from json"})


def test_api_result_plain_string_wrapped():
    out = gt.transcribe(_ns(requests=_FakeRequests({"result": "plain words"})), b64=B64)
    assert out == {"ok": True, "text": "plain words", "raw": str({"text": "plain words"})}


def test_api_empty_text_not_ok():
    out = gt.transcribe(_ns(requests=_FakeRequests({"result": {"text": ""}})), b64=B64)
    assert out["ok"] is False and out["text"] == ""


@pytest.mark.parametrize("payload", [None, {}, {"result": None}, {"result": 5}, {"result": ["x"]}])
def test_api_odd_payloads_no_text(payload):
    out = gt.transcribe(_ns(requests=_FakeRequests(payload)), b64=B64)
    assert out["ok"] is False and not out["text"]
    assert "raw" in out


def test_api_raw_truncated_to_200():
    out = gt.transcribe(_ns(requests=_FakeRequests({"result": {"text": "a" * 500}})), b64=B64)
    assert len(out["raw"]) == 200 and out["ok"] is True


def test_api_post_error():
    out = gt.transcribe(_ns(requests=_FakeRequests(exc=TimeoutError("read timed out"))), b64=B64)
    assert out == {"ok": False, "err": "stt: read timed out"}


def test_api_json_error_and_truncation():
    out = gt.transcribe(_ns(requests=_FakeRequests(json_exc=ValueError("x" * 300))), b64=B64)
    assert out["ok"] is False and out["err"] == "stt: " + "x" * 150


# ---- harness wrapper --------------------------------------------------------

def test_wrapper_defaults_and_harness_passed(monkeypatch):
    cap = {}

    def fake(harness, **kw):
        cap["h"], cap["kw"] = harness, kw
        return {"ok": True}

    monkeypatch.setattr(g, "transcribe_core", fake)
    assert g.transcribe() == {"ok": True}
    assert cap["h"] is g
    assert cap["kw"] == {"path": None, "b64": None, "lang": "bs", "quality": None}


def test_wrapper_forwards_keywords(monkeypatch):
    cap = {}
    monkeypatch.setattr(g, "transcribe_core", lambda h, **kw: cap.update(kw) or "r")
    assert g.transcribe("/p.wav", "QQ", "en", "fast") == "r"
    assert cap == {"path": "/p.wav", "b64": "QQ", "lang": "en", "quality": "fast"}


def test_wrapper_end_to_end_with_patched_harness(monkeypatch):
    monkeypatch.setattr(g, "requests", _FakeRequests({"result": {"text": "e2e"}}))
    monkeypatch.setattr(g, "_deepgram_stt", lambda raw, lang, ct: None)
    out = g.transcribe(b64=B64, quality="cloud")
    assert out["ok"] is True and out["text"] == "e2e"
