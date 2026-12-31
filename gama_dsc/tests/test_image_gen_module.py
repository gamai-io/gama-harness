"""Offline characterization tests for gama_image_gen and its harness wrapper."""
import os
import re
import types

import pytest

import gama_image_gen as m
import gama_harness as g

PNG = b"\x89PNG\r\n\x1a\n" + b"x" * 10
JPG = b"\xff\xd8\xff" + b"y" * 10


class _Resp:
    def __init__(self, content=b"", ok=True, headers=None, json_data=None, json_err=None):
        self.content = content
        self.ok = ok
        self.headers = headers or {}
        self._json = json_data
        self._json_err = json_err

    def json(self):
        if self._json_err:
            raise self._json_err
        return self._json


def _chat(text):
    return _Resp(json_data={"choices": [{"message": {"content": text}}]})


class _Requests:
    def __init__(self, post=None, gets=None):
        self.post_result = post
        self.gets = list(gets or [])
        self.post_calls = []
        self.get_calls = []

    def post(self, url, **kw):
        self.post_calls.append((url, kw))
        if isinstance(self.post_result, BaseException):
            raise self.post_result
        return self.post_result

    def get(self, url, **kw):
        self.get_calls.append((url, kw))
        if not self.gets:
            raise AssertionError("unexpected get")
        r = self.gets.pop(0)
        if isinstance(r, BaseException):
            raise r
        return r


def _ns(tmp_path, *, requests, multi=False, comfy=None, local=None):
    calls = {"comfy": [], "local": []}

    def _comfy_img(p):
        calls["comfy"].append(p)
        if isinstance(comfy, BaseException):
            raise comfy
        return comfy

    def _local_img(p):
        calls["local"].append(p)
        if callable(local):
            return local(p)
        return local if local is not None else {"ok": True, "src": "local", "p": p}

    ns = types.SimpleNamespace(
        DATA_DIR=str(tmp_path),
        _LAST_FILE=[None],
        _comfy_img=_comfy_img,
        _cur_multi=lambda: multi,
        _local_img=_local_img,
        _re=re,
        os=os,
        requests=requests,
    )
    ns.calls = calls
    return ns


def test_requests_missing(tmp_path):
    ns = _ns(tmp_path, requests=None)
    assert m.image_gen(ns, "x") == {"ok": False, "err": "requests is not installed"}
    assert ns.calls["comfy"] == []


@pytest.mark.parametrize("prompt", [None, "", "   \n\t"])
def test_empty_prompt(tmp_path, prompt):
    ns = _ns(tmp_path, requests=_Requests())
    assert m.image_gen(ns, prompt) == {"ok": False, "err": "no description"}
    assert ns.calls["comfy"] == [] and ns.calls["local"] == []


def test_multi_routes_local_only(tmp_path):
    rq = _Requests()
    ns = _ns(tmp_path, requests=rq, multi=True)
    r = m.image_gen(ns, "  cat  ")
    assert r == {"ok": True, "src": "local", "p": "cat"}
    assert ns.calls["comfy"] == []
    assert rq.post_calls == []


def test_comfy_success_returned_as_is(tmp_path):
    rq = _Requests()
    res = {"ok": True, "file": "/a.png"}
    ns = _ns(tmp_path, requests=rq, comfy=res)
    assert m.image_gen(ns, "dog") is res
    assert ns.calls["comfy"] == ["dog"]
    assert rq.post_calls == []


@pytest.mark.parametrize("comfy", [{"ok": False, "err": "x"}, {}, RuntimeError("boom")])
def test_comfy_failure_falls_to_remote(tmp_path, comfy):
    rq = _Requests(post=_chat("no image here"))
    ns = _ns(tmp_path, requests=rq, comfy=comfy)
    r = m.image_gen(ns, "dog")
    assert r["src"] == "local"
    assert len(rq.post_calls) == 1


def test_comfy_none_falls_back_local(tmp_path):
    # None.get raises AttributeError -> swallowed, then remote path
    rq = _Requests(post=_chat(""))
    ns = _ns(tmp_path, requests=rq, comfy=None)
    assert m.image_gen(ns, "dog")["src"] == "local"


def test_post_payload(tmp_path):
    rq = _Requests(post=_chat(""))
    ns = _ns(tmp_path, requests=rq, comfy={"ok": False})
    m.image_gen(ns, "mačka 猫")
    url, kw = rq.post_calls[0]
    assert url == "http://127.0.0.1:8000/v1/chat/completions"
    assert kw["timeout"] == 8
    assert kw["json"]["model"] == "agent"
    assert kw["json"]["messages"] == [{"role": "user", "content": "generisi sliku: mačka 猫"}]


def test_long_prompt_forwarded(tmp_path):
    long = "a" * 10000
    rq = _Requests(post=_chat(""))
    ns = _ns(tmp_path, requests=rq, comfy={"ok": False})
    m.image_gen(ns, long)
    assert rq.post_calls[0][1]["json"]["messages"][0]["content"] == "generisi sliku: " + long
    assert ns.calls["local"] == [long]


def test_non_string_prompt_stringified(tmp_path):
    ns = _ns(tmp_path, requests=_Requests(), multi=True)
    assert m.image_gen(ns, 123)["p"] == "123"


@pytest.mark.parametrize("exc", [TimeoutError("t"), ConnectionError("c"), ValueError("v")])
def test_post_errors_fall_back_local(tmp_path, exc):
    ns = _ns(tmp_path, requests=_Requests(post=exc), comfy={"ok": False})
    assert m.image_gen(ns, "p")["src"] == "local"


def test_bad_json_falls_back_local(tmp_path):
    rq = _Requests(post=_Resp(json_err=ValueError("bad json")))
    ns = _ns(tmp_path, requests=rq, comfy={"ok": False})
    assert m.image_gen(ns, "p")["src"] == "local"
    assert rq.get_calls == []


@pytest.mark.parametrize("data", [None, {}, {"choices": []}, {"choices": [{}]},
                                  {"choices": [{"message": None}]},
                                  {"choices": [{"message": {"content": None}}]}])
def test_json_shapes_without_content(tmp_path, data):
    rq = _Requests(post=_Resp(json_data=data))
    ns = _ns(tmp_path, requests=rq, comfy={"ok": False})
    assert m.image_gen(ns, "p")["src"] == "local"
    assert rq.get_calls == []


def test_download_success_png(tmp_path):
    rq = _Requests(post=_chat("done: out/pic.png ok"),
                   gets=[_Resp(content=PNG, headers={"content-type": "image/png"})])
    ns = _ns(tmp_path, requests=rq, comfy={"ok": False})
    r = m.image_gen(ns, "p")
    local = os.path.join(str(tmp_path), "out", "img_pic.png")
    assert r == {"ok": True, "file": local, "bytes": len(PNG),
                 "file_marker": "[FILE: %s]" % local,
                 "say": "Slika generisana.\n\n[FILE: %s]" % local,
                 "download": "/download?path=" + local}
    assert open(local, "rb").read() == PNG
    assert ns._LAST_FILE[0] == local
    assert rq.get_calls[0][0] == "http://127.0.0.1:8000/download?path=out/pic.png"
    assert rq.get_calls[0][1]["timeout"] == 60
    assert ns.calls["local"] == []


def test_download_workspace_path_and_jpeg_magic(tmp_path):
    rq = _Requests(post=_chat("see workspace/x/pic.jpeg"), gets=[_Resp(content=JPG)])
    ns = _ns(tmp_path, requests=rq, comfy={"ok": False})
    r = m.image_gen(ns, "p")
    assert r["file"].endswith(os.path.join("out", "img_pic.jpeg"))
    assert r["bytes"] == len(JPG)


def test_download_png_magic_without_content_type(tmp_path):
    rq = _Requests(post=_chat("out/a.webp"), gets=[_Resp(content=PNG)])
    ns = _ns(tmp_path, requests=rq, comfy={"ok": False})
    assert m.image_gen(ns, "p")["ok"] is True


def test_download_tries_fallback_paths(tmp_path):
    rq = _Requests(post=_chat("out/a.png"),
                   gets=[ConnectionError("x"),
                         _Resp(ok=False, content=b"no"),
                         _Resp(content=PNG, headers={"content-type": "image/png"})])
    ns = _ns(tmp_path, requests=rq, comfy={"ok": False})
    r = m.image_gen(ns, "p")
    assert r["ok"] is True
    urls = [c[0].split("path=")[1] for c in rq.get_calls]
    assert urls == ["out/a.png", "workspace/out/a.png", "workspace/out/a.png"]


def test_download_all_fail_falls_back_local(tmp_path):
    rq = _Requests(post=_chat("out/a.png"),
                   gets=[_Resp(content=b""), _Resp(content=b"html", headers={"content-type": "text/html"}),
                         TimeoutError("t")])
    ns = _ns(tmp_path, requests=rq, comfy={"ok": False})
    assert m.image_gen(ns, "p")["src"] == "local"
    assert len(rq.get_calls) == 3
    assert ns._LAST_FILE[0] is None
    assert not os.path.exists(os.path.join(str(tmp_path), "out"))


def test_write_error_falls_back_local(tmp_path):
    blocker = tmp_path / "out"
    blocker.write_text("file, not dir")  # makedirs fails
    rq = _Requests(post=_chat("out/a.png"), gets=[_Resp(content=PNG, headers={"content-type": "image/png"})])
    ns = _ns(tmp_path, requests=rq, comfy={"ok": False})
    assert m.image_gen(ns, "p")["src"] == "local"
    assert ns._LAST_FILE[0] is None


def test_local_failure_result_passed_through(tmp_path):
    fail = {"ok": False, "err": "local failed"}
    ns = _ns(tmp_path, requests=_Requests(post=_chat("")), comfy={"ok": False}, local=fail)
    assert m.image_gen(ns, "p") is fail


def test_local_exception_in_multi_propagates(tmp_path):
    def boom(p):
        raise RuntimeError("local boom")
    ns = _ns(tmp_path, requests=_Requests(), multi=True, local=boom)
    with pytest.raises(RuntimeError):
        m.image_gen(ns, "p")


def test_wrapper_forwards(monkeypatch):
    seen = {}

    def fake(h, prompt):
        seen["h"] = h
        seen["prompt"] = prompt
        return {"ok": "sentinel"}

    monkeypatch.setattr(g, "image_gen_core", fake)
    assert g.image_gen("hello") == {"ok": "sentinel"}
    assert seen["h"] is g
    assert seen["prompt"] == "hello"


def test_wrapper_real_empty_prompt():
    assert g.image_gen("") in ({"ok": False, "err": "no description"},
                               {"ok": False, "err": "requests is not installed"})
