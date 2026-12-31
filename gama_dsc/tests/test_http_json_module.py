"""Offline characterization tests for gama_http_json.http_json and harness wrapper g._http_json."""
import contextvars
import json as _json
import threading
import types

import gama_harness as g
import gama_http_json as mod


class _W:
    def __init__(self, fail=False):
        self.data = b""
        self.fail = fail

    def write(self, b):
        if self.fail:
            raise BrokenPipeError("x")
        self.data += b


class _H:
    def __init__(self, path="/x", command="GET", hdrs=None, body_read=True, fail_end=False, fail_wfile=False):
        self.path = path
        self.command = command
        self.headers = hdrs if hdrs is not None else {}
        self._body_read = body_read
        self.codes = []
        self.sent = []
        self.ended = False
        self.wfile = _W(fail_wfile)
        self.fail_end = fail_end

    def send_response(self, c):
        self.codes.append(c)

    def send_header(self, k, v):
        self.sent.append((k, v))

    def end_headers(self):
        if self.fail_end:
            raise ConnectionResetError("x")
        self.ended = True

    def hd(self):
        return dict(self.sent)


def _ns(**over):
    log = {"hist": [], "push": []}
    ctx = contextvars.ContextVar("t_ctx", default=None)
    d = dict(
        _CHAT_HIST_CTX=ctx,
        _CHAT_T=threading.local(),
        _chat_hist_save=lambda sid, t, s: log["hist"].append((sid, t, s)),
        _cors_allow_origin=lambda o, h: None,
        _push_notify_async=lambda *a, **k: log["push"].append((a, k)),
        _secret_guard=lambda s, d="": s,
        _security_headers=lambda: {"X-Sec": "1"},
        _strip_tool_markup=lambda s: s,
        json=_json,
        time=types.SimpleNamespace(time=lambda: 110.0),
    )
    d.update(over)
    ns = types.SimpleNamespace(**d)
    ns.log = log
    return ns


def _body(h):
    return _json.loads(h.wfile.data.decode("utf-8"))


def test_basic_shape():
    h, ns = _H(), _ns()
    assert mod.http_json(ns, h, 200, {"ok": True, "k": "č"}) is None
    assert h.codes == [200] and h.ended
    assert _body(h) == {"ok": True, "k": "č"}
    assert "č".encode() in h.wfile.data  # ensure_ascii=False
    hd = h.hd()
    assert hd["Content-Type"] == "application/json; charset=utf-8"
    assert hd["Content-Length"] == str(len(h.wfile.data))
    assert hd["X-Sec"] == "1"
    assert [k for k, _ in h.sent][-2:] == ["Content-Type", "Content-Length"]


def test_non_dict_bodies():
    for obj, exp in (([1, 2], [1, 2]), ("s", "s"), (None, None), (5, 5)):
        h = _H()
        mod.http_json(_ns(), h, 200, obj)
        assert _body(h) == exp


def test_bytes_and_nonserializable_fallback():
    for obj in (b"abc", {"a": object()}, {"a": {1, 2}}):
        h = _H()
        mod.http_json(_ns(), h, 200, obj)
        assert h.wfile.data == b'{"ok":false,"err":"serialize"}'
        assert h.codes == [200]
        assert h.hd()["Content-Length"] == str(len(h.wfile.data))


def test_header_merge_overrides_security():
    h = _H()
    mod.http_json(_ns(), h, 200, {}, headers={"X-Sec": "2", "X-A": 3})
    hd = h.hd()
    assert hd["X-Sec"] == "2" and hd["X-A"] == "3"
    assert [k for k, _ in h.sent].count("X-Sec") == 1


def test_security_headers_error_ignored():
    def boom():
        raise RuntimeError

    h = _H()
    mod.http_json(_ns(_security_headers=boom), h, 200, {"a": 1}, headers={"X": "1"})
    assert "X" not in h.hd()
    assert h.ended and _body(h) == {"a": 1}


def test_cors_headers():
    seen = []

    def cors(o, host):
        seen.append((o, host))
        return "https://a.example"

    h = _H(hdrs={"Origin": "https://a.example", "Host": "h"})
    mod.http_json(_ns(_cors_allow_origin=cors), h, 200, {}, headers={"Vary": "X"})
    assert seen == [("https://a.example", "h")]
    hd = h.hd()
    assert hd["Access-Control-Allow-Origin"] == "https://a.example"
    assert hd["Vary"] == "X"  # setdefault keeps caller's value


def test_cors_none_and_error():
    h = _H()
    mod.http_json(_ns(), h, 200, {})
    assert "Access-Control-Allow-Origin" not in h.hd()

    def boom(o, host):
        raise RuntimeError

    h = _H()
    mod.http_json(_ns(_cors_allow_origin=boom), h, 200, {})
    assert h.ended and "Access-Control-Allow-Origin" not in h.hd()


def test_401_www_authenticate():
    h = _H()
    mod.http_json(_ns(), h, 401, {"ok": False})
    assert h.hd()["WWW-Authenticate"] == 'Bearer realm="gama-harness"'
    h = _H()
    mod.http_json(_ns(), h, 401, {}, headers={"WWW-Authenticate": "Custom"})
    assert h.hd()["WWW-Authenticate"] == "Custom"
    h = _H()
    mod.http_json(_ns(), h, 200, {})
    assert "WWW-Authenticate" not in h.hd()


def test_unread_post_body_closes_connection():
    h = _H(command="post", body_read=False)
    mod.http_json(_ns(), h, 200, {})
    assert h.close_connection is True
    assert h.hd()["Connection"] == "close"
    h = _H(command="POST", body_read=True)
    mod.http_json(_ns(), h, 200, {})
    assert "Connection" not in h.hd() and not hasattr(h, "close_connection")
    h = _H(command="GET", body_read=False)
    mod.http_json(_ns(), h, 200, {})
    assert "Connection" not in h.hd()


def test_secret_guard_and_strip_markup():
    ns = _ns(_secret_guard=lambda s, d="": s.replace("SECRET", "***"),
             _strip_tool_markup=lambda s: s.replace("<tool>", ""))
    obj = {"say": "a<tool>SECRET", "answer": "SECRET", "content": "c", "text": "SECRET",
           "err": "SECRET<tool>", "n": 1}
    h = _H()
    mod.http_json(ns, h, 200, obj)
    b = _body(h)
    assert b["say"] == "a***" and b["answer"] == "***" and b["text"] == "***"
    assert b["err"] == "***<tool>"  # err: guard only, no markup strip
    assert b["n"] == 1


def test_raw_skips_text_and_nested_content():
    ns = _ns(_secret_guard=lambda s, d="": s.replace("SECRET", "***"))
    obj = {"text": "SECRET", "say": "SECRET", "content": {"content": "SECRET", "x": 1}}
    h = _H()
    mod.http_json(ns, h, 200, obj, raw=True)
    b = _body(h)
    assert b["text"] == "SECRET" and b["say"] == "***"
    assert b["content"] == {"content": "***", "x": 1}


def test_secret_guard_error_gives_serialize_fallback():
    def boom(s, d=""):
        raise RuntimeError

    h = _H()
    mod.http_json(_ns(_secret_guard=boom), h, 200, {"say": "x"})
    assert h.wfile.data == b'{"ok":false,"err":"serialize"}'


def test_elapsed_ms():
    ns = _ns()
    ns._CHAT_T.t0 = 100.0
    h = _H(path="/smart/x")
    mod.http_json(ns, h, 200, {})
    assert _body(h)["elapsed_ms"] == 10000
    h = _H(path="/other")
    mod.http_json(ns, h, 200, {})
    assert "elapsed_ms" not in _body(h)
    h = _H(path="/agent")
    mod.http_json(ns, h, 200, {"elapsed_ms": 5})
    assert _body(h)["elapsed_ms"] == 5


def test_chat_hist_save_and_push():
    ns = _ns()
    ns._CHAT_HIST_CTX.set(("sid1234567890123", "hello"))
    h = _H(path="/chat?x=1")
    mod.http_json(ns, h, 200, {"say": "answer text", "ok": True})
    assert ns.log["hist"] == [("sid1234567890123", "hello", "answer text")]
    assert len(ns.log["push"]) == 1
    a, k = ns.log["push"][0]
    assert a == ("GAMACODE — answer ready", "answer text")
    assert k == {"tag": "done-sid123456789", "url": "/ui?sid=sid1234567890123"}
    assert ns._CHAT_HIST_CTX.get() is None


def test_chat_hist_no_push_cases():
    ns = _ns()
    ns._CHAT_HIST_CTX.set(("s", "t"))
    mod.http_json(ns, _H(path="/other"), 200, {"say": "a"})
    assert ns.log["hist"] == [("s", "t", "a")] and ns.log["push"] == []
    ns._CHAT_HIST_CTX.set(("s", "t"))
    mod.http_json(ns, _H(path="/v1/chat"), 200, {"say": "b", "background": True})
    assert len(ns.log["hist"]) == 2 and ns.log["push"] == []


def test_chat_hist_skipped_cases():
    for obj in ({"say": "  "}, {"say": "a", "ok": False}, {"say": "a", "stopped": 1},
                {"say": "a", "timeout": 1}, {"ans": "a"}, [1]):
        ns = _ns()
        ns._CHAT_HIST_CTX.set(("s", "t"))
        mod.http_json(ns, _H(), 200, obj)
        assert ns.log["hist"] == [], obj
        assert ns._CHAT_HIST_CTX.get() is None
    for ctx in (("", "t"), ("s", " ")):
        ns = _ns()
        ns._CHAT_HIST_CTX.set(ctx)
        mod.http_json(ns, _H(), 200, {"say": "a"})
        assert ns.log["hist"] == []
    ns = _ns()
    mod.http_json(ns, _H(), 200, {"say": "a"})
    assert ns.log["hist"] == []


def test_chat_hist_fallback_keys():
    ns = _ns()
    ns._CHAT_HIST_CTX.set(("s", "t"))
    mod.http_json(ns, _H(), 200, {"content": "c1", "text": "t1"})
    assert ns.log["hist"] == [("s", "t", "c1")]


def test_hist_and_push_errors_swallowed():
    def boom(*a, **k):
        raise RuntimeError

    ns = _ns(_chat_hist_save=boom)
    ns._CHAT_HIST_CTX.set(("s", "t"))
    h = _H()
    mod.http_json(ns, h, 200, {"say": "a"})
    assert h.ended and _body(h) == {"say": "a"}
    ns = _ns(_push_notify_async=boom)
    ns._CHAT_HIST_CTX.set(("s", "t"))
    h = _H(path="/chat")
    mod.http_json(ns, h, 200, {"say": "a"})
    assert ns.log["hist"] and h.ended


def test_send_errors():
    h = _H(fail_end=True)
    assert mod.http_json(_ns(), h, 200, {}) is False
    assert h.wfile.data == b""
    h = _H(fail_wfile=True)
    assert mod.http_json(_ns(), h, 200, {}) is None  # write error swallowed


def test_bad_code_still_sent():
    h = _H()
    mod.http_json(_ns(), h, "abc", {})
    assert h.codes == ["abc"]


def test_handler_without_headers_attr():
    h = _H()
    del h.headers
    mod.http_json(_ns(), h, 200, {"a": 1})
    assert h.ended and _body(h) == {"a": 1}


def test_wrapper_forwards_kwargs(monkeypatch):
    calls = []
    monkeypatch.setattr(g, "_http_json_core", lambda *a, **k: calls.append((a, k)) or "r")
    h = _H()
    assert g._http_json(h, 201, {"a": 1}, headers={"X": "1"}, raw=True) == "r"
    assert len(calls) == 1
    a, k = calls[0]
    assert a[1:] == (h, 201, {"a": 1})
    assert a[0].__name__ == g.__name__
    assert k == {"headers": {"X": "1"}, "raw": True}
    calls.clear()
    g._http_json(h, 200, {})
    assert calls[0][1] == {"headers": None, "raw": False}


def test_wrapper_live_call():
    h = _H(path="/zz")
    g._http_json(h, 202, {"ok": True}, headers={"X-T": "v"})
    assert h.codes == [202] and h.ended
    assert _body(h) == {"ok": True}
    assert h.hd()["X-T"] == "v"
    assert h.hd()["Content-Type"] == "application/json; charset=utf-8"
