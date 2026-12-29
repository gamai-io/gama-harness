"""Native Anthropic/Gemini provider wiring in harness sync + stream loops (offline)."""
import json

import gama_harness as g


class FakeResp:
    def __init__(self, status_code=200, headers=None, payload=None, lines=None, text=None):
        self.status_code = int(status_code)
        self.headers = dict(headers or {})
        self._payload = payload if payload is not None else {}
        self._lines = list(lines or [])
        self.text = "" if text is None else str(text)

    def json(self):
        return self._payload

    def raise_for_status(self):
        if self.status_code >= 400:
            e = RuntimeError("HTTP %s" % self.status_code)
            e.response = self
            raise e

    def close(self):
        pass

    def iter_lines(self, decode_unicode=True):
        return iter(self._lines)


def _setup(monkeypatch, provider):
    monkeypatch.setenv("GAMA_EXACT_CACHE", "0")
    monkeypatch.setenv("GAMA_PROMPT_CACHE", "0")
    monkeypatch.setattr(g, "_provider_list", lambda kind: [provider] if kind == "llm" else [])
    monkeypatch.setattr(g, "_effective_providers", lambda provs: provs)
    monkeypatch.setattr(g, "_resolve_provider_key", lambda k: "test-key-123456789")
    monkeypatch.setattr(g, "_provider_name_or_base_is_local", lambda *a, **k: False)
    monkeypatch.setattr(g, "_free_model_id", lambda m: None)
    monkeypatch.setattr(g, "_model_override_get", lambda: None)
    monkeypatch.setattr(g, "_external_profile", lambda: False)
    monkeypatch.setattr(g, "_profile_full", lambda: False)
    monkeypatch.setattr(g, "_usage_add", lambda *a, **k: None)
    monkeypatch.setattr(g, "_cost_track", lambda *a, **k: None)
    monkeypatch.setattr(g, "PROVIDERS", [provider])
    monkeypatch.setattr(g, "PROV_ALLOWED", tuple())
    monkeypatch.setattr(g, "PROV_FAST", tuple())
    g.DEAD_UNTIL.clear()


def test_sync_anthropic_request_and_response(monkeypatch):
    prov = {"name": "anth", "base": "https://api.anthropic.com",
            "model": "claude-sonnet-4-5", "key": "env:ANTHROPIC_API_KEY", "api": "anthropic"}
    _setup(monkeypatch, prov)
    seen = {}

    def fake_post(url, body, headers, timeout):
        seen.update({"url": url, "body": body, "headers": dict(headers)})
        return FakeResp(200, {}, {
            "content": [
                {"type": "thinking", "thinking": "hmm"},
                {"type": "text", "text": "cao"},
                {"type": "tool_use", "id": "toolu_1", "name": "read_file",
                 "input": {"path": "a.txt"}},
            ],
            "stop_reason": "tool_use",
            "usage": {"input_tokens": 11, "output_tokens": 7},
        })

    monkeypatch.setattr(g, "_llm_post", fake_post)
    tools = [{"type": "function", "function": {"name": "read_file", "description": "read",
                                                "parameters": {"type": "object",
                                                               "properties": {"path": {"type": "string"}}}}}]
    r = g._llm_chat_core(
        [{"role": "system", "content": "sys"}, {"role": "user", "content": "hi"}],
        tools=tools, timeout=30)
    assert r.get("ok") is True, r
    assert seen["url"] == "https://api.anthropic.com/v1/messages"
    assert seen["headers"].get("x-api-key") == "test-key-123456789"
    assert "Authorization" not in seen["headers"]
    assert seen["headers"].get("anthropic-version") == "2023-06-01"
    assert seen["body"]["system"] == "sys"
    assert seen["body"]["messages"] == [{"role": "user", "content": "hi"}]
    assert seen["body"]["tools"][0]["name"] == "read_file"
    assert seen["body"]["stream"] is False
    assert r["message"]["content"] == "cao"
    assert r["message"]["reasoning_content"] == "hmm"
    assert r["message"]["tool_calls"][0]["function"]["name"] == "read_file"
    assert json.loads(r["message"]["tool_calls"][0]["function"]["arguments"]) == {"path": "a.txt"}
    assert r["finish_reason"] == "tool_calls"
    assert r["usage"]["prompt_tokens"] == 11 and r["usage"]["completion_tokens"] == 7


def test_sync_gemini_request_and_response(monkeypatch):
    prov = {"name": "gem", "base": "https://generativelanguage.googleapis.com",
            "model": "gemini-2.0-flash", "key": "env:GEMINI_API_KEY", "api": "gemini"}
    _setup(monkeypatch, prov)
    seen = {}

    def fake_post(url, body, headers, timeout):
        seen.update({"url": url, "body": body, "headers": dict(headers)})
        return FakeResp(200, {}, {
            "candidates": [{"content": {"parts": [{"text": "zdravo"}]}, "finishReason": "STOP"}],
            "usageMetadata": {"promptTokenCount": 5, "candidatesTokenCount": 3},
        })

    monkeypatch.setattr(g, "_llm_post", fake_post)
    r = g._llm_chat_core(
        [{"role": "system", "content": "sys"}, {"role": "user", "content": "hi"}], timeout=30)
    assert r.get("ok") is True, r
    assert seen["url"] == ("https://generativelanguage.googleapis.com/v1beta"
                           "/models/gemini-2.0-flash:generateContent")
    assert "key=" not in seen["url"]
    assert seen["headers"].get("x-goog-api-key") == "test-key-123456789"
    assert seen["body"]["systemInstruction"]["parts"][0]["text"] == "sys"
    assert seen["body"]["contents"] == [{"role": "user", "parts": [{"text": "hi"}]}]
    assert r["message"]["content"] == "zdravo"
    assert r["finish_reason"] == "stop"
    assert r["usage"]["prompt_tokens"] == 5 and r["usage"]["completion_tokens"] == 3


def test_stream_anthropic_sse(monkeypatch):
    prov = {"name": "anth", "base": "https://api.anthropic.com",
            "model": "claude-sonnet-4-5", "key": "env:ANTHROPIC_API_KEY", "api": "anthropic"}
    _setup(monkeypatch, prov)
    lines = [
        "event: message_start",
        'data: {"type":"message_start","message":{"usage":{"input_tokens":9,"output_tokens":1}}}',
        "",
        "event: content_block_start",
        'data: {"type":"content_block_start","index":0,"content_block":{"type":"thinking","thinking":""}}',
        "event: content_block_delta",
        'data: {"type":"content_block_delta","index":0,"delta":{"type":"thinking_delta","thinking":"mislim"}}',
        "event: content_block_stop",
        'data: {"type":"content_block_stop","index":0}',
        "event: content_block_start",
        'data: {"type":"content_block_start","index":1,"content_block":{"type":"text","text":""}}',
        "event: content_block_delta",
        'data: {"type":"content_block_delta","index":1,"delta":{"type":"text_delta","text":"cao "}}',
        "event: content_block_delta",
        'data: {"type":"content_block_delta","index":1,"delta":{"type":"text_delta","text":"svijete"}}',
        "event: content_block_start",
        'data: {"type":"content_block_start","index":2,"content_block":{"type":"tool_use","id":"tu_1","name":"read_file"}}',
        "event: content_block_delta",
        'data: {"type":"content_block_delta","index":2,"delta":{"type":"input_json_delta","partial_json":"{\\"path\\":"}}',
        "event: content_block_delta",
        'data: {"type":"content_block_delta","index":2,"delta":{"type":"input_json_delta","partial_json":"\\"a.txt\\"}"}}',
        "event: content_block_stop",
        'data: {"type":"content_block_stop","index":2}',
        "event: message_delta",
        'data: {"type":"message_delta","delta":{"stop_reason":"tool_use"},"usage":{"output_tokens":12}}',
        "event: message_stop",
        'data: {"type":"message_stop"}',
    ]
    seen = {}

    def fake_stream(url, body, headers, timeout):
        seen.update({"url": url, "body": body, "headers": dict(headers)})
        return FakeResp(200, {"Content-Type": "text/event-stream"}, {}, lines=lines)

    monkeypatch.setattr(g, "_llm_post_stream", fake_stream)
    content, reason = [], []
    r = g._llm_chat_stream_core(
        [{"role": "user", "content": "hi"}], tools=[
            {"type": "function", "function": {"name": "read_file", "parameters": {"type": "object"}}}],
        timeout=30, on_content=content.append, on_reason=reason.append)
    assert r.get("ok") is True, r
    assert seen["url"] == "https://api.anthropic.com/v1/messages"
    assert seen["body"]["stream"] is True
    assert "".join(content) == "cao svijete"
    assert "".join(reason) == "mislim"
    assert r["message"]["content"] == "cao svijete"
    assert r["message"]["tool_calls"][0]["function"]["name"] == "read_file"
    assert json.loads(r["message"]["tool_calls"][0]["function"]["arguments"]) == {"path": "a.txt"}
    assert r["finish_reason"] == "tool_calls"
    assert r["usage"]["prompt_tokens"] == 9 and r["usage"]["completion_tokens"] == 12


def test_stream_gemini_sse(monkeypatch):
    prov = {"name": "gem", "base": "https://generativelanguage.googleapis.com/v1beta",
            "model": "gemini-2.0-flash", "key": "env:GEMINI_API_KEY", "api": "gemini"}
    _setup(monkeypatch, prov)
    lines = [
        'data: {"candidates":[{"content":{"parts":[{"text":"hej"}]}}]}',
        'data: {"candidates":[{"content":{"parts":[{"functionCall":{"name":"read_file","args":{"path":"b.txt"}}}]},"finishReason":"STOP"}],"usageMetadata":{"promptTokenCount":4,"candidatesTokenCount":6}}',
    ]
    seen = {}

    def fake_stream(url, body, headers, timeout):
        seen.update({"url": url, "body": body, "headers": dict(headers)})
        return FakeResp(200, {"Content-Type": "text/event-stream"}, {}, lines=lines)

    monkeypatch.setattr(g, "_llm_post_stream", fake_stream)
    content = []
    r = g._llm_chat_stream_core(
        [{"role": "user", "content": "hi"}], tools=[
            {"type": "function", "function": {"name": "read_file", "parameters": {"type": "object"}}}],
        timeout=30, on_content=content.append)
    assert r.get("ok") is True, r
    assert seen["url"] == ("https://generativelanguage.googleapis.com/v1beta"
                           "/models/gemini-2.0-flash:streamGenerateContent?alt=sse")
    assert seen["headers"].get("x-goog-api-key") == "test-key-123456789"
    assert content == ["hej"]
    assert r["message"]["content"] == "hej"
    assert r["message"]["tool_calls"][0]["function"]["name"] == "read_file"
    assert json.loads(r["message"]["tool_calls"][0]["function"]["arguments"]) == {"path": "b.txt"}
    assert r["finish_reason"] == "tool_calls"
    assert r["usage"]["prompt_tokens"] == 4 and r["usage"]["completion_tokens"] == 6


def test_stream_native_non_sse_json_fallback(monkeypatch):
    prov = {"name": "gem", "base": "https://generativelanguage.googleapis.com",
            "model": "gemini-2.0-flash", "key": "env:GEMINI_API_KEY", "api": "gemini"}
    _setup(monkeypatch, prov)
    payload = {
        "candidates": [{"content": {"parts": [{"text": "json odgovor"}]}, "finishReason": "STOP"}],
        "usageMetadata": {"promptTokenCount": 2, "candidatesTokenCount": 3},
    }
    monkeypatch.setattr(g, "_llm_post_stream", lambda *a, **k: FakeResp(
        200, {"Content-Type": "application/json"}, payload, text=json.dumps(payload)))
    got = []
    r = g._llm_chat_stream_core([{"role": "user", "content": "hi"}], timeout=30,
                                on_content=got.append)
    assert r.get("ok") is True, r
    assert got == ["json odgovor"]
    assert r["message"]["content"] == "json odgovor"
    assert r["usage"]["prompt_tokens"] == 2


def test_openai_path_unchanged_without_api(monkeypatch):
    prov = {"name": "oai", "base": "https://api.openai.com/v1",
            "model": "gpt-4o-mini", "key": "env:OPENAI_API_KEY"}
    _setup(monkeypatch, prov)
    seen = {}

    def fake_post(url, body, headers, timeout):
        seen.update({"url": url, "body": body, "headers": dict(headers)})
        return FakeResp(200, {}, {"choices": [{"message": {"content": "ok"}}],
                                  "usage": {"prompt_tokens": 1, "completion_tokens": 1}})

    monkeypatch.setattr(g, "_llm_post", fake_post)
    r = g._llm_chat_core([{"role": "user", "content": "hi"}], timeout=30)
    assert r.get("ok") is True and r["message"]["content"] == "ok"
    assert seen["url"] == "https://api.openai.com/v1/chat/completions"
    assert seen["body"]["messages"] == [{"role": "user", "content": "hi"}]
    assert seen["headers"].get("Authorization") == "Bearer test-key-123456789"
    assert "finish_reason" not in r


def test_provider_settings_persist_api_kind(monkeypatch, tmp_path):
    pfile = tmp_path / "providers.json"
    monkeypatch.setattr(g, "_provider_file_path", lambda: str(pfile))
    monkeypatch.setattr(g, "_provider_validate_url", lambda b: (b.rstrip("/"), None))
    monkeypatch.setattr(g, "_provider_base_local", lambda b: False)
    monkeypatch.setattr(g, "_llm_key_ok", lambda k: bool(k) and len(k) >= 8)
    monkeypatch.setattr(g, "PROVIDERS", [])
    monkeypatch.setattr(g, "PROV_ALLOWED", tuple())
    res = g._provider_settings_action({
        "action": "save", "name": "anth", "base": "https://api.anthropic.com",
        "model": "claude-sonnet-4-5", "key": "sk-ant-test-123456789", "api": "anthropic"})
    assert res.get("ok") is True, res
    data = json.loads(pfile.read_text(encoding="utf-8"))
    assert data[0]["api"] == "anthropic"
    assert res["providers"][0]["api"] == "anthropic"
    # saving without api preserves prior native api
    res2 = g._provider_settings_action({
        "action": "save", "name": "anth", "base": "https://api.anthropic.com",
        "model": "claude-sonnet-4-6", "key": "sk-ant-test-123456789"})
    assert res2.get("ok") is True, res2
    data2 = json.loads(pfile.read_text(encoding="utf-8"))
    assert data2[0]["api"] == "anthropic" and data2[0]["model"] == "claude-sonnet-4-6"
