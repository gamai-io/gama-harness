"""Offline characterization tests for gama_tts_save.tts_save (no audio, no network)."""
import os
import re
import subprocess
import sys
import types

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import gama_tts_save  # noqa: E402
from gama_tts_save import tts_save  # noqa: E402


class FakeResp:
    def __init__(self, ok=True, content=b"MP3DATA", status_code=200):
        self.ok = ok
        self.content = content
        self.status_code = status_code


class FakeRequests:
    def __init__(self, resp=None, exc=None):
        self.resp = resp or FakeResp()
        self.exc = exc
        self.calls = []

    def post(self, url, data=None, timeout=None):
        self.calls.append({"url": url, "data": data, "timeout": timeout})
        if self.exc:
            raise self.exc
        return self.resp


class FakeTime:
    def time(self):
        return 1234.5


def make_h(tmp_path, voice=None, requests="default"):
    logs = []
    voice_calls = []

    def _voice_tts(text):
        voice_calls.append(text)
        return voice if voice is not None else {"ok": False, "err": "no voice"}

    h = types.SimpleNamespace(
        DATA_DIR=str(tmp_path),
        _voice_tts=_voice_tts,
        log=logs.append,
        os=os,
        requests=FakeRequests() if requests == "default" else requests,
        time=FakeTime(),
    )
    h.logs = logs
    h.voice_calls = voice_calls
    return h


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.setenv("GAMA_PIPER_VOICE", "/x/voice.onnx")
    monkeypatch.setenv("GAMA_PIPER_BIN", "/x/bin/python")


def fake_run_factory(calls, piper=None, ffmpeg=None, edge=None, raise_piper=None):
    """piper/ffmpeg/edge: bytes to write to the output file (None = nothing)."""
    def run(cmd, **kw):
        calls.append((cmd, kw))
        if "piper" in cmd:
            if raise_piper:
                raise raise_piper
            if piper is not None:
                with open(cmd[cmd.index("-f") + 1], "wb") as f:
                    f.write(piper)
            return types.SimpleNamespace(returncode=0 if piper is not None else 1)
        if cmd[0] == "ffmpeg":
            if ffmpeg is not None:
                with open(cmd[-1], "wb") as f:
                    f.write(ffmpeg)
            return types.SimpleNamespace(returncode=0 if ffmpeg is not None else 1)
        if cmd[0] == "edge-tts":
            if edge is not None:
                with open(cmd[-1], "wb") as f:
                    f.write(edge)
            return types.SimpleNamespace(returncode=0)
        raise AssertionError(cmd)
    return run


def test_voice_neural_success_short_circuits(tmp_path, monkeypatch):
    v = {"ok": True, "path": "/p.mp3"}
    h = make_h(tmp_path, voice=v)
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: pytest.fail("no subprocess"))
    assert tts_save(h, "zdravo") is v
    assert h.voice_calls == ["zdravo"]
    assert h.requests.calls == []


def test_voice_failure_falls_to_piper_mp3(tmp_path, monkeypatch):
    h = make_h(tmp_path)
    calls = []
    monkeypatch.setattr(subprocess, "run", fake_run_factory(calls, piper=b"WAV", ffmpeg=b"MP3!"))
    r = tts_save(h, 42)
    assert r["ok"] and r["via"] == "piper-offline"
    assert r["path"] == r["file"] and r["path"].endswith(".mp3")
    assert r["bytes"] == 4
    assert r["file_marker"] == "[FILE: %s]" % r["path"]
    assert r["say"] == "Voice message (offline).\n[FILE: %s]" % r["path"]
    assert os.listdir(tmp_path / "out") == [os.path.basename(r["path"])]
    cmd, kw = calls[0]
    assert cmd == ["/x/bin/python", "-m", "piper", "-m", "/x/voice.onnx", "-c", "/x/voice.onnx.json",
                   "-f", cmd[-1]]
    assert kw["input"] == "42" and kw["timeout"] == 60 and kw["text"] is True
    assert h.requests.calls == []


def test_piper_filename_pattern(tmp_path, monkeypatch):
    h = make_h(tmp_path)
    monkeypatch.setattr(subprocess, "run", fake_run_factory([], piper=b"W", ffmpeg=b"M"))
    r = tts_save(h, "x")
    assert re.fullmatch(r"say_1234500_%d\.mp3" % os.getpid(), os.path.basename(r["path"]))
    assert os.path.dirname(r["path"]) == str(tmp_path / "out")


def test_piper_ffmpeg_fail_returns_wav(tmp_path, monkeypatch):
    h = make_h(tmp_path)
    monkeypatch.setattr(subprocess, "run", fake_run_factory([], piper=b"WAVDATA", ffmpeg=None))
    r = tts_save(h, "x")
    assert r["ok"] and r["path"].endswith(".wav") and r["bytes"] == 7
    assert os.listdir(tmp_path / "out") == [os.path.basename(r["path"])]


def test_piper_failure_falls_to_cloud(tmp_path, monkeypatch):
    h = make_h(tmp_path)
    monkeypatch.setattr(subprocess, "run", fake_run_factory([], piper=None))
    r = tts_save(h, "zdravo")
    assert r["ok"] and r["path"].endswith(".mp3") and "via" not in r
    assert r["bytes"] == 7 and r["say"] == "Voice message.\n[FILE: %s]" % r["path"]
    with open(r["path"], "rb") as f:
        assert f.read() == b"MP3DATA"
    c = h.requests.calls[0]
    assert c["url"] == "http://127.0.0.1:8096/tts" and c["timeout"] == 90
    assert c["data"] == {"text": "zdravo", "voice": "bs-BA-GoranNeural"}


def test_piper_exception_logged_and_truncated(tmp_path, monkeypatch):
    h = make_h(tmp_path)
    monkeypatch.setattr(subprocess, "run", fake_run_factory([], raise_piper=OSError("e" * 300)))
    r = tts_save(h, "x")
    assert r["ok"]
    assert len(h.logs) == 1
    assert h.logs[0].startswith("PIPER_TTS_LOCAL_V1 skip: ")
    assert len(h.logs[0]) == len("PIPER_TTS_LOCAL_V1 skip: ") + 120


def test_piper_exception_with_broken_log_ignored(tmp_path, monkeypatch):
    h = make_h(tmp_path)

    def bad(_m):
        raise RuntimeError("log dead")
    h.log = bad
    monkeypatch.setattr(subprocess, "run",
                        fake_run_factory([], raise_piper=subprocess.TimeoutExpired("p", 60)))
    assert tts_save(h, "x")["ok"] is True


def test_requests_none(tmp_path, monkeypatch):
    h = make_h(tmp_path, requests=None)
    monkeypatch.setattr(subprocess, "run", fake_run_factory([], piper=None))
    assert tts_save(h, "x") == {"ok": False, "err": "requests is not installed"}


def test_cloud_not_ok_falls_to_edge(tmp_path, monkeypatch):
    h = make_h(tmp_path, requests=FakeRequests(FakeResp(ok=False, content=b"", status_code=500)))
    calls = []
    monkeypatch.setattr(subprocess, "run", fake_run_factory(calls, piper=None, edge=b"EDGE"))
    r = tts_save(h, "tekst")
    assert r["ok"] and r["bytes"] == 4 and r["path"].endswith(".mp3")
    cmd, kw = calls[-1]
    assert cmd[:5] == ["edge-tts", "--voice", "bs-BA-GoranNeural", "--text", "tekst"]
    assert kw["timeout"] == 90


def test_cloud_empty_content_and_edge_empty_gives_http_err(tmp_path, monkeypatch):
    h = make_h(tmp_path, requests=FakeRequests(FakeResp(ok=True, content=b"", status_code=503)))
    monkeypatch.setattr(subprocess, "run", fake_run_factory([], piper=None, edge=None))
    assert tts_save(h, "x") == {"ok": False, "err": "tts http 503"}


def test_edge_exception_swallowed(tmp_path, monkeypatch):
    h = make_h(tmp_path, requests=FakeRequests(FakeResp(ok=False, content=b"", status_code=404)))

    def run(cmd, **kw):
        if "piper" in cmd:
            return types.SimpleNamespace(returncode=1)
        raise FileNotFoundError("edge-tts")
    monkeypatch.setattr(subprocess, "run", run)
    assert tts_save(h, "x") == {"ok": False, "err": "tts http 404"}


@pytest.mark.parametrize("exc", [TimeoutError("slow"), ConnectionError("refused")])
def test_requests_errors(tmp_path, monkeypatch, exc):
    h = make_h(tmp_path, requests=FakeRequests(exc=exc))
    monkeypatch.setattr(subprocess, "run", fake_run_factory([], piper=None))
    assert tts_save(h, "x") == {"ok": False, "err": "tts: %s" % exc}


def test_no_validation_or_truncation_text_passed_verbatim(tmp_path, monkeypatch):
    h = make_h(tmp_path)
    monkeypatch.setattr(subprocess, "run", fake_run_factory([], piper=None))
    long = "a" * 5000
    tts_save(h, long)
    assert h.voice_calls == [long]
    assert h.requests.calls[0]["data"]["text"] == long
    tts_save(h, None)
    assert h.requests.calls[1]["data"]["text"] == "None"
    tts_save(h, "")
    assert h.requests.calls[2]["data"]["text"] == ""


def test_out_dir_created_for_cloud(tmp_path, monkeypatch):
    h = make_h(tmp_path)
    monkeypatch.setattr(subprocess, "run", fake_run_factory([], piper=None))
    r = tts_save(h, "x")
    assert (tmp_path / "out").is_dir() and os.path.exists(r["path"])


def test_wrapper_forwards_to_module():
    src = open(os.path.join(ROOT, "gama_harness.py"), encoding="utf-8").read()
    assert "from gama_tts_save import tts_save as tts_save_core" in src
    assert re.search(r"def tts_save\(text\):\n\s+return tts_save_core\(sys\.modules\[__name__\], text\)", src)
    assert gama_tts_save.tts_save.__name__ == "tts_save"
