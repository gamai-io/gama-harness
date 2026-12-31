"""Offline characterization tests for gama_video_from_image.video_from_image and
the harness wrapper g._video_from_image. No real network / ffmpeg / gama-media."""
import json as _json
import os as _real_os
import subprocess
import sys
import time as _real_time
import types
import urllib.request

import pytest

import gama_video_from_image as gvi
import gama_harness as g

BIG = b"J" * 6000  # > 5000 bytes: accepted as image
NOW = 1700000000.0


class _FakeTime:
    def __init__(self):
        self.sleeps = []

    def time(self):
        return NOW

    def sleep(self, s):
        self.sleeps.append(s)


def _ns(tmp_path):
    return types.SimpleNamespace(DATA_DIR=str(tmp_path), json=_json, os=_real_os, time=_FakeTime())


class _Resp:
    def __init__(self, data):
        self._d = data

    def read(self):
        return self._d


class _CP:
    def __init__(self, returncode=0, stdout="", stderr=""):
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr


@pytest.fixture
def env(tmp_path, monkeypatch):
    """Fake network + subprocess. Behaviour is scripted via the returned object."""
    e = types.SimpleNamespace(
        h=_ns(tmp_path),
        urls=[],
        url_timeouts=[],
        url_script=[],  # items: bytes | Exception ; exhausted -> BIG
        runs=[],
        media_script={},  # model -> CP | Exception
        ffmpeg=None,  # callable(cmd) -> CP | raises; default writes 2000-byte file
        tmp=tmp_path,
    )

    def fake_urlopen(url, timeout=None):
        e.urls.append(url)
        e.url_timeouts.append(timeout)
        item = e.url_script.pop(0) if e.url_script else BIG
        if isinstance(item, Exception):
            raise item
        return _Resp(item)

    def fake_run(cmd, **kw):
        e.runs.append((list(cmd), kw))
        if cmd[0] == "gama-media":
            r = e.media_script.get(cmd[cmd.index("--model") + 1], _CP(1, ""))
            if isinstance(r, Exception):
                raise r
            return r
        if cmd[0] == "ffmpeg":
            if e.ffmpeg:
                return e.ffmpeg(cmd)
            with open(cmd[-1], "wb") as f:
                f.write(b"v" * 2000)
            return _CP(0)
        raise AssertionError(cmd)

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setattr(subprocess, "run", fake_run)
    # PIL unavailable by default (import raises ImportError)
    monkeypatch.setitem(sys.modules, "PIL", None)
    return e


def _out(e, name):
    return _real_os.path.join(str(e.tmp), "out", name)


def _stamp():
    return int(NOW)


# ---------------------------------------------------------------- success path
def test_success_result_shape_and_naming(env):
    r = gvi.video_from_image(env.h, "a red fox")
    mp4 = _out(env, "vid_%d.mp4" % _stamp())
    assert r == {
        "ok": True,
        "file": mp4,
        "bytes": 2000,
        "file_marker": "[FILE: %s]" % mp4,
        "say": "Video (5s, slika + zoom) napravljen.\n[FILE: %s]" % mp4,
        "download": "/download?path=" + mp4,
        "via": "image+ffmpeg",
    }
    assert _real_os.path.isfile(mp4)
    # image saved with the expected name, with fetched bytes
    img = _out(env, "vimg_%d.jpg" % _stamp())
    with open(img, "rb") as f:
        assert f.read() == BIG
    assert len(env.urls) == 1


def test_out_dir_created(env):
    assert not _real_os.path.exists(_real_os.path.join(str(env.tmp), "out"))
    gvi.video_from_image(env.h, "x")
    assert _real_os.path.isdir(_real_os.path.join(str(env.tmp), "out"))


def test_pollinations_url_format_and_timeout(env):
    gvi.video_from_image(env.h, "a b&c")
    u = env.urls[0]
    assert u.startswith("https://image.pollinations.ai/prompt/a%20b%26c?width=768&height=768&nologo=true&seed=")
    seed = int(u.rsplit("seed=", 1)[1])
    assert seed == int(NOW * 1000 + 0) % 1000000
    assert env.url_timeouts == [40]


def test_prompt_truncated_to_300_chars_in_url(env):
    gvi.video_from_image(env.h, "a" * 500)
    path = env.urls[0].split("/prompt/", 1)[1].split("?", 1)[0]
    assert path == "a" * 300


def test_prompt_coerced_to_str(env):
    r = gvi.video_from_image(env.h, 12345)
    assert r["ok"] is True
    assert "/prompt/12345?" in env.urls[0]


def test_empty_prompt_still_runs(env):
    r = gvi.video_from_image(env.h, "")
    assert r["ok"] is True
    assert "/prompt/?" in env.urls[0]


# ---------------------------------------------------------------- retries
def test_retry_seed_differs_per_attempt(env):
    env.url_script = [b"", b"x" * 10, BIG]
    gvi.video_from_image(env.h, "p")
    seeds = [int(u.rsplit("seed=", 1)[1]) for u in env.urls]
    assert seeds == [int(NOW * 1000 + a * 7) % 1000000 for a in range(3)]
    assert len(set(seeds)) == 3


def test_empty_then_small_then_success(env):
    env.url_script = [b"", b"x" * 5000, BIG]  # exactly 5000 is rejected (> 5000)
    r = gvi.video_from_image(env.h, "p")
    assert r["ok"] is True
    assert len(env.urls) == 3
    assert env.h.time.sleeps == [1.5, 1.5]  # sleep after each failed attempt only
    assert not any(c[0][0] == "gama-media" for c in env.runs)


def test_exception_then_success(env):
    env.url_script = [OSError("boom"), BIG]
    r = gvi.video_from_image(env.h, "p")
    assert r["ok"] is True
    assert len(env.urls) == 2
    assert env.h.time.sleeps == [1.5]


def test_success_first_attempt_no_sleep(env):
    gvi.video_from_image(env.h, "p")
    assert env.h.time.sleeps == []


def test_three_attempts_then_fallback_to_gama_media(env):
    env.url_script = [OSError("a"), b"", b"tiny"]
    # media fallback produces a real file
    img = env.tmp / "media.jpg"
    img.write_bytes(b"i")
    env.media_script["pollinations"] = _CP(0, "log line\n" + _json.dumps({"path": str(img)}))
    r = gvi.video_from_image(env.h, "p")
    assert len(env.urls) == 3
    assert env.h.time.sleeps == [1.5, 1.5, 1.5]
    media_calls = [c for c in env.runs if c[0][0] == "gama-media"]
    assert len(media_calls) == 1  # stops at first model that yields a file
    cmd, kw = media_calls[0]
    assert cmd == ["gama-media", "img", "p", "--model", "pollinations", "--json"]
    assert kw == {"capture_output": True, "text": True, "timeout": 60}
    ff = [c for c in env.runs if c[0][0] == "ffmpeg"][0][0]
    assert ff[ff.index("-i") + 1] == str(img)
    assert r["ok"] is True


def test_media_second_model_cf_used(env):
    env.url_script = [b""] * 3
    img = env.tmp / "cf.jpg"
    img.write_bytes(b"i")
    env.media_script["pollinations"] = _CP(0, _json.dumps({"path": "/nonexistent.jpg"}))
    env.media_script["cf"] = _CP(0, _json.dumps({"path": str(img)}))
    r = gvi.video_from_image(env.h, "p")
    models = [c[0][c[0].index("--model") + 1] for c in env.runs if c[0][0] == "gama-media"]
    assert models == ["pollinations", "cf"]
    assert r["ok"] is True


def test_media_exceptions_and_bad_json_fall_to_placeholder_fail(env):
    env.url_script = [b""] * 3
    env.media_script["pollinations"] = subprocess.TimeoutExpired("gama-media", 60)
    env.media_script["cf"] = _CP(0, "not json at all")
    r = gvi.video_from_image(env.h, "p")
    # PIL is blocked -> no placeholder -> error
    assert r == {"ok": False, "err": "video: no image even for placeholder"}
    assert not any(c[0][0] == "ffmpeg" for c in env.runs)


def test_media_empty_stdout_handled(env):
    env.url_script = [b""] * 3
    env.media_script["pollinations"] = _CP(0, "")
    env.media_script["cf"] = _CP(0, None)
    r = gvi.video_from_image(env.h, "p")
    assert r["ok"] is False


# ---------------------------------------------------------------- placeholder
def test_placeholder_via_stub_pil(env, monkeypatch):
    env.url_script = [b""] * 3
    drawn = {}

    class _Img:
        def save(self, path, fmt, quality=None):
            drawn["save"] = (path, fmt, quality)
            with open(path, "wb") as f:
                f.write(b"p")

    class _Draw:
        def line(self, *a, **k):
            drawn["lines"] = drawn.get("lines", 0) + 1

        def text(self, pos, txt, fill=None):
            drawn["text"] = (pos, txt)

    image = types.SimpleNamespace(new=lambda mode, size: (drawn.setdefault("new", (mode, size)), _Img())[1])
    draw = types.SimpleNamespace(Draw=lambda im: _Draw())
    pil = types.ModuleType("PIL")
    pil.Image = image
    pil.ImageDraw = draw
    monkeypatch.setitem(sys.modules, "PIL", pil)
    r = gvi.video_from_image(env.h, "q" * 100)
    ph = _out(env, "vimg_ph_%d.jpg" % _stamp())
    assert drawn["new"] == ("RGB", (768, 768))
    assert drawn["lines"] == 768
    assert drawn["save"] == (ph, "JPEG", 85)
    assert drawn["text"] == ((30, 700), "GAMA video placeholder: " + "q" * 60)
    assert r["ok"] is True
    ff = [c for c in env.runs if c[0][0] == "ffmpeg"][0][0]
    assert ff[ff.index("-i") + 1] == ph


def test_no_image_anywhere_returns_error(env):
    env.url_script = [b""] * 3
    r = gvi.video_from_image(env.h, "p")
    assert r == {"ok": False, "err": "video: no image even for placeholder"}


# ---------------------------------------------------------------- ffmpeg
def test_ffmpeg_command_exact(env):
    gvi.video_from_image(env.h, "p")
    cmd, kw = [c for c in env.runs if c[0][0] == "ffmpeg"][0]
    img = _out(env, "vimg_%d.jpg" % _stamp())
    mp4 = _out(env, "vid_%d.mp4" % _stamp())
    vf = "scale=640:-2,zoompan=z='min(zoom+0.0015,1.25)':d=125:s=640x640:fps=25,format=yuv420p"
    assert cmd == ["ffmpeg", "-y", "-loglevel", "error", "-loop", "1", "-i", img, "-t", "5",
                   "-vf", vf, "-c:v", "libx264", "-preset", "veryfast", "-movflags", "+faststart", mp4]
    assert kw == {"capture_output": True, "text": True, "timeout": 120}


def test_ffmpeg_nonzero_returncode(env):
    env.ffmpeg = lambda cmd: _CP(1, "", "E" * 300)
    r = gvi.video_from_image(env.h, "p")
    assert r == {"ok": False, "err": "ffmpeg video: " + "E" * 140}


def test_ffmpeg_stderr_none(env):
    env.ffmpeg = lambda cmd: _CP(1, "", None)
    r = gvi.video_from_image(env.h, "p")
    assert r == {"ok": False, "err": "ffmpeg video: "}


def test_ffmpeg_rc0_but_no_file(env):
    env.ffmpeg = lambda cmd: _CP(0, "", "warn")
    r = gvi.video_from_image(env.h, "p")
    assert r == {"ok": False, "err": "ffmpeg video: warn"}


def test_ffmpeg_rc0_but_file_too_small(env):
    def small(cmd):
        with open(cmd[-1], "wb") as f:
            f.write(b"v" * 1000)  # needs > 1000
        return _CP(0, "", "tiny")

    env.ffmpeg = small
    r = gvi.video_from_image(env.h, "p")
    assert r == {"ok": False, "err": "ffmpeg video: tiny"}


def test_ffmpeg_min_size_boundary_ok(env):
    def ok(cmd):
        with open(cmd[-1], "wb") as f:
            f.write(b"v" * 1001)
        return _CP(0)

    env.ffmpeg = ok
    r = gvi.video_from_image(env.h, "p")
    assert r["ok"] is True and r["bytes"] == 1001


def test_ffmpeg_timeout_reported(env):
    def boom(cmd):
        raise subprocess.TimeoutExpired(cmd, 120)

    env.ffmpeg = boom
    r = gvi.video_from_image(env.h, "p")
    assert r["ok"] is False
    assert "video fallback: " in r["err"]
    assert len(r["err"]) <= len("video fallback: ") + 140


def test_ffmpeg_missing_binary_error_truncated(env):
    def boom(cmd):
        raise FileNotFoundError("x" * 400)

    env.ffmpeg = boom
    r = gvi.video_from_image(env.h, "p")
    assert r["ok"] is False
    assert r["err"] == "video fallback: " + str(FileNotFoundError("x" * 400))[:140]
    assert len(r["err"]) == len("video fallback: ") + 140


def test_outer_exception_on_bad_harness(tmp_path):
    h = types.SimpleNamespace(DATA_DIR=str(tmp_path), json=_json, os=_real_os, time=None)
    r = gvi.video_from_image(h, "p")
    assert r["ok"] is False
    assert r["err"].startswith("video fallback: ")


def test_uses_only_four_harness_deps(tmp_path, env):
    class _Strict:
        def __init__(self, ns):
            self.__dict__["_ns"] = ns
            self.__dict__["seen"] = set()

        def __getattr__(self, n):
            self.seen.add(n)
            return getattr(self._ns, n)

    s = _Strict(env.h)
    gvi.video_from_image(s, "p")
    assert s.seen == {"DATA_DIR", "json", "os", "time"}


# ---------------------------------------------------------------- wrapper
def test_wrapper_forwards_harness_and_prompt(monkeypatch):
    calls = []

    def fake(h, prompt):
        calls.append((h, prompt))
        return {"ok": True, "sentinel": 1}

    monkeypatch.setattr(g, "_video_from_image_core", fake)
    assert g._video_from_image("hello") == {"ok": True, "sentinel": 1}
    assert calls == [(sys.modules[g.__name__], "hello")]


def test_wrapper_is_core_binding():
    assert g._video_from_image_core is gvi.video_from_image


def test_wrapper_end_to_end(env, monkeypatch):
    monkeypatch.setattr(g, "DATA_DIR", str(env.tmp))
    r = g._video_from_image("fox")
    assert r["ok"] is True
    assert r["via"] == "image+ffmpeg"
    assert r["file"].startswith(str(env.tmp))
    assert r["file"].endswith(".mp4")
