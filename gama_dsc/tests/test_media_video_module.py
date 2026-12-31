"""Offline characterization tests for gama_media_video.media_video (no network)."""
import io
import json
import os
import socket
import sys
import types
import urllib.request

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import gama_media_video  # noqa: E402
from gama_media_video import media_video  # noqa: E402


class FakeSock:
    def __init__(self):
        self.closed = False

    def close(self):
        self.closed = True


class FakeResp:
    def __init__(self, data):
        self.data = data

    def read(self):
        return self.data


def make_harness(tmp_path, log_raises=False):
    h = types.SimpleNamespace()
    h.DATA_DIR = str(tmp_path)
    h._LAST_FILE = [None]
    h.logs = []
    h.fb_calls = []

    def _vfi(prompt):
        h.fb_calls.append(prompt)
        return {"ok": True, "via": "fallback", "prompt": prompt}

    def log(msg):
        if log_raises:
            raise RuntimeError("log boom")
        h.logs.append(msg)

    h._video_from_image = _vfi
    h.log = log
    h.os = os
    return h


@pytest.fixture
def env(monkeypatch):
    monkeypatch.delenv("GAMA_COMFY_URL", raising=False)
    monkeypatch.setattr("time.sleep", lambda s: None)
    state = types.SimpleNamespace(conns=[], sock=FakeSock(), conn_err=None)

    def cc(addr, timeout=None):
        state.conns.append((addr, timeout))
        if state.conn_err:
            raise state.conn_err
        return state.sock

    monkeypatch.setattr(socket, "create_connection", cc)

    def no_net(*a, **k):
        raise AssertionError("unexpected network call")

    monkeypatch.setattr(urllib.request, "urlopen", no_net)
    return state


def test_unreachable_falls_back(tmp_path, env):
    h = make_harness(tmp_path)
    env.conn_err = ConnectionRefusedError("no")
    r = media_video(h, "a cat")
    assert r == {"ok": True, "via": "fallback", "prompt": "a cat"}
    assert h.fb_calls == ["a cat"]
    assert env.conns == [(("127.0.0.1", 18188), 2)]
    assert h._LAST_FILE == [None]


def test_unreachable_empty_prompt_still_fallback(tmp_path, env):
    h = make_harness(tmp_path)
    env.conn_err = OSError("x")
    r = media_video(h, "")
    assert r["via"] == "fallback"
    assert h.fb_calls == [""]


def test_custom_url_host_port_parsed(tmp_path, env, monkeypatch):
    monkeypatch.setenv("GAMA_COMFY_URL", "http://example.host:9999/sub")
    h = make_harness(tmp_path)
    env.conn_err = OSError("x")
    media_video(h, "p")
    assert env.conns[0][0] == ("example.host", 9999)


def test_url_without_port_uses_80(tmp_path, env, monkeypatch):
    monkeypatch.setenv("GAMA_COMFY_URL", "http://example.host")
    h = make_harness(tmp_path)
    env.conn_err = OSError("x")
    media_video(h, "p")
    assert env.conns[0][0] == ("example.host", 80)


@pytest.mark.parametrize("p", ["", "   \n", None])
def test_empty_prompt_reachable(tmp_path, env, p):
    h = make_harness(tmp_path)
    r = media_video(h, p)
    assert r == {"ok": False, "err": "no description"}
    assert h.fb_calls == []
    assert env.sock.closed is True


def _install_comfy(monkeypatch, history_seq, raw=b"WEBPDATA", post_err=None):
    calls = {"reqs": [], "urls": []}
    hist = list(history_seq)

    def urlopen(req, timeout=None):
        if isinstance(req, urllib.request.Request):
            calls["reqs"].append(req)
            if post_err:
                raise post_err
            return FakeResp(json.dumps({"prompt_id": "PID"}).encode())
        calls["urls"].append(req)
        if "/history/" in req:
            item = hist.pop(0) if hist else {}
            if isinstance(item, Exception):
                raise item
            return FakeResp(json.dumps(item).encode())
        if "/view?" in req:
            return FakeResp(raw)
        raise AssertionError(req)

    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    return calls


def test_comfy_success(tmp_path, env, monkeypatch):
    h = make_harness(tmp_path)
    done = {"PID": {"outputs": {"8": {"images": [
        {"filename": "gama_video_001.webp", "subfolder": "sf", "type": "temp"}]}}}}
    calls = _install_comfy(monkeypatch, [{}, Exception("poll"), {"PID": {}}, done])
    r = media_video(h, "  a dog running  ")
    fp = os.path.join(str(tmp_path), "out", "vid_gama_video_001.webp")
    assert r["ok"] is True
    assert r["file"] == fp
    assert r["bytes"] == len(b"WEBPDATA")
    assert r["file_marker"] == "[FILE: %s]" % fp
    assert r["say"] == "AI video (16 frames, AnimateDiff Lightning).\n\n[FILE: %s]" % fp
    assert r["download"] == "/download?path=" + fp
    assert r["via"] == "comfyui"
    assert open(fp, "rb").read() == b"WEBPDATA"
    assert h._LAST_FILE[0] == fp
    assert h.fb_calls == []
    # POST request
    rq = calls["reqs"][0]
    assert rq.full_url == "http://127.0.0.1:18188/prompt"
    body = json.loads(rq.data)
    assert body["prompt"]["2"]["inputs"]["text"] == "a dog running"
    assert body["prompt"]["8"]["class_type"] == "SaveAnimatedWEBP"
    assert rq.get_header("Content-type") == "application/json"
    # polling + view url
    assert sum("/history/PID" in u for u in calls["urls"]) == 4
    assert calls["urls"][-1].endswith("/view?filename=gama_video_001.webp&subfolder=sf&type=temp")


def test_comfy_view_defaults(tmp_path, env, monkeypatch):
    h = make_harness(tmp_path)
    done = {"PID": {"outputs": {"8": {"images": [{"filename": "a.webp"}]}}}}
    calls = _install_comfy(monkeypatch, [done])
    r = media_video(h, "x")
    assert r["ok"] is True
    assert calls["urls"][-1].endswith("/view?filename=a.webp&subfolder=&type=output")


def test_comfy_long_prompt_passed_through(tmp_path, env, monkeypatch):
    h = make_harness(tmp_path)
    long_p = "word " * 5000
    done = {"PID": {"outputs": {"8": {"images": [{"filename": "l.webp"}]}}}}
    calls = _install_comfy(monkeypatch, [done])
    r = media_video(h, long_p)
    assert r["ok"] is True
    body = json.loads(calls["reqs"][0].data)
    assert body["prompt"]["2"]["inputs"]["text"] == long_p.strip()


def test_comfy_post_error_fallback_and_log(tmp_path, env, monkeypatch):
    h = make_harness(tmp_path)
    _install_comfy(monkeypatch, [], post_err=RuntimeError("E" * 200))
    r = media_video(h, "q")
    assert r["via"] == "fallback"
    assert h.fb_calls == ["q"]
    assert len(h.logs) == 1
    assert h.logs[0].startswith("VIDEO_COMFY_V1 fail (" + "E" * 80 + ") -> image+ffmpeg fallback")
    assert "E" * 81 not in h.logs[0]
    assert h._LAST_FILE == [None]


def test_comfy_error_log_failure_swallowed(tmp_path, env, monkeypatch):
    h = make_harness(tmp_path, log_raises=True)
    _install_comfy(monkeypatch, [], post_err=RuntimeError("x"))
    r = media_video(h, "q")
    assert r["via"] == "fallback"


def test_comfy_timeout_exhausted_falls_back(tmp_path, env, monkeypatch):
    h = make_harness(tmp_path)
    calls = _install_comfy(monkeypatch, [])  # always empty history
    r = media_video(h, "q")
    assert r["via"] == "fallback"
    assert sum("/history/" in u for u in calls["urls"]) == 90
    assert h.logs == []
    assert h._LAST_FILE == [None]


def test_comfy_images_empty_keeps_polling(tmp_path, env, monkeypatch):
    h = make_harness(tmp_path)
    pend = {"PID": {"outputs": {"8": {"images": []}}}}
    done = {"PID": {"outputs": {"8": {"images": [{"filename": "z.webp"}]}}}}
    _install_comfy(monkeypatch, [pend, done])
    assert media_video(h, "q")["via"] == "comfyui"


def test_view_error_falls_back(tmp_path, env, monkeypatch):
    h = make_harness(tmp_path)
    done = {"PID": {"outputs": {"8": {"images": [{"filename": "z.webp"}]}}}}
    calls = _install_comfy(monkeypatch, [done])
    orig = urllib.request.urlopen

    def uo(req, timeout=None):
        if isinstance(req, str) and "/view?" in req:
            raise OSError("view fail")
        return orig(req, timeout=timeout)

    monkeypatch.setattr(urllib.request, "urlopen", uo)
    r = media_video(h, "q")
    assert r["via"] == "fallback"
    assert "view fail" in h.logs[0]
    assert h._LAST_FILE == [None]


def test_custom_base_url_used_for_requests(tmp_path, env, monkeypatch):
    monkeypatch.setenv("GAMA_COMFY_URL", "http://cf:1234")
    h = make_harness(tmp_path)
    done = {"PID": {"outputs": {"8": {"images": [{"filename": "c.webp"}]}}}}
    calls = _install_comfy(monkeypatch, [done])
    media_video(h, "q")
    assert calls["reqs"][0].full_url == "http://cf:1234/prompt"
    assert calls["urls"][0] == "http://cf:1234/history/PID"
    assert env.conns[0][0] == ("cf", 1234)


def test_out_dir_created_existing_ok(tmp_path, env, monkeypatch):
    (tmp_path / "out").mkdir()
    h = make_harness(tmp_path)
    done = {"PID": {"outputs": {"8": {"images": [{"filename": "e.webp"}]}}}}
    _install_comfy(monkeypatch, [done])
    assert media_video(h, "q")["ok"] is True
    assert (tmp_path / "out" / "vid_e.webp").exists()


def test_wrapper_forwarding(monkeypatch):
    import gama_harness as gh
    seen = {}

    def fake(harness, prompt):
        seen["a"] = (harness, prompt)
        return {"ok": True, "sentinel": 1}

    monkeypatch.setattr(gh, "media_video_core", fake)
    r = gh.media_video("hello")
    assert r == {"ok": True, "sentinel": 1}
    assert seen["a"][0] is gh and seen["a"][1] == "hello"
