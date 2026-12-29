"""Provider backoff core: Retry-After parsing, cooldown zero/cap, paid in-place retry, free sleep."""
import time

import gama_harness as g


class FakeResp:
    def __init__(self, status_code=200, headers=None, payload=None, lines=None):
        self.status_code = int(status_code)
        self.headers = dict(headers or {})
        self._payload = payload if payload is not None else {}
        self._lines = list(lines or [])
        self.text = ""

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


def test_retry_after_s_numeric_date_zero_and_cap(monkeypatch):
    assert g._retry_after_s(FakeResp(429, {"Retry-After": "3"})) == 3.0
    assert g._retry_after_s(FakeResp(429, {"Retry-After": "0"})) == 0.0
    assert g._retry_after_s(FakeResp(429, {}), default=7) == 7
    assert g._retry_after_s(FakeResp(429, {"Retry-After": "garbage"}), default=9) == 9
    future = time.strftime("%a, %d %b %Y %H:%M:%S GMT", time.gmtime(time.time() + 5))
    _v = g._retry_after_s(FakeResp(429, {"Retry-After": future}))
    assert 3.0 <= _v <= 5.0
    monkeypatch.setenv("GAMA_RETRY_AFTER_MAX", "5")
    assert g._retry_after_s(FakeResp(429, {"Retry-After": "60"})) == 5.0
    monkeypatch.setenv("GAMA_RETRY_AFTER_MAX", "0")
    assert g._retry_after_s(FakeResp(429, {"Retry-After": "60"})) == 0.0
    monkeypatch.setenv("GAMA_RETRY_AFTER_MAX", "99999")
    assert g._retry_after_s(FakeResp(429, {"Retry-After": "60"})) == 60.0


def test_prov_cooldown_honors_zero_and_base(monkeypatch):
    monkeypatch.setattr(g, "_PROV_RETRY_AFTER_MAX", 120)
    monkeypatch.delenv("GAMA_RETRY_AFTER_MAX", raising=False)
    monkeypatch.delenv("GAMA_PROV_RETRY_AFTER_MAX", raising=False)
    g.DEAD_UNTIL.clear()
    g._prov_cooldown("dk-zero", resp=FakeResp(429, {"Retry-After": "0"}))
    assert g.DEAD_UNTIL["dk-zero"] - time.time() < 1.0
    g._prov_cooldown("dk-base", resp=FakeResp(429, {}), base=7)
    assert 5.0 <= g.DEAD_UNTIL["dk-base"] - time.time() <= 8.0
    g._prov_cooldown("dk-500", resp=FakeResp(503, {"Retry-After": "2"}))
    assert 1.0 <= g.DEAD_UNTIL["dk-500"] - time.time() <= 3.0
    g._prov_cooldown("dk-timeout", exc=TimeoutError("timeout"), base=4)
    assert 3.0 <= g.DEAD_UNTIL["dk-timeout"] - time.time() <= 5.0
    g._prov_cooldown("dk-400", resp=FakeResp(400))
    assert "dk-400" not in g.DEAD_UNTIL
    g._prov_cooldown("dk-401", resp=FakeResp(401))
    assert g.DEAD_UNTIL["dk-401"] - time.time() > 500
    g.DEAD_UNTIL.clear()


def test_prov_backoff_delay_and_retryable_matrix():
    assert g._prov_backoff_delay(FakeResp(429, {"Retry-After": "3"}), 0) == 3.0
    assert g._prov_backoff_delay(FakeResp(429, {"Retry-After": "0"}), 0) == 1.0
    assert g._prov_backoff_delay(FakeResp(429, {"Retry-After": "60"}), 0) == 5.0
    assert g._prov_backoff_delay(FakeResp(500, {}), 0) == 0.5
    assert g._prov_backoff_delay(FakeResp(500, {}), 1) == 1.0
    for c in (408, 429, 500, 502, 503, 504):
        assert g._prov_retryable_status(c) is True
    for c in (200, 400, 401, 402, 403, 404, 413):
        assert g._prov_retryable_status(c) is False


def _setup_fake_sync(monkeypatch, provider):
    monkeypatch.setenv("GAMA_EXACT_CACHE", "0")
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


def test_sync_paid_retries_429_once_then_succeeds(monkeypatch):
    prov = {"name": "testp", "base": "https://prov.example", "model": "m1", "key": "env:KEY"}
    _setup_fake_sync(monkeypatch, prov)
    calls = {"n": 0}
    sleeps = []

    def fake_post(url, body, headers, timeout):
        calls["n"] += 1
        if calls["n"] == 1:
            return FakeResp(429, {"Retry-After": "1"}, {"error": {"message": "rate limit"}})
        return FakeResp(200, {}, {"choices": [{"message": {"content": "ok"}}],
                                  "usage": {"prompt_tokens": 1, "completion_tokens": 1}})

    monkeypatch.setattr(g, "_llm_post", fake_post)
    monkeypatch.setattr(g.time, "sleep", lambda s: sleeps.append(s))
    r = g._llm_chat_core([{"role": "user", "content": "hi"}], timeout=30)
    assert r.get("ok") is True and r["message"]["content"] == "ok"
    assert calls["n"] == 2
    assert sleeps and 0.8 <= sleeps[0] <= 1.1
    assert not g.DEAD_UNTIL


def test_sync_paid_does_not_retry_400_and_cooldown_after_two_503s(monkeypatch):
    prov = {"name": "testp", "base": "https://prov.example", "model": "m1", "key": "env:KEY"}
    _setup_fake_sync(monkeypatch, prov)
    calls = {"n": 0}

    def fake_400(url, body, headers, timeout):
        calls["n"] += 1
        return FakeResp(400, {}, {"error": {"message": "bad"}})

    monkeypatch.setattr(g, "_llm_post", fake_400)
    monkeypatch.setattr(g.time, "sleep", lambda s: None)
    r = g._llm_chat_core([{"role": "user", "content": "hi"}], timeout=30)
    assert r.get("ok") is False and calls["n"] == 1
    assert not g.DEAD_UNTIL

    calls["n"] = 0

    def fake_503(url, body, headers, timeout):
        calls["n"] += 1
        return FakeResp(503, {"Retry-After": "0"}, {"error": {"message": "down"}})

    monkeypatch.setattr(g, "_llm_post", fake_503)
    r2 = g._llm_chat_core([{"role": "user", "content": "hi"}], timeout=30)
    assert r2.get("ok") is False and calls["n"] == 2
    assert any(k.startswith("testp|") for k in g.DEAD_UNTIL)
    g.DEAD_UNTIL.clear()


def test_free_llm_post_honors_retry_after_and_cap(monkeypatch):
    sleeps = []
    calls = {"n": 0}

    def fake_post_3(url, body, headers, timeout):
        calls["n"] += 1
        if calls["n"] == 1:
            return FakeResp(429, {"Retry-After": "3"}, {"error": {"message": "rate"}})
        return FakeResp(200, {}, {"choices": [{"message": {"content": "ok"}}]})

    monkeypatch.setattr(g, "_llm_post", fake_post_3)
    monkeypatch.setattr(g.time, "sleep", lambda s: sleeps.append(s))
    res = g._free_llm_post("https://free.example", {}, {}, 10)
    assert res.get("resp") is not None and calls["n"] == 2
    assert sleeps == [3.0]

    sleeps.clear()
    calls["n"] = 0

    def fake_post_60(url, body, headers, timeout):
        calls["n"] += 1
        return FakeResp(429, {"Retry-After": "60"}, {"error": {"message": "rate"}})

    monkeypatch.setattr(g, "_llm_post", fake_post_60)
    res2 = g._free_llm_post("https://free.example", {}, {}, 10)
    assert res2.get("err") and calls["n"] == 1
    assert sleeps == []
    assert res2.get("retry_after") == 60


def test_per_key_model_cooldown_key_independence(monkeypatch):
    monkeypatch.setenv("GAMA_EXACT_CACHE", "0")
    p1 = {"name": "samep", "base": "https://prov.example", "model": "m1", "key": "env:K1"}
    p2 = {"name": "samep", "base": "https://prov.example", "model": "m2", "key": "env:K2"}
    p3 = {"name": "samep", "base": "https://prov.example", "model": "m1", "key": "env:K3"}
    monkeypatch.setattr(g, "_resolve_provider_key", lambda k: {"env:K1": "secret-key-one-123456",
                                                               "env:K2": "secret-key-two-123456",
                                                               "env:K3": "secret-key-three-123456"}.get(k, ""))
    d1, d2, d3 = g._prov_dk(p1, "m1"), g._prov_dk(p2, "m2"), g._prov_dk(p3, "m1")
    assert d1 != d2 and d1 != d3 and d2 != d3
    for d in (d1, d2, d3):
        assert d.startswith("samep|") and "secret-key" not in d
    g.DEAD_UNTIL.clear()
    g._prov_cooldown(d1, resp=FakeResp(429, {"Retry-After": "60"}))
    assert g._prov_dead_remaining(p1, "m1") > 0
    assert g._prov_dead_remaining(p2, "m2") == 0
    assert g._prov_dead_remaining(p3, "m1") == 0
    assert g._effective_providers([p2, p3]) == [p2, p3]
    g.DEAD_UNTIL.clear()
