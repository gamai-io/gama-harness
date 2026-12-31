"""Offline characterization tests for gama_llm_post.llm_post and harness wrapper g._llm_post."""
import types

import pytest

import gama_harness as g
import gama_llm_post as lp


class R:
    def __init__(self, status=200, text="", js=None):
        self.status_code = status
        self.text = text
        self._js = js
        self.encoding = None

    def json(self):
        return self._js


class FakeTime:
    def __init__(self):
        self.now = 1000.0
        self.sleeps = []

    def time(self):
        return self.now

    def sleep(self, s):
        self.sleeps.append(s)
        self.now += s


class FakeRequests:
    def __init__(self, seq):
        self.seq = list(seq)
        self.calls = []

    def post(self, url, json=None, headers=None, timeout=None):
        self.calls.append({"url": url, "json": json, "headers": headers, "timeout": timeout})
        item = self.seq.pop(0)
        if isinstance(item, BaseException):
            raise item
        return item


def _ns(seq, hook=None, **kw):
    logs, dumps, fixes = [], [], []
    req = FakeRequests(seq)
    ns = types.SimpleNamespace(
        _http_hook_response=(hook or (lambda u, b, h: None)),
        _json_ctrl_sanitize=kw.get("san", lambda b: b),
        _llm_400_dump=lambda u, b, r: dumps.append((u, b, r)),
        _reason_fix_msgs=lambda b: (fixes.append(b), b["messages"][0].__setitem__("reasoning_content", "") if b["messages"] else None),
        log=lambda *a, **k: logs.append(a),
        requests=req,
        time=FakeTime(),
    )
    ns.logs, ns.dumps, ns.fixes, ns.req = logs, dumps, fixes, req
    return ns


def test_success_request_shape():
    ok = R(200, "{}", {"a": 1})
    ns = _ns([ok])
    body = {"model": "m", "messages": [{"role": "user", "content": "hi"}]}
    r = lp.llm_post(ns, "http://x/v1", body, {"H": "1"}, 30)
    assert r is ok and r.encoding == "utf-8"
    assert len(ns.req.calls) == 1
    c = ns.req.calls[0]
    assert c["url"] == "http://x/v1" and c["headers"] == {"H": "1"}
    assert c["timeout"] == 30 and c["json"] == body
    assert ns.dumps == []


def test_sanitize_applied_before_post():
    ns = _ns([R(200)], san=lambda b: {"clean": True})
    lp.llm_post(ns, "u", {"dirty": 1}, {}, 5)
    assert ns.req.calls[0]["json"] == {"clean": True}


def test_hook_response_short_circuits():
    sentinel = R(200, "hook")
    seen = []
    ns = _ns([], hook=lambda u, b, h: (seen.append((u, b, h)), sentinel)[1])
    r = lp.llm_post(ns, "u", {"a": 1}, {"h": 1}, 5)
    assert r is sentinel
    assert seen == [("u", {"a": 1}, {"h": 1})]
    assert ns.req.calls == []


def test_400_dump_and_seed_retry():
    ns = _ns([R(400, "bad seed"), R(200, "ok")])
    body = {"seed": 1, "temperature": 0.2, "messages": []}
    r = lp.llm_post(ns, "http://u", body, {}, 9)
    assert r.status_code == 200
    assert len(ns.dumps) == 1 and ns.dumps[0][0] == "http://u"
    assert "seed" not in ns.req.calls[1]["json"]
    assert ns.req.calls[1]["json"]["temperature"] == 0.2
    assert "seed" in body
    assert any("LLM_SEED_UNSUPPORTED_V1" in a[0] for a in ns.logs)


def test_400_no_seed_no_tools_returns_400():
    ns = _ns([R(400, "nope")])
    r = lp.llm_post(ns, "u", {"messages": []}, {}, 5)
    assert r.status_code == 400 and len(ns.req.calls) == 1
    assert len(ns.dumps) == 1


def test_400_tools_fallback_drops_tools():
    ns = _ns([R(400, "x"), R(200, "ok")])
    body = {"tools": [{"t": 1}], "tool_choice": "auto", "messages": []}
    r = lp.llm_post(ns, "u", body, {}, 5)
    assert r.status_code == 200
    b3 = ns.req.calls[1]["json"]
    assert "tools" not in b3 and "tool_choice" not in b3
    assert body["tools"]
    assert any("LLM_TOOLS_400_FALLBACK_V1" in a[0] for a in ns.logs)


def test_400_tools_fallback_still_400_dumps_with_suffix():
    ns = _ns([R(400, "x"), R(400, "y")])
    r = lp.llm_post(ns, "u", {"tools": [1], "messages": []}, {}, 5)
    assert r.status_code == 400
    assert [d[0] for d in ns.dumps] == ["u", "u?fallback"]


def test_400_control_char_lastuser_fallback():
    ns = _ns([R(400, "x"), R(400, "Invalid control character at"), R(200, "ok")])
    body = {"model": "m", "tools": [1], "max_tokens": 77,
            "messages": [{"role": "user", "content": "first"}, {"role": "assistant", "content": "a"},
                         {"role": "user", "content": "last"}]}
    r = lp.llm_post(ns, "u", body, {}, 5)
    assert r.status_code == 200
    b4 = ns.req.calls[2]["json"]
    assert b4 == {"model": "m", "messages": [{"role": "user", "content": "last"}],
                  "temperature": 0.2, "max_tokens": 77}
    assert any("LLM_400_LASTUSER_FALLBACK_V1" in a[0] for a in ns.logs)


def test_400_control_char_without_user_msg_no_extra_retry():
    ns = _ns([R(400, "x"), R(400, "Invalid control character")])
    r = lp.llm_post(ns, "u", {"tools": [1], "messages": [{"role": "assistant", "content": "a"}]}, {}, 5)
    assert r.status_code == 400 and len(ns.req.calls) == 2


def test_reasoning_content_retry_uses_copy_and_fix():
    ns = _ns([R(400, "missing reasoning_content"), R(200, "ok")])
    body = {"messages": [{"role": "assistant", "content": "a"}]}
    r = lp.llm_post(ns, "u", body, {}, 5)
    assert r.status_code == 200
    assert len(ns.fixes) == 1
    sent = ns.req.calls[1]["json"]
    assert sent["messages"][0]["reasoning_content"] == ""
    assert "reasoning_content" not in body["messages"][0]
    assert any("LLM_REASONING_RETRY_V1" in a[0] for a in ns.logs)


def test_non_400_status_untouched():
    for st in (200, 401, 500):
        ns = _ns([R(st, "reasoning_content")])
        r = lp.llm_post(ns, "u", {"seed": 1, "messages": []}, {}, 5)
        assert r.status_code == st and len(ns.req.calls) == 1


def test_media_recovery_retry(monkeypatch):
    import gama_media_recovery as mr
    monkeypatch.setattr(mr, "is_media_limit_error", lambda st, t: True)
    monkeypatch.setattr(mr, "recover_payload", lambda msgs, **k: {"recovered": True, "messages": [{"role": "user", "content": "trim"}], "removed": 1, "saved_bytes": 5})
    ns = _ns([R(413, "too big"), R(200, "ok")])
    r = lp.llm_post(ns, "u", {"messages": [{"role": "user", "content": "big"}]}, {}, 5)
    assert r.status_code == 200
    assert ns.req.calls[1]["json"]["messages"] == [{"role": "user", "content": "trim"}]


def test_media_recovery_not_recovered(monkeypatch):
    import gama_media_recovery as mr
    monkeypatch.setattr(mr, "is_media_limit_error", lambda st, t: True)
    monkeypatch.setattr(mr, "recover_payload", lambda msgs, **k: {"recovered": False})
    ns = _ns([R(413, "too big")])
    r = lp.llm_post(ns, "u", {"messages": []}, {}, 5)
    assert r.status_code == 413 and len(ns.req.calls) == 1


def test_non_transient_exception_raised_no_retry():
    ns = _ns([ValueError("bad value")])
    with pytest.raises(ValueError):
        lp.llm_post(ns, "u", {}, {}, 5)
    assert len(ns.req.calls) == 1 and ns.time.sleeps == []


def test_transient_exception_retries_then_succeeds():
    ns = _ns([RuntimeError("Connection reset"), R(200, "ok")])
    r = lp.llm_post(ns, "u", {"a": 1}, {}, 60)
    assert r.status_code == 200 and len(ns.req.calls) == 2
    assert ns.time.sleeps == [1.5]
    t2 = ns.req.calls[1]["timeout"]
    assert 5.0 <= t2 <= 90.0
    assert any("LLM_NET_RETRY_V1" in a[0] for a in ns.logs)


def test_transient_exception_exhausts_and_raises_last():
    ns = _ns([RuntimeError("timeout 1"), RuntimeError("timed out 2"),
              RuntimeError("connection 3"), RuntimeError("reset 4")])
    with pytest.raises(RuntimeError, match="reset 4"):
        lp.llm_post(ns, "u", {}, {}, 600)
    assert len(ns.req.calls) == 4


def test_short_timeout_deadline_skips_retries_and_raises_original():
    ns = _ns([RuntimeError("timeout")])
    with pytest.raises(RuntimeError, match="timeout"):
        lp.llm_post(ns, "u", {}, {}, 2)
    assert len(ns.req.calls) == 1 and ns.time.sleeps == []


def test_tuple_timeout_retry_keeps_connect_part():
    ns = _ns([RuntimeError("ssl error"), R(200, "ok")])
    r = lp.llm_post(ns, "u", {}, {}, (3, 60))
    assert r.status_code == 200
    t2 = ns.req.calls[1]["timeout"]
    assert isinstance(t2, tuple) and t2[0] == 3 and 5.0 <= t2[1] <= 90.0


def test_bad_timeout_falls_back_to_60s_deadline():
    ns = _ns([RuntimeError("connection reset"), R(200, "ok")])
    r = lp.llm_post(ns, "u", {}, {}, "abc")
    assert r.status_code == 200 and len(ns.req.calls) == 2


def test_encoding_set_failure_ignored():
    class Frozen:
        status_code = 200
        text = ""
        __slots__ = ()

    ns = _ns([Frozen()])
    r = lp.llm_post(ns, "u", {}, {}, 5)
    assert isinstance(r, Frozen)


def test_non_dict_body_400_no_retries():
    ns = _ns([R(400, "reasoning_content")])
    r = lp.llm_post(ns, "u", ["x"], {}, 5)
    assert r.status_code == 400 and len(ns.req.calls) == 1


def test_wrapper_forwards_harness_module(monkeypatch):
    seen = {}

    def fake(h, url, body, headers, timeout):
        seen["a"] = (h, url, body, headers, timeout)
        return "RESULT"

    monkeypatch.setattr(g, "_llm_post_core", fake)
    out = g._llm_post("U", {"b": 1}, {"h": 2}, 7)
    assert out == "RESULT"
    h, url, body, headers, timeout = seen["a"]
    assert h is g and (url, body, headers, timeout) == ("U", {"b": 1}, {"h": 2}, 7)


def test_wrapper_live_harness_deps(monkeypatch):
    ok = R(200, "ok")
    fr = FakeRequests([ok])
    monkeypatch.setattr(g, "requests", fr)
    monkeypatch.setattr(g, "_http_hook_response", lambda u, b, h: None)
    r = g._llm_post("http://z", {"messages": []}, {"k": "v"}, 11)
    assert r is ok
    assert fr.calls[0]["url"] == "http://z" and fr.calls[0]["timeout"] == 11
    assert fr.calls[0]["headers"] == {"k": "v"}
