"""Offline characterization tests for gama_nt6_image.nt6_image_gen and harness wrapper g._nt6_image_gen."""
import json
import os
import re
import time
import types
import urllib.request

import pytest

import gama_nt6_image as m
import gama_harness as g

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 300
JPG = b"\xff\xd8\xff\xe0" + b"\x00" * 300
WEBP = b"RIFF\x00\x00\x00\x00WEBP" + b"\x00" * 300


class _Resp:
    def __init__(self, data):
        self._d = data
        self._i = 0

    def read(self, n=-1):
        if n is None or n < 0:
            n = len(self._d) - self._i
        c = self._d[self._i:self._i + n]
        self._i += len(c)
        return c

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _chat(content):
    return json.dumps({"choices": [{"message": {"content": content}}]}).encode()


class _Net:
    """Fake urlopen: engine POST returns `engine`; GETs resolved by `files` dict url->bytes|Exception."""

    def __init__(self, engine, files=None):
        self.engine = engine
        self.files = files or {}
        self.calls = []

    def __call__(self, req, timeout=None):
        self.calls.append((req, timeout))
        url = req.full_url
        if url.endswith("/v1/chat/completions"):
            if isinstance(self.engine, Exception):
                raise self.engine
            return _Resp(self.engine)
        v = self.files.get(url)
        if v is None:
            raise OSError("404 " + url)
        if isinstance(v, Exception):
            raise v
        return _Resp(v)


@pytest.fixture
def ns(tmp_path, monkeypatch):
    monkeypatch.delenv("GAMA_MOTOR_IMG", raising=False)
    monkeypatch.delenv("GAMA_MEDIA_DIR", raising=False)
    outdir = tmp_path / "out"
    outdir.mkdir()
    seen = []

    def out_path(out, name, ext):
        seen.append((out, name, ext))
        if out:
            if str(out).startswith("/forbidden"):
                return None
            return str(out)
        return str(outdir / name)

    h = types.SimpleNamespace(
        _NT6_MAX_DL=20 * 1024 * 1024,
        _NT6_MOTOR="http://127.0.0.1:8000",
        _NT6_UA="UA-test",
        _nt5_out_path=out_path,
        _re=re, json=json, os=os, time=time,
    )
    h.seen = seen
    h.outdir = outdir
    return h


def _net(monkeypatch, engine, files=None):
    n = _Net(engine, files)
    monkeypatch.setattr(urllib.request, "urlopen", n)
    return n


# ---- args validation ----
@pytest.mark.parametrize("args", [{}, {"prompt": ""}, {"prompt": "   "}, {"prompt": None}])
def test_prompt_required(ns, monkeypatch, args):
    n = _net(monkeypatch, _chat("x"))
    assert m.nt6_image_gen(ns, args) == {"ok": False, "err": "prompt je obavezan"}
    assert n.calls == []


# ---- motor request ----
def test_motor_request_shape(ns, monkeypatch):
    n = _net(monkeypatch, _chat("nothing"))
    r = m.nt6_image_gen(ns, {"prompt": "  macka  ", "size": "512x512"})
    req, to = n.calls[0]
    assert req.full_url == "http://127.0.0.1:8000/v1/chat/completions"
    assert req.get_method() == "POST"
    assert req.get_header("Content-type") == "application/json"
    assert to == 240
    body = json.loads(req.data.decode())
    assert body == {"messages": [{"role": "user", "content": "generisi sliku macka (velicina 512x512)"}]}
    assert r["ok"] is False and r["err"] == "no image path in engine response"
    assert r["motor"] == "nothing" and isinstance(r["ms"], int)


def test_no_size_omits_suffix(ns, monkeypatch):
    n = _net(monkeypatch, _chat("x"))
    m.nt6_image_gen(ns, {"prompt": "pas"})
    assert json.loads(n.calls[0][0].data)["messages"][0]["content"] == "generisi sliku pas"


def test_env_motor_override_strips_slash(ns, monkeypatch):
    monkeypatch.setenv("GAMA_MOTOR_IMG", "http://example.test:9/")
    n = _net(monkeypatch, _chat("x"))
    m.nt6_image_gen(ns, {"prompt": "a"})
    assert n.calls[0][0].full_url == "http://example.test:9/v1/chat/completions"


def test_motor_unavailable(ns, monkeypatch):
    _net(monkeypatch, OSError("conn refused"))
    r = m.nt6_image_gen(ns, {"prompt": "a"})
    assert r["ok"] is False and r["err"] == "motor nedostupan: conn refused"
    assert "ms" in r


def test_motor_timeout(ns, monkeypatch):
    _net(monkeypatch, TimeoutError("timed out"))
    r = m.nt6_image_gen(ns, {"prompt": "a"})
    assert r["err"].startswith("motor nedostupan: timed out")


def test_invalid_json(ns, monkeypatch):
    _net(monkeypatch, b"<html>")
    r = m.nt6_image_gen(ns, {"prompt": "a"})
    assert r["ok"] is False and r["err"] == "engine returned invalid JSON"


def test_fallback_content_keys(ns, monkeypatch):
    _net(monkeypatch, json.dumps({"content": "plain text"}).encode())
    r = m.nt6_image_gen(ns, {"prompt": "a"})
    assert r["err"] == "no image path in engine response" and r["motor"] == "plain text"


def test_fallback_dumps_json(ns, monkeypatch):
    _net(monkeypatch, json.dumps({"foo": "bar"}).encode())
    r = m.nt6_image_gen(ns, {"prompt": "a"})
    assert r["motor"] == '{"foo": "bar"}'


def test_non_dict_choices_content_empty(ns, monkeypatch):
    _net(monkeypatch, json.dumps({"choices": []}).encode())
    r = m.nt6_image_gen(ns, {"prompt": "a"})
    assert r["err"] == "no image path in engine response"


# ---- download success ----
def test_download_via_download_path(ns, monkeypatch):
    url = "http://127.0.0.1:8000/download?path=out/cat.png"
    n = _net(monkeypatch, _chat("Done: /download?path=out/cat.png ok"), {url: PNG})
    r = m.nt6_image_gen(ns, {"prompt": "cat"})
    assert r["ok"] is True
    assert r["bytes"] == len(PNG) and r["url"] == url and r["motor"] == "http://127.0.0.1:8000"
    assert r["path"] == str(ns.outdir / "cat.png")
    assert open(r["path"], "rb").read() == PNG
    # downloader UA + timeout
    req, to = n.calls[1]
    assert req.get_header("User-agent") == "UA-test" and to == 120
    assert ns.seen[0] == (None, "cat.png", ".png")
    assert (os.stat(r["path"]).st_mode & 0o777) == 0o644


@pytest.mark.parametrize("data", [JPG, WEBP])
def test_magic_jpg_webp(ns, monkeypatch, data):
    url = "http://127.0.0.1:8000/download?path=out/x.jpg"
    _net(monkeypatch, _chat("out/x.jpg"), {url: data})
    r = m.nt6_image_gen(ns, {"prompt": "a"})
    assert r["ok"] is True and r["bytes"] == len(data)


def test_media_file_candidates_order_and_name(ns, monkeypatch):
    monkeypatch.setenv("GAMA_MEDIA_DIR", "/m/dir/")
    n = _net(monkeypatch, _chat("see /media/pic1.png"))
    r = m.nt6_image_gen(ns, {"prompt": "a"})
    assert r["ok"] is False and r["err"] == "download failed"
    urls = [t["url"] for t in r["tried"]]
    assert urls == [
        "http://127.0.0.1:8000/download?path=/m/dir/pic1.png",
        "http://127.0.0.1:8000/download?path=pic1.png",
        "http://127.0.0.1:8000/download?path=out/pic1.png",
    ]
    assert all("404" in t["err"] for t in r["tried"])
    assert ns.seen[0][1] == "pic1.png"


def test_media_default_dir_quoted(ns, monkeypatch):
    _net(monkeypatch, _chat("/media/a.png"))
    r = m.nt6_image_gen(ns, {"prompt": "a"})
    assert r["tried"][0]["url"] == "http://127.0.0.1:8000/download?path=~/.gamacode-vertex/media/a.png".replace("~", "%7E") or \
        r["tried"][0]["url"].endswith("/.gamacode-vertex/media/a.png")


def test_media_fallback_second_candidate_succeeds(ns, monkeypatch):
    ok = "http://127.0.0.1:8000/download?path=out/a.png"
    _net(monkeypatch, _chat("/media/a.png"), {ok: PNG})
    r = m.nt6_image_gen(ns, {"prompt": "a"})
    assert r["ok"] is True and r["url"] == ok


def test_absolute_url_same_host_accepted(ns, monkeypatch):
    u = "http://127.0.0.1:8000/files/z.png"
    _net(monkeypatch, _chat("img " + u), {u: PNG})
    r = m.nt6_image_gen(ns, {"prompt": "a"})
    assert r["ok"] is True and r["url"] == u


def test_absolute_url_foreign_host_rejected(ns, monkeypatch):
    n = _net(monkeypatch, _chat("img http://evil.example/z.png"))
    r = m.nt6_image_gen(ns, {"prompt": "a"})
    assert r["err"] == "no image path in engine response"
    assert len(n.calls) == 1


def test_absolute_url_matches_env_motor_host(ns, monkeypatch):
    monkeypatch.setenv("GAMA_MOTOR_IMG", "http://img.test:7")
    u = "http://img.test:7/q/z.png"
    _net(monkeypatch, _chat(u), {u: PNG})
    r = m.nt6_image_gen(ns, {"prompt": "a"})
    assert r["ok"] is True and r["motor"] == "http://img.test:7"


def test_json_path_candidate(ns, monkeypatch):
    url = "http://127.0.0.1:8000/download?path=/tmp/gen/q.webp"
    _net(monkeypatch, _chat('{"path": "/tmp/gen/q.webp"}'), {url: WEBP})
    r = m.nt6_image_gen(ns, {"prompt": "a"})
    assert r["ok"] is True and r["url"] == url


def test_candidates_deduped_and_capped(ns, monkeypatch):
    # media yields 3 + out/ regex 1 (dup of 3rd) -> 3 unique
    _net(monkeypatch, _chat("/media/a.png out/a.png"))
    r = m.nt6_image_gen(ns, {"prompt": "a"})
    assert len(r["tried"]) == 3


# ---- name derivation ----
def test_name_without_extension_gets_default(ns, monkeypatch):
    # path regex requires extension, so use /download?path=<no ext>
    url = "http://127.0.0.1:8000/download?path=gen/noext"
    _net(monkeypatch, _chat("/download?path=gen/noext"), {url: PNG})
    r = m.nt6_image_gen(ns, {"prompt": "a"})
    assert r["ok"] is True
    assert re.fullmatch(r"img_\d{8}_\d{6}\.png", os.path.basename(r["path"]))
    assert ns.seen[0][2] == ".png"


def test_out_arg_forwarded(ns, monkeypatch, tmp_path):
    url = "http://127.0.0.1:8000/download?path=out/c.png"
    dest = tmp_path / "custom.png"
    _net(monkeypatch, _chat("out/c.png"), {url: PNG})
    r = m.nt6_image_gen(ns, {"prompt": "a", "out": str(dest)})
    assert r["ok"] is True and r["path"] == str(dest) and dest.read_bytes() == PNG
    assert ns.seen[0][0] == str(dest)


def test_out_not_allowed(ns, monkeypatch):
    n = _net(monkeypatch, _chat("out/c.png"))
    r = m.nt6_image_gen(ns, {"prompt": "a", "out": "/forbidden/x.png"})
    assert r == {"ok": False, "code": 403, "err": "out is not in allowed roots"}
    assert len(n.calls) == 1  # no download attempted


# ---- download failures ----
def test_too_small(ns, monkeypatch):
    url = "http://127.0.0.1:8000/download?path=out/s.png"
    _net(monkeypatch, _chat("out/s.png"), {url: b"\x89PNG" + b"1" * 10})
    r = m.nt6_image_gen(ns, {"prompt": "a"})
    assert r["ok"] is False and r["err"] == "download failed"
    assert r["tried"] == [{"url": url, "err": "premali fajl (14 B)"}]
    assert not (ns.outdir / "s.png").exists()


def test_not_image_magic(ns, monkeypatch):
    url = "http://127.0.0.1:8000/download?path=out/s.png"
    _net(monkeypatch, _chat("out/s.png"), {url: b"<html>" + b"x" * 300})
    r = m.nt6_image_gen(ns, {"prompt": "a"})
    assert r["tried"][0]["err"] == "nije slika (magic)"
    assert not (ns.outdir / "s.png").exists()


def test_size_limit(ns, monkeypatch):
    ns._NT6_MAX_DL = 1000
    url = "http://127.0.0.1:8000/download?path=out/big.png"
    _net(monkeypatch, _chat("out/big.png"), {url: PNG + b"\0" * 5000})
    r = m.nt6_image_gen(ns, {"prompt": "a"})
    assert r["ok"] is False
    assert r["tried"][0]["err"] == "slika veca od 20MB"
    assert not (ns.outdir / "big.png").exists()


def test_download_timeout_then_next_candidate(ns, monkeypatch):
    bad = "http://127.0.0.1:8000/download?path=/m/a.png"
    ok = "http://127.0.0.1:8000/download?path=a.png"
    monkeypatch.setenv("GAMA_MEDIA_DIR", "/m")
    _net(monkeypatch, _chat("/media/a.png"), {bad: TimeoutError("timed out"), ok: PNG})
    r = m.nt6_image_gen(ns, {"prompt": "a"})
    assert r["ok"] is True and r["url"] == ok


def test_error_text_truncated(ns, monkeypatch):
    url = "http://127.0.0.1:8000/download?path=out/t.png"
    _net(monkeypatch, _chat("out/t.png"), {url: OSError("e" * 500)})
    r = m.nt6_image_gen(ns, {"prompt": "a"})
    assert len(r["tried"][0]["err"]) == 140


def test_failure_motor_truncated(ns, monkeypatch):
    url = "http://127.0.0.1:8000/download?path=out/t.png"
    _net(monkeypatch, _chat("out/t.png " + "z" * 500), {url: OSError("x")})
    r = m.nt6_image_gen(ns, {"prompt": "a"})
    assert len(r["motor"]) == 200


# ---- wrapper ----
def test_wrapper_forwards_harness_module(monkeypatch):
    got = {}

    def fake(h, a):
        got["h"], got["a"] = h, a
        return {"ok": True, "sentinel": 1}

    monkeypatch.setattr(g, "_nt6_image_gen_core", fake)
    a = {"prompt": "p"}
    assert g._nt6_image_gen(a) == {"ok": True, "sentinel": 1}
    assert got["h"] is g and got["a"] is a


def test_wrapper_real_prompt_validation():
    assert g._nt6_image_gen({}) == {"ok": False, "err": "prompt je obavezan"}


def test_harness_has_deps():
    for k in ("_NT6_MAX_DL", "_NT6_MOTOR", "_NT6_UA", "_nt5_out_path", "_re", "json", "os", "time"):
        assert hasattr(g, k), k
