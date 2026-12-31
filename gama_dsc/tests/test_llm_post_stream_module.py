"""Offline characterization tests for gama_llm_post_stream.llm_post_stream
and the harness wrapper g._llm_post_stream."""
import types

import pytest

import gama_llm_post_stream as mod
import gama_harness as g


class FakeTime:
    def __init__(self, t=1000.0):
        self.t = t
        self.sleeps = []

    def time(self):
        return self.t

    def sleep(self, s):
        self.sleeps.append(s)
        self.t += s


class Resp:
    def __init__(self, status=200, text=""):
        self.status_code = status
        self.text = text
        self.closed = 0
        self.encoding = None

    def close(self):
        self.closed += 1


class FakeRequests:
    """Scripted requests.post: items are Resp or Exception instances."""

    def __init__(self, script):
        self.script = list(script)
        self.calls = []

    def post(self, url, **kw):
        self.calls.append((url, kw))
        item = self.script.pop(0)
        if isinstance(item, BaseException):
            raise item
        return item


def _ns(script, hook=None, sanitize=None, **kw):
    ft = FakeTime()
    rq = FakeRequests(script)
    rec = {"log": [], "dump": [], "fix": [], "hook": []}

    def _hook(url, body, headers):
        rec["hook"].append((url, body, headers))
        return hook

    def _fix(b):
        rec["fix"].append(b)
        b["messages"][0]["fixed"] = True

    ns = types.SimpleNamespace(
        _http_hook_response=_hook,
        _json_ctrl_sanitize=sanitize or (lambda b: b),
        _llm_400_dump=lambda url, body, r: rec["dump"].append((url, body, r)),
        _reason_fix_msgs=_fix,
        log=lambda *a, **k: rec["log"].append(a),
        requests=rq,
        time=ft,
    )
    for k, v in kw.items():
        setattr(ns, k, v)
    ns.rec, ns.ft, ns.rq = rec, ft, rq
    return ns


def _run(ns, body=None, timeout=(10, 30)):
    body = {"messages": [{"role": "user"}]} if body is None else body
    return mod.llm_post_stream(ns, "http://x/v1", body, {"h": 1}, timeout)


def test_hook_hit_short_circuits():
    sentinel = object()
    ns = _ns([], hook=sentinel)
    assert _run(ns) is sentinel
    assert ns.rq.calls == []
    assert len(ns.rec["hook"]) == 1


def test_sanitize_applied_before_hook_and_post():
    ns = _ns([Resp()], sanitize=lambda b: {"clean": True})
    _run(ns, body={"dirty": 1})
    assert ns.rec["hook"][0][1] == {"clean": True}
    assert ns.rq.calls[0][1]["json"] == {"clean": True}


def test_sanitize_error_propagates():
    def boom(b):
        raise ValueError("bad")
    ns = _ns([Resp()], sanitize=boom)
    with pytest.raises(ValueError):
        _run(ns)
    assert ns.rq.calls == []


def test_stream_success_sets_encoding_and_kwargs():
    r = Resp(200)
    ns = _ns([r])
    out = _run(ns)
    assert out is r and r.encoding == "utf-8"
    url, kw = ns.rq.calls[0]
    assert url == "http://x/v1"
    assert kw["stream"] is True and kw["headers"] == {"h": 1} and kw["timeout"] == (10, 30)


def test_encoding_set_failure_ignored():
    class Ro:
        status_code = 200

        def __setattr__(self, k, v):
            raise AttributeError(k)
    r = Ro()
    assert _run(_ns([r])) is r


def test_non_network_exception_reraised_no_retry():
    ns = _ns([ValueError("weird")])
    with pytest.raises(ValueError):
        _run(ns)
    assert len(ns.rq.calls) == 1 and ns.ft.sleeps == []


def test_network_retry_then_success():
    r = Resp(200)
    ns = _ns([RuntimeError("Connection reset"), r])
    out = _run(ns)
    assert out is r
    assert ns.ft.sleeps == [1.5]
    assert len(ns.rq.calls) == 2
    assert ns.rq.calls[1][1]["timeout"] == (10, 28.5)
    assert any("LLM_NET_RETRY_V1" in a[0] and a[1] == "warn" for a in ns.rec["log"])


def test_network_retry_scalar_timeout():
    ns = _ns([RuntimeError("timed out"), Resp()])
    _run(ns, timeout=20)
    assert ns.rq.calls[1][1]["timeout"] == 18.5


def test_network_retry_exhausts_three_raises_last():
    errs = [RuntimeError("timeout 0")] + [RuntimeError("timeout %d" % i) for i in (1, 2, 3)]
    ns = _ns(errs)
    with pytest.raises(RuntimeError, match="timeout 3"):
        _run(ns, timeout=(10, 120))
    assert len(ns.rq.calls) == 4
    assert ns.ft.sleeps == [1.5, 3.0, 6.0]


def test_network_deadline_too_short_raises_original():
    ns = _ns([ConnectionError("connection refused")])
    with pytest.raises(ConnectionError):
        _run(ns, timeout=(5, 2))
    assert len(ns.rq.calls) == 1 and ns.ft.sleeps == []


def test_network_bad_timeout_falls_back_to_60s_deadline():
    ns = _ns([RuntimeError("ssl error"), Resp()])
    _run(ns, timeout=("a", "bad"))
    assert len(ns.rq.calls) == 2


def test_network_deadline_reached_after_sleep_breaks():
    ns = _ns([RuntimeError("eof"), RuntimeError("eof again")])
    with pytest.raises(RuntimeError, match="eof again"):
        _run(ns, timeout=(1, 4))
    assert ns.ft.sleeps == [1.5, 1.5]
    assert len(ns.rq.calls) == 2


def test_media_recovery_413(monkeypatch):
    import gama_media_recovery as MR
    monkeypatch.setattr(MR, "recover_payload", lambda msgs, **kw: {
        "recovered": True, "messages": [{"role": "user", "slim": 1}], "removed": 2, "saved_bytes": 99})
    r1, r2 = Resp(413, "too big"), Resp(200)
    ns = _ns([r1, r2])
    out = _run(ns)
    assert out is r2 and r1.closed == 1
    assert ns.rq.calls[1][1]["json"]["messages"] == [{"role": "user", "slim": 1}]
    assert any("MEDIA_PAYLOAD_RECOVERY_V1" in a[0] for a in ns.rec["log"])


def test_media_recovery_not_recovered_returns_original(monkeypatch):
    import gama_media_recovery as MR
    monkeypatch.setattr(MR, "recover_payload", lambda msgs, **kw: {"recovered": False})
    r1 = Resp(413, "x")
    ns = _ns([r1])
    assert _run(ns) is r1
    assert len(ns.rq.calls) == 1 and r1.closed == 0


def test_media_recovery_skipped_without_messages_list():
    r1 = Resp(413, "x")
    ns = _ns([r1])
    assert _run(ns, body={"prompt": "p"}) is r1
    assert len(ns.rq.calls) == 1


def test_400_reasoning_content_retry():
    r1, r2 = Resp(400, "bad reasoning_content here"), Resp(200)
    body = {"messages": [{"role": "assistant"}]}
    ns = _ns([r1, r2])
    out = _run(ns, body=body)
    assert out is r2 and r1.closed == 1
    assert len(ns.rec["dump"]) == 1
    sent = ns.rq.calls[1][1]["json"]
    assert sent is not body and sent["messages"][0].get("fixed") is True
    assert "fixed" not in body["messages"][0]
    assert any("LLM_REASONING_RETRY_V1" in a[0] for a in ns.rec["log"])


def test_400_dump_failure_swallowed_and_no_retry():
    def bad_dump(*a):
        raise RuntimeError("dump")
    r1 = Resp(400, "reasoning_content")
    ns = _ns([r1], _llm_400_dump=bad_dump)
    assert _run(ns) is r1
    assert len(ns.rq.calls) == 1


def test_400_plain_no_retry_no_seed():
    r1 = Resp(400, "nope")
    ns = _ns([r1])
    assert _run(ns) is r1
    assert len(ns.rq.calls) == 1 and len(ns.rec["dump"]) == 1


def test_seed_fallback_on_400():
    r1, r2 = Resp(400, "seed unsupported"), Resp(200)
    body = {"messages": [{"role": "user"}], "seed": 7, "temperature": 0}
    ns = _ns([r1, r2])
    out = _run(ns, body=body)
    assert out is r2 and r1.closed == 1
    sent = ns.rq.calls[1][1]["json"]
    assert "seed" not in sent and sent["temperature"] == 0
    assert body["seed"] == 7
    assert any("LLM_SEED_UNSUPPORTED_V1" in a[0] for a in ns.rec["log"])


def test_reasoning_then_seed_chain():
    r1, r2, r3 = Resp(400, "reasoning_content"), Resp(400, "still"), Resp(200)
    body = {"messages": [{"role": "user"}], "seed": 1}
    ns = _ns([r1, r2, r3])
    out = _run(ns, body=body)
    assert out is r3 and len(ns.rq.calls) == 3
    assert "seed" not in ns.rq.calls[2][1]["json"]


def test_seed_not_retried_on_non_400():
    r1 = Resp(500, "err")
    ns = _ns([r1])
    assert _run(ns, body={"messages": [], "seed": 1}) is r1
    assert len(ns.rq.calls) == 1


def test_retry_post_failure_in_400_path_swallowed():
    r1 = Resp(400, "reasoning_content")
    ns = _ns([r1, RuntimeError("net")])
    assert _run(ns) is r1


def test_invalid_response_object_without_status():
    r = object()
    ns = _ns([r])
    assert _run(ns) is r


def test_none_status_treated_as_zero():
    r = Resp(None)
    ns = _ns([r])
    assert _run(ns) is r and len(ns.rq.calls) == 1


def test_wrapper_forwards_to_core(monkeypatch):
    seen = {}

    def fake(h, url, body, headers, timeout):
        seen.update(h=h, a=(url, body, headers, timeout))
        return "R"
    monkeypatch.setattr(g, "_llm_post_stream_core", fake)
    assert g._llm_post_stream("u", {"b": 1}, {"h": 2}, 5) == "R"
    assert seen["h"] is g and seen["a"] == ("u", {"b": 1}, {"h": 2}, 5)


def test_wrapper_live_harness_hook_hit(monkeypatch):
    sentinel = object()
    monkeypatch.setattr(g, "_http_hook_response", lambda u, b, h: sentinel)
    assert g._llm_post_stream("u", {"messages": []}, {}, 5) is sentinel
