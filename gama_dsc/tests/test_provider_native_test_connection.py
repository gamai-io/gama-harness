"""Native provider test-connection endpoint + native preset support (offline)."""
import json

import gama_harness as g


class FakeResp:
    def __init__(self, status_code=200, payload=None):
        self.status_code = int(status_code)
        self._payload = payload if payload is not None else {}

    def json(self):
        return self._payload


class FakeRequests:
    def __init__(self, get_resp=None, post_resp=None):
        self.get_calls = []
        self.post_calls = []
        self._get_resp = get_resp or FakeResp(200, {"data": []})
        self._post_resp = post_resp or FakeResp(200, {})

    def get(self, url, **kwargs):
        self.get_calls.append({"url": url, **kwargs})
        return self._get_resp

    def post(self, url, **kwargs):
        self.post_calls.append({"url": url, **kwargs})
        return self._post_resp


def test_anthropic_test_connection_uses_messages_api(monkeypatch):
    fr = FakeRequests(post_resp=FakeResp(200, {"content": [{"type": "text", "text": "pong"}]}))
    monkeypatch.setattr(g, "requests", fr)
    r = g._provider_test_connection("https://api.anthropic.com", "sk-ant-test-123456",
                                    "claude-sonnet-4-5", api="anthropic")
    assert r == {"ok": True, "status": 200, "models": []}
    assert not fr.get_calls
    assert len(fr.post_calls) == 1
    call = fr.post_calls[0]
    assert call["url"] == "https://api.anthropic.com/v1/messages"
    assert call["headers"].get("x-api-key") == "sk-ant-test-123456"
    assert "Authorization" not in call["headers"]
    assert call["json"]["max_tokens"] == 1
    assert call["json"]["messages"] == [{"role": "user", "content": "ping"}]


def test_gemini_test_connection_no_key_in_url(monkeypatch):
    fr = FakeRequests(post_resp=FakeResp(200, {"candidates": []}))
    monkeypatch.setattr(g, "requests", fr)
    r = g._provider_test_connection("https://generativelanguage.googleapis.com",
                                    "gem-key-123456", "gemini-2.5-flash", api="gemini")
    assert r == {"ok": True, "status": 200, "models": []}
    call = fr.post_calls[0]
    assert call["url"] == ("https://generativelanguage.googleapis.com/v1beta"
                           "/models/gemini-2.5-flash:generateContent")
    assert "key=" not in call["url"] and "gem-key-123456" not in call["url"]
    assert call["headers"].get("x-goog-api-key") == "gem-key-123456"
    assert call["json"]["generationConfig"]["maxOutputTokens"] == 1


def test_native_test_connection_auth_and_error_scrub(monkeypatch):
    monkeypatch.setattr(g, "requests", FakeRequests(post_resp=FakeResp(401, {})))
    r = g._provider_test_connection("https://api.anthropic.com", "sk-ant-bad-key",
                                    "claude-sonnet-4-5", api="anthropic")
    assert r["ok"] is False and r["status"] == 401 and "Authentication failed" in r["err"]
    monkeypatch.setattr(g, "requests", FakeRequests(post_resp=FakeResp(
        400, {"error": {"message": "bad key sk-ant-secret-value-123"}})))
    r2 = g._provider_test_connection("https://api.anthropic.com", "sk-ant-secret-value-123",
                                     "claude-sonnet-4-5", api="anthropic")
    assert r2["ok"] is False and r2["status"] == 400
    assert "sk-ant-secret-value-123" not in r2["err"]


def test_openai_test_connection_path_unchanged(monkeypatch):
    fr = FakeRequests(get_resp=FakeResp(200, {"data": [{"id": "gpt-4o-mini"}]}))
    monkeypatch.setattr(g, "requests", fr)
    r = g._provider_test_connection("https://api.openai.com/v1", "openai-key-123456",
                                    "gpt-4o-mini", api="openai")
    assert r == {"ok": True, "status": 200, "models": ["gpt-4o-mini"]}
    assert fr.get_calls and fr.get_calls[0]["url"] == "https://api.openai.com/v1/models"
    assert not fr.post_calls


def test_settings_test_action_forwards_api_and_old_api(monkeypatch, tmp_path):
    pfile = tmp_path / "providers.json"
    pfile.write_text(json.dumps([{
        "name": "gem", "base": "https://generativelanguage.googleapis.com",
        "key": "gem-key-123456", "model": "gemini-2.5-flash", "api": "gemini",
        "tier": "main", "enabled": True}]), encoding="utf-8")
    monkeypatch.setattr(g, "_provider_file_path", lambda: str(pfile))
    monkeypatch.setattr(g, "_provider_validate_url", lambda b: (b.rstrip("/"), None))
    monkeypatch.setattr(g, "_provider_base_local", lambda b: False)
    monkeypatch.setattr(g, "_llm_key_ok", lambda k: bool(k) and len(k) >= 8)
    calls = []

    def fake_test(base, key, model, timeout=12, api="openai"):
        calls.append({"base": base, "key": key, "model": model, "api": api})
        return {"ok": True, "status": 200, "models": []}

    monkeypatch.setattr(g, "_provider_test_connection", fake_test)
    r = g._provider_settings_action({"action": "test", "name": "gem"})
    assert r.get("ok") is True
    assert calls[-1]["api"] == "gemini"
    r2 = g._provider_settings_action({"action": "test", "name": "gem", "api": "anthropic"})
    assert r2.get("ok") is True
    assert calls[-1]["api"] == "anthropic"


def test_native_presets_exposed():
    by_id = {p["id"]: p for p in g._PROVIDER_PRESETS}
    assert by_id["anthropic_native"]["api"] == "anthropic"
    assert by_id["anthropic_native"]["base"] == "https://api.anthropic.com"
    assert by_id["gemini_native"]["api"] == "gemini"
    assert by_id["gemini_native"]["base"] == "https://generativelanguage.googleapis.com"
    assert by_id["google"]["id"] == "google"  # OpenAI-compatible preset preserved
