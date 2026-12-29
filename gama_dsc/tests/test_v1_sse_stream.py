"""Real SSE streaming for /v1/chat/completions (OpenAI-compatible)."""
import json
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

import pytest

import gama_harness as g


@pytest.fixture
def v1_server(monkeypatch):
    monkeypatch.setitem(g.CONFIG, "token", "tok")
    monkeypatch.delenv("GAMA_V1_STREAM_REASONING", raising=False)
    try:
        g._model_override_clear()
    except Exception:
        pass
    srv = ThreadingHTTPServer(("127.0.0.1", 0), g.HarnessHandler)
    port = srv.server_address[1]
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    try:
        yield port
    finally:
        srv.shutdown()
        srv.server_close()
        th.join(timeout=3)
        try:
            g._model_override_clear()
        except Exception:
            pass


def _parse_sse(raw):
    out = []
    for block in raw.split("\n\n"):
        block = block.strip()
        if not block.startswith("data: "):
            continue
        data = block[6:].strip()
        if data == "[DONE]":
            out.append("[DONE]")
        else:
            out.append(json.loads(data))
    return out


def _post_v1(port, body, token="tok"):
    req = urllib.request.Request(
        "http://127.0.0.1:%d/v1/chat/completions" % port,
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json", "X-Token": token},
    )
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.status, dict(r.headers), r.read().decode("utf-8")


def _post_v1_error(port, body, token="tok"):
    req = urllib.request.Request(
        "http://127.0.0.1:%d/v1/chat/completions" % port,
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json", "X-Token": token},
    )
    try:
        urllib.request.urlopen(req, timeout=20)
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), json.loads(e.read().decode("utf-8"))
    raise AssertionError("expected HTTP error")


def test_v1_non_stream_unchanged(v1_server, monkeypatch):
    calls = {}

    def fake_chat(messages, tools=None, timeout=65, temperature=None, **kw):
        calls["chat"] = True
        return {"ok": True, "message": {"content": "hello json"}, "model": "m-test",
                "usage": {"prompt_tokens": 3, "completion_tokens": 2}}

    def fail_stream(*a, **k):
        raise AssertionError("llm_chat_stream must not run for stream:false")

    monkeypatch.setattr(g, "llm_chat", fake_chat)
    monkeypatch.setattr(g, "llm_chat_stream", fail_stream)
    status, headers, raw = _post_v1(v1_server, {"messages": [{"role": "user", "content": "hi"}]})
    body = json.loads(raw)
    assert status == 200
    assert body["object"] == "chat.completion"
    assert body["choices"][0]["message"]["content"] == "hello json"
    assert body["model"] == "m-test"
    assert calls.get("chat") is True


def test_v1_stream_real_deltas_and_order(v1_server, monkeypatch):
    seen = {}

    def fake_stream(messages, tools=None, timeout=65, temperature=None, on_content=None, on_reason=None, **kw):
        seen["timeout"] = timeout
        if on_reason:
            on_reason("mislim ")
        for ch in ("Hel", "lo ", "svijete"):
            on_content(ch)
        return {"ok": True, "message": {"content": "Hello svijete"}, "model": "m1",
                "finish_reason": "stop", "usage": {"prompt_tokens": 3, "completion_tokens": 4}}

    monkeypatch.setattr(g, "llm_chat_stream", fake_stream)
    status, headers, raw = _post_v1(v1_server, {"messages": [{"role": "user", "content": "hi"}],
                                               "stream": True, "timeout": 9999})
    assert status == 200
    assert "text/event-stream" in headers.get("Content-Type", "")
    assert seen["timeout"] == 600
    events = _parse_sse(raw)
    assert events[-1] == "[DONE]"
    chunks = events[:-1]
    assert chunks and all(c["object"] == "chat.completion.chunk" for c in chunks)
    assert len({c["id"] for c in chunks}) == 1
    content = "".join(str(c["choices"][0]["delta"].get("content") or "") for c in chunks
                      if c.get("choices"))
    assert content == "Hello svijete"
    assert any((c["choices"][0]["delta"].get("reasoning_content") == "mislim ")
               for c in chunks if c.get("choices"))
    assert any(c["choices"][0].get("finish_reason") == "stop" for c in chunks if c.get("choices"))


def test_v1_stream_budget_and_generic_errors_before_headers(v1_server, monkeypatch):
    monkeypatch.setattr(g, "llm_chat_stream",
                        lambda *a, **k: {"ok": False, "err": "dnevni budzet limit"})
    code, headers, body = _post_v1_error(v1_server, {"messages": [{"role": "user", "content": "hi"}],
                                                     "stream": True})
    assert code == 429
    assert headers.get("Retry-After") == "60"
    assert body["error"]["type"] == "budget"
    assert "text/event-stream" not in headers.get("Content-Type", "")

    monkeypatch.setattr(g, "llm_chat_stream", lambda *a, **k: {"ok": False, "err": "provider down"})
    code2, headers2, body2 = _post_v1_error(v1_server, {"messages": [{"role": "user", "content": "hi"}],
                                                        "stream": True})
    assert code2 == 502
    assert body2["error"]["type"] == "upstream"
    assert "text/event-stream" not in headers2.get("Content-Type", "")


def test_v1_stream_error_after_partial_emits_error_and_done(v1_server, monkeypatch):
    def fake_stream(messages, **kw):
        kw["on_content"]("partial")
        return {"ok": False, "err": "upstream broke"}

    monkeypatch.setattr(g, "llm_chat_stream", fake_stream)
    status, headers, raw = _post_v1(v1_server, {"messages": [{"role": "user", "content": "hi"}],
                                               "stream": True})
    assert status == 200 and "text/event-stream" in headers.get("Content-Type", "")
    events = _parse_sse(raw)
    assert events[-1] == "[DONE]"
    deltas = "".join(str(c["choices"][0]["delta"].get("content") or "") for c in events[:-1]
                     if isinstance(c, dict) and c.get("choices"))
    assert deltas == "partial"
    assert any(isinstance(e, dict) and (e.get("error") or {}).get("type") == "upstream" for e in events)


def test_v1_stream_tool_calls_chunk_and_no_internal_keys(v1_server, monkeypatch):
    def fake_stream(messages, **kw):
        return {"ok": True, "message": {
                    "content": "",
                    "tool_calls": [{"id": "call_1", "type": "function", "_pg_t": 123.0,
                                    "function": {"name": "fs_read", "arguments": {"path": "x"}}}]},
                "finish_reason": "tool_calls"}

    monkeypatch.setattr(g, "llm_chat_stream", fake_stream)
    status, headers, raw = _post_v1(v1_server, {"messages": [{"role": "user", "content": "hi"}],
                                               "stream": True,
                                               "tools": [{"type": "function", "function": {"name": "fs_read"}}]})
    assert status == 200
    events = _parse_sse(raw)
    assert events[-1] == "[DONE]"
    chunks = events[:-1]
    tc_chunks = [c for c in chunks if c.get("choices") and c["choices"][0]["delta"].get("tool_calls")]
    assert len(tc_chunks) == 1
    tcs = tc_chunks[0]["choices"][0]["delta"]["tool_calls"]
    assert tcs[0]["index"] == 0 and tcs[0]["id"] == "call_1" and tcs[0]["type"] == "function"
    assert tcs[0]["function"]["name"] == "fs_read"
    assert json.loads(tcs[0]["function"]["arguments"]) == {"path": "x"}
    assert "_pg_t" not in tcs[0] and "_pg_t" not in tcs[0]["function"]
    assert any(c["choices"][0].get("finish_reason") == "tool_calls" for c in chunks if c.get("choices"))


def test_v1_stream_include_usage_and_full_content_without_callbacks(v1_server, monkeypatch):
    def fake_stream(messages, **kw):
        return {"ok": True, "message": {"content": "cijeli tekst"}, "finish_reason": "stop",
                "usage": {"prompt_tokens": 5, "completion_tokens": 7}}

    monkeypatch.setattr(g, "llm_chat_stream", fake_stream)
    status, headers, raw = _post_v1(v1_server, {"messages": [{"role": "user", "content": "hi"}],
                                               "stream": True,
                                               "stream_options": {"include_usage": True}})
    assert status == 200
    events = _parse_sse(raw)
    assert events[-1] == "[DONE]"
    chunks = events[:-1]
    content = "".join(str(c["choices"][0]["delta"].get("content") or "") for c in chunks
                      if c.get("choices"))
    assert content == "cijeli tekst"
    usage_chunks = [c for c in chunks if c.get("choices") == [] and c.get("usage")]
    assert usage_chunks and usage_chunks[0]["usage"]["total_tokens"] == 12


def test_v1_stream_content_mismatch_after_partial_does_not_duplicate(v1_server, monkeypatch):
    def fake_stream(messages, **kw):
        kw["on_content"]("abc")
        return {"ok": True, "message": {"content": "different"}, "finish_reason": "stop"}

    monkeypatch.setattr(g, "llm_chat_stream", fake_stream)
    status, headers, raw = _post_v1(v1_server, {"messages": [{"role": "user", "content": "hi"}],
                                               "stream": True})
    assert status == 200
    events = _parse_sse(raw)
    assert events[-1] == "[DONE]"
    deltas = "".join(str(c["choices"][0]["delta"].get("content") or "") for c in events[:-1]
                     if isinstance(c, dict) and c.get("choices"))
    assert deltas == "abc"
    assert any(isinstance(e, dict) and "mismatch" in str((e.get("error") or {}).get("message"))
               for e in events)


def test_v1_stream_auth_and_bad_model(v1_server, monkeypatch):
    called = {"n": 0}
    monkeypatch.setattr(g, "llm_chat_stream",
                        lambda *a, **k: called.__setitem__("n", called["n"] + 1) or
                        {"ok": True, "message": {"content": "x"}})
    code, headers, body = _post_v1_error(v1_server, {"messages": [{"role": "user", "content": "hi"}],
                                                     "stream": True}, token="wrong")
    assert code == 401 and body["error"]["type"] == "auth"
    code2, headers2, body2 = _post_v1_error(v1_server, {"messages": [{"role": "user", "content": "hi"}],
                                                        "stream": True, "model": "bad model"})
    assert code2 == 400 and body2["error"]["type"] == "invalid_request"
    assert called["n"] == 0


def test_v1_stream_preserves_length_finish_reason(v1_server, monkeypatch):
    def fake_stream(messages, **kw):
        kw["on_content"]("cut text")
        return {"ok": True, "message": {"content": "cut text"}, "finish_reason": "length"}

    monkeypatch.setattr(g, "llm_chat_stream", fake_stream)
    status, headers, raw = _post_v1(v1_server, {"messages": [{"role": "user", "content": "hi"}],
                                               "stream": True})
    assert status == 200
    events = _parse_sse(raw)
    assert events[-1] == "[DONE]"
    finishes = [c["choices"][0].get("finish_reason") for c in events[:-1]
                if isinstance(c, dict) and c.get("choices")]
    assert "length" in finishes
