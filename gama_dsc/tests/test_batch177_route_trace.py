"""Batch 177 (A): ROUTE_TRACE_V1 + sync LLM route attempt recording / hard deadline / retry."""
import json

import pytest

import gama_harness as g
from gama_core.llm import route_trace as rt


@pytest.fixture(autouse=True)
def _fresh():
    rt.reset_trace()
    yield
    rt.reset_trace()


class FakeResp:
    def __init__(self, status_code=200, headers=None, payload=None, text=""):
        self.status_code = int(status_code)
        self.headers = dict(headers or {})
        self._payload = payload if payload is not None else {}
        self.text = text

    def json(self):
        return self._payload

    def raise_for_status(self):
        if self.status_code >= 400:
            e = RuntimeError("HTTP %s" % self.status_code)
            e.response = self
            raise e

    def close(self):
        pass


_OK = {"choices": [{"message": {"content": "ok"}}], "usage": {"prompt_tokens": 1, "completion_tokens": 1}}


# ---------------------------------------------------------------- route_trace unit


def test_reset_and_empty_snapshot_shape():
    s = rt.snapshot()
    assert s["attempts"] == []
    assert s["totals"] == {"attempts": 0, "failures": 0, "fallbacks": 0, "total_ms": 0,
                           "models": [], "providers": []}
    assert s["failures"] == 0 and s["fallbacks"] == 0 and s["models"] == [] and s["providers"] == []
    assert rt.summary() == s
    assert rt.should_log(s) is False


def test_record_success_failure_fallback_totals():
    rt.record_attempt("prov-a", "m1", False, status=503, reason="down", latency_ms=12, stage="provider")
    rt.record_attempt("prov-b", "m2", True, status=200, latency_ms=30, fallback_from="prov-a", stage="provider")
    s = rt.summary()
    assert [a["attempt"] for a in s["attempts"]] == [1, 2]
    a1, a2 = s["attempts"]
    assert a1["ok"] is False and a1["status"] == 503 and a1["reason"] == "down" and a1["fallback_from"] is None
    assert a2["ok"] is True and a2["fallback_from"] == "prov-a" and a2["latency_ms"] == 30
    assert s["totals"] == {"attempts": 2, "failures": 1, "fallbacks": 1, "total_ms": 42,
                           "models": ["m1", "m2"], "providers": ["prov-a", "prov-b"]}
    assert rt.should_log(s) is True
    assert rt.last_summary()["totals"]["attempts"] == 2


def test_attempts_capped_but_totals_keep_counting():
    for i in range(35):
        rt.record_attempt("p", "m", i % 2 == 0, status=200, latency_ms=1)
    s = rt.snapshot()
    assert len(s["attempts"]) == 20
    assert s["totals"]["attempts"] == 35
    assert s["attempts"][-1]["attempt"] == 35 and s["attempts"][0]["attempt"] == 16
    assert s["totals"]["total_ms"] == 35
    assert s["failures"] == 17


def test_record_is_bounded_and_never_raises():
    rt.record_attempt("p" * 999, "m" * 999, True, status="abc", reason="r" * 999,
                      latency_ms="nope", stage="weird stage!/x" * 10)
    a = rt.snapshot()["attempts"][0]
    assert len(a["provider"]) <= 120 and len(a["model"]) <= 100 and len(a["reason"]) <= 160
    assert a["status"] is None and a["latency_ms"] == 0
    assert len(a["stage"]) <= 24 and " " not in a["stage"]
    rt.record_attempt(None, None, None, latency_ms=-5)
    assert rt.snapshot()["attempts"][1]["latency_ms"] == 0


def test_provider_sanitized_no_userinfo_query_token():
    rt.record_attempt("https://user:pa55w0rd@api.example.com:8443/v1/chat?api_key=SECRETKEY123&x=1#frag",
                      "m", True)
    rt.record_attempt("label?token=abcdef", "m", True)
    s = rt.snapshot()
    p1 = s["attempts"][0]["provider"]
    assert p1 == "https://api.example.com:8443/v1/chat"
    for bad in ("user", "pa55w0rd", "SECRETKEY123", "api_key", "?", "#"):
        assert bad not in p1
    assert s["attempts"][1]["provider"] == "label"
    blob = json.dumps(s)
    assert "pa55w0rd" not in blob and "SECRETKEY123" not in blob and "abcdef" not in blob


def test_reason_redacts_secrets():
    rt.record_attempt("p", "m", False, reason="bad Bearer abc.def.ghi api_key=sk-SECRET123456 and sk-ABCDEFGH12345")
    r = rt.snapshot()["attempts"][0]["reason"]
    assert "abc.def.ghi" not in r and "SECRET123456" not in r and "ABCDEFGH12345" not in r
    assert "<redacted>" in r


def test_summary_is_a_copy():
    rt.record_attempt("p", "m", True)
    s = rt.summary()
    s["attempts"][0]["provider"] = "mutated"
    s["totals"]["attempts"] = 99
    assert rt.snapshot()["attempts"][0]["provider"] == "p"
    assert rt.snapshot()["totals"]["attempts"] == 1


def test_begin_end_request_nesting_and_publish():
    class Ctx:
        tl_route_trace = None

    class H:
        _LLM_CTX = Ctx()
        logs = []

        def log(self, m, *a):
            self.logs.append(m)

    h = H()
    assert rt.begin_request() == 1
    rt.record_attempt("p1", "m", False, status=500, reason="boom")
    assert rt.begin_request() == 2          # nested: no reset
    rt.record_attempt("p2", "m", True, fallback_from="p1")
    inner = rt.end_request(h)
    assert inner["totals"]["attempts"] == 2 and h.logs == []   # inner does not log
    outer = rt.end_request(h)
    assert outer["totals"]["attempts"] == 2
    assert h._LLM_CTX.tl_route_trace["totals"]["fallbacks"] == 1
    assert len(h.logs) == 1 and h.logs[0].startswith("LLM_ROUTE_TRACE_V1 attempts=2 failures=1")
    assert "p1/m[http500]" in h.logs[0]
    # next outermost request starts clean
    assert rt.begin_request() == 1
    assert rt.snapshot()["totals"]["attempts"] == 0
    rt.end_request(h)


def test_format_log_single_line_and_clean_single_ok_attempt_not_logged():
    rt.record_attempt("p", "m", True, status=200)
    assert rt.should_log() is False
    line = rt.format_log()
    assert "\n" not in line and line.startswith("LLM_ROUTE_TRACE_V1 attempts=1 failures=0")


# ---------------------------------------------------------------- sync core integration


def _setup(monkeypatch, providers):
    monkeypatch.setenv("GAMA_EXACT_CACHE", "0")
    monkeypatch.delenv("GAMA_LLM_HARD_DEADLINE", raising=False)
    monkeypatch.setattr(g, "_provider_list", lambda kind: list(providers) if kind == "llm" else [])
    monkeypatch.setattr(g, "_effective_providers", lambda provs: provs)
    monkeypatch.setattr(g, "_resolve_provider_key", lambda k: "test-key-123456789")
    monkeypatch.setattr(g, "_provider_name_or_base_is_local", lambda *a, **k: False)
    monkeypatch.setattr(g, "_free_model_id", lambda m: None)
    monkeypatch.setattr(g, "_model_override_get", lambda: None)
    monkeypatch.setattr(g, "_external_profile", lambda: False)
    monkeypatch.setattr(g, "_profile_full", lambda: False)
    monkeypatch.setattr(g, "_usage_add", lambda *a, **k: None)
    monkeypatch.setattr(g, "_cost_track", lambda *a, **k: None)
    monkeypatch.setattr(g, "PROVIDERS", list(providers))
    monkeypatch.setattr(g, "PROV_ALLOWED", tuple())
    monkeypatch.setattr(g, "PROV_FAST", tuple())
    g.DEAD_UNTIL.clear()


MSG = [{"role": "user", "content": "hi"}]


def test_sync_success_records_single_attempt(monkeypatch):
    prov = {"name": "testp", "base": "https://prov.example/v1?key=SECRET99", "model": "m1", "key": "env:KEY"}
    _setup(monkeypatch, [prov])
    monkeypatch.setattr(g, "_llm_post", lambda url, body, headers, timeout: FakeResp(200, {}, _OK))
    r = g._llm_chat_core(MSG, timeout=30)
    assert r.get("ok") is True
    s = rt.last_summary()
    assert s["totals"]["attempts"] == 1 and s["totals"]["failures"] == 0
    a = s["attempts"][0]
    assert a["ok"] is True and a["status"] == 200 and a["model"] == "m1" and a["stage"] == "provider"
    assert "SECRET99" not in json.dumps(s) and "test-key" not in json.dumps(s)
    g.DEAD_UNTIL.clear()


def test_sync_retry_429_then_success_records_both(monkeypatch):
    prov = {"name": "testp", "base": "https://prov.example", "model": "m1", "key": "env:KEY"}
    _setup(monkeypatch, [prov])
    monkeypatch.setenv("GAMA_PROV_RETRIES", "1")
    calls = {"n": 0}
    sleeps = []

    def post(url, body, headers, timeout):
        calls["n"] += 1
        if calls["n"] == 1:
            return FakeResp(429, {"Retry-After": "1"}, {"error": {"message": "rate"}}, text="rate limited")
        return FakeResp(200, {}, _OK)

    monkeypatch.setattr(g, "_llm_post", post)
    monkeypatch.setattr(g.time, "sleep", lambda s: sleeps.append(s))
    r = g._llm_chat_core(MSG, timeout=30)
    assert r.get("ok") is True and calls["n"] == 2
    s = rt.last_summary()
    assert [(a["ok"], a["status"], a["stage"]) for a in s["attempts"]] == [
        (False, 429, "provider"), (True, 200, "retry")]
    assert s["attempts"][0]["reason"].startswith("HTTP 429")
    assert s["totals"]["failures"] == 1
    # jitter/backoff bounded: base 1.0 * (1 + 0.25*frac) <= 1.25 and never above deadline
    assert len(sleeps) == 1 and 0.9 <= sleeps[0] <= 1.3
    g.DEAD_UNTIL.clear()


def test_sync_retry_jitter_disabled_is_exact(monkeypatch):
    prov = {"name": "testp", "base": "https://prov.example", "model": "m1", "key": "env:KEY"}
    _setup(monkeypatch, [prov])
    monkeypatch.setenv("GAMA_PROV_RETRIES", "1")
    monkeypatch.setenv("GAMA_LLM_RETRY_JITTER", "0")
    calls = {"n": 0}
    sleeps = []

    def post(url, body, headers, timeout):
        calls["n"] += 1
        if calls["n"] == 1:
            return FakeResp(503, {"Retry-After": "2"}, {})
        return FakeResp(200, {}, _OK)

    monkeypatch.setattr(g, "_llm_post", post)
    monkeypatch.setattr(g.time, "sleep", lambda s: sleeps.append(s))
    assert g._llm_chat_core(MSG, timeout=30).get("ok") is True
    assert sleeps == [2.0]
    g.DEAD_UNTIL.clear()


def test_sync_retries_capped_and_attempt_log_bounded(monkeypatch):
    prov = {"name": "testp", "base": "https://prov.example", "model": "m1", "key": "env:KEY"}
    _setup(monkeypatch, [prov])
    monkeypatch.setenv("GAMA_PROV_RETRIES", "99")      # clamped to 3
    monkeypatch.setenv("GAMA_LLM_RETRY_SLEEP", "0")
    calls = {"n": 0}

    def post(url, body, headers, timeout):
        calls["n"] += 1
        return FakeResp(503, {"Retry-After": "0"}, {}, text="down")

    monkeypatch.setattr(g, "_llm_post", post)
    r = g._llm_chat_core(MSG, timeout=30)
    assert r.get("ok") is False
    assert 2 <= calls["n"] <= 4
    s = rt.last_summary()
    assert s["totals"]["attempts"] == calls["n"] and len(s["attempts"]) <= 20
    assert s["totals"]["failures"] == calls["n"]
    g.DEAD_UNTIL.clear()


def test_sync_fallback_to_second_provider_records_fallback_from(monkeypatch):
    p1 = {"name": "first", "base": "https://one.example", "model": "m1", "key": "env:K1"}
    p2 = {"name": "second", "base": "https://two.example", "model": "m2", "key": "env:K2"}
    _setup(monkeypatch, [p1, p2])
    monkeypatch.setenv("GAMA_PROV_RETRIES", "0")

    def post(url, body, headers, timeout):
        if "one.example" in url:
            return FakeResp(400, {}, {"error": {"message": "bad"}}, text="bad")
        return FakeResp(200, {}, _OK)

    monkeypatch.setattr(g, "_llm_post", post)
    monkeypatch.setattr(g.time, "sleep", lambda s: None)
    r = g._llm_chat_core(MSG, timeout=30)
    assert r.get("ok") is True
    s = rt.last_summary()
    assert s["totals"]["attempts"] == 2 and s["totals"]["failures"] == 1 and s["totals"]["fallbacks"] == 1
    assert s["attempts"][0]["ok"] is False and s["attempts"][0]["status"] == 400
    assert s["attempts"][1]["ok"] is True and s["attempts"][1]["fallback_from"] == s["attempts"][0]["provider"]
    assert "test-key" not in json.dumps(s)
    g.DEAD_UNTIL.clear()


def test_sync_post_exception_recorded_as_failure(monkeypatch):
    prov = {"name": "testp", "base": "https://prov.example", "model": "m1", "key": "env:KEY"}
    _setup(monkeypatch, [prov])

    def post(url, body, headers, timeout):
        raise TimeoutError("read timed out token=abc123secret")

    monkeypatch.setattr(g, "_llm_post", post)
    monkeypatch.setattr(g.time, "sleep", lambda s: None)
    r = g._llm_chat_core(MSG, timeout=30)
    assert r.get("ok") is False
    s = rt.last_summary()
    assert s["totals"]["attempts"] >= 1 and s["totals"]["failures"] == s["totals"]["attempts"]
    assert "abc123secret" not in json.dumps(s)
    g.DEAD_UNTIL.clear()


def test_hard_deadline_env_caps_post_timeout_and_retry_sleep(monkeypatch):
    prov = {"name": "testp", "base": "https://prov.example", "model": "m1", "key": "env:KEY"}
    _setup(monkeypatch, [prov])
    monkeypatch.setenv("GAMA_PROV_RETRIES", "3")
    monkeypatch.setenv("GAMA_LLM_HARD_DEADLINE", "3")
    monkeypatch.setenv("GAMA_LLM_RETRY_JITTER", "0")
    sleeps, timeouts = [], []

    def post(url, body, headers, timeout):
        timeouts.append(timeout)
        return FakeResp(503, {"Retry-After": "60"}, {}, text="down")

    monkeypatch.setattr(g, "_llm_post", post)
    monkeypatch.setattr(g.time, "sleep", lambda s: sleeps.append(s))
    r = g._llm_chat_core(MSG, timeout=120)
    assert r.get("ok") is False
    assert timeouts and all(t <= 3.01 for t in timeouts)
    assert all(s <= 3.0 for s in sleeps)
    assert len(timeouts) <= 4
    g.DEAD_UNTIL.clear()


def test_wrapper_resets_trace_per_request(monkeypatch):
    prov = {"name": "testp", "base": "https://prov.example", "model": "m1", "key": "env:KEY"}
    _setup(monkeypatch, [prov])
    monkeypatch.setattr(g, "_llm_post", lambda url, body, headers, timeout: FakeResp(200, {}, _OK))
    g._llm_chat_core(MSG, timeout=30)
    g._llm_chat_core(MSG, timeout=30)
    assert rt.last_summary()["totals"]["attempts"] == 1
    g.DEAD_UNTIL.clear()


# ---------------------------------------------------------------- price estimate (PRICE_UNKNOWN_MODEL_V1)

import collections as _collections
import os as _os
import threading as _threading
import time as _time
import types as _types
import urllib.request as _urlreq
from http.server import ThreadingHTTPServer as _TServer
from pathlib import Path as _Path

from gama_core.storage import budget as _bud
import gama_usage_add as _ua

_ROOT = _Path(g.__file__).resolve().parent


def _src(rel):
    return (_ROOT / rel).read_text(encoding="utf-8")


def test_price_is_estimated_unknown_vs_explicit(monkeypatch):
    monkeypatch.setattr(_bud, "_PRICE_WARNED", set())
    monkeypatch.setattr(_bud, "_g", lambda name, default=None: default)
    monkeypatch.setattr(_bud, "_BUDGET_DEFAULT", {"in_per_1m": 1.0, "out_per_1m": 2.0})
    assert _bud.price_is_estimated("totally-unknown-model-xyz") is True
    assert _bud._price_for("totally-unknown-model-xyz") == (1.0, 2.0, "default")
    monkeypatch.setattr(_bud, "_price_for", lambda model=None: (1.0, 2.0, "table"))
    assert _bud.price_is_estimated("priced") is False

    def boom(model=None):
        raise RuntimeError("x")
    monkeypatch.setattr(_bud, "_price_for", boom)
    assert _bud.price_is_estimated("m") is True


def test_warn_unknown_price_once_per_model_and_bad_log_safe(monkeypatch):
    logs = []

    def fake_log(m, lvl="info"):
        logs.append((m, lvl))

    monkeypatch.setattr(_bud, "_PRICE_WARNED", set())
    monkeypatch.setattr(_bud, "_g", lambda name, default=None: fake_log if name == "log" else default)
    _bud._warn_unknown_price("Model-A", 1.0, 2.0)
    _bud._warn_unknown_price("model-a", 1.0, 2.0)
    _bud._warn_unknown_price("model-b", 1.0, 2.0)
    _bud._warn_unknown_price("", 1.0, 2.0)
    assert len(logs) == 2
    assert logs[0][1] == "warn" and "PRICE_UNKNOWN_MODEL_V1" in logs[0][0] and "Model-A" in logs[0][0]

    def bad_log(*a, **k):
        raise RuntimeError("log broken")
    monkeypatch.setattr(_bud, "_g", lambda name, default=None: bad_log if name == "log" else default)
    _bud._warn_unknown_price("model-c", 1.0, 2.0)  # must not raise


# ---------------------------------------------------------------- usage_add price_estimated


def _ua_ns(tmp_path, src):
    ledger = []
    return _types.SimpleNamespace(
        _REQ_USAGE={}, _REQ_USAGE_LOCK=_threading.Lock(), _REQ_USAGE_ORDER=_collections.deque(),
        _USAGE={"prompt": 0, "completion": 0, "calls": 0, "cache_hit": 0, "cache_miss": 0,
                "cache_hit_tokens": 0},
        _USAGE_LOCK=_threading.Lock(), _budget_account=lambda *a: None,
        _cost_usd_for=lambda m, p, c: (0.1, src), _data_root=lambda: str(tmp_path),
        _llm_ctx_get=lambda k, d=None: d, _model_actual_set=lambda m: None,
        _model_canon=lambda m: m, _token_ledger_record=lambda **k: ledger.append(k),
        json=json, os=_os, time=_time, ledger=ledger)


def _usage_lines(tmp_path):
    p = tmp_path / "out" / "usage.jsonl"
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines()]


def test_usage_add_default_price_flags_estimated(tmp_path):
    ns = _ua_ns(tmp_path, "default")
    _ua.usage_add(ns, {"model": "mystery", "usage": {"prompt_tokens": 5, "completion_tokens": 2}})
    (rec,) = _usage_lines(tmp_path)
    assert rec["price_estimated"] is True
    assert ns.ledger and ns.ledger[-1].get("price_estimated") is True


def test_usage_add_known_price_keeps_legacy_shape(tmp_path):
    ns = _ua_ns(tmp_path, "test")
    _ua.usage_add(ns, {"model": "m", "usage": {"prompt_tokens": 5, "completion_tokens": 2}})
    (rec,) = _usage_lines(tmp_path)
    assert "price_estimated" not in rec
    assert ns.ledger and "price_estimated" not in ns.ledger[-1]


def test_usage_add_strict_ledger_typeerror_still_records(tmp_path):
    ns = _ua_ns(tmp_path, "default")

    def strict(model=None, prompt_tokens=0, completion_tokens=0, **k):
        if k.get("price_estimated") or "cache_key" in k:
            raise TypeError("unexpected kwarg")

    ns._token_ledger_record = strict
    _ua.usage_add(ns, {"model": "m", "usage": {"prompt_tokens": 3, "completion_tokens": 1}})
    (rec,) = _usage_lines(tmp_path)
    assert rec["price_estimated"] is True


# ---------------------------------------------------------------- /metrics/summary route_trace


@pytest.fixture
def _server(monkeypatch):
    monkeypatch.setitem(g.CONFIG, "token", "tok")
    monkeypatch.setattr(g, "_external_profile", lambda: False)
    srv = _TServer(("127.0.0.1", 0), g.HarnessHandler)
    th = _threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    try:
        yield srv.server_address[1]
    finally:
        srv.shutdown()
        srv.server_close()
        th.join(timeout=3)


def _get(port, path):
    req = _urlreq.Request("http://127.0.0.1:%d%s" % (port, path), headers={"X-Token": "tok"})
    with _urlreq.urlopen(req, timeout=10) as r:
        return json.loads(r.read().decode("utf-8"))


def test_metrics_summary_has_additive_route_trace(_server):
    rt.record_attempt("prov-a", "m1", False, status=503, reason="down", latency_ms=5)
    rt.record_attempt("prov-b", "m2", True, status=200, latency_ms=7, fallback_from="prov-a")
    d = _get(_server, "/metrics/summary")
    assert d["ok"] is True and "count" in d and "cache" in d
    assert d["route_trace"]["totals"]["attempts"] == 2
    assert d["route_trace"]["fallbacks"] == 1


def test_metrics_summary_prefers_harness_route_trace_snapshot(_server, monkeypatch):
    monkeypatch.setattr(g, "route_trace_snapshot", lambda: {"totals": {"attempts": 99}}, raising=False)
    d = _get(_server, "/metrics/summary")
    assert d["route_trace"] == {"totals": {"attempts": 99}}


def test_metrics_summary_route_trace_failure_is_swallowed(_server, monkeypatch):
    def boom():
        raise RuntimeError("x")
    monkeypatch.setattr(g, "route_trace_snapshot", boom, raising=False)
    d = _get(_server, "/metrics/summary")
    assert d["ok"] is True and "route_trace" not in d and "count" in d


# ---------------------------------------------------------------- stream / models_stream wiring


def test_stream_core_route_trace_wiring():
    s = _src("gama_core/llm/llm_chat_stream_core.py")
    assert "from gama_core.llm import route_trace as _route_trace" in s
    assert s.count("_route_trace.record_attempt(") >= 3
    assert "_route_trace.begin_request()" in s
    assert "_route_trace.end_request(harness)" in s
    assert s.index("_route_trace.begin_request()") < s.index("_route_trace.end_request(harness)")
    assert "min(_dl2_base, _rt_hard_cap)" in s


def test_models_stream_route_trace_wiring():
    s = _src("gama_core/llm/models_stream.py")
    assert s.count("_route_trace.record_attempt(") >= 2
    assert "_route_trace.begin_request()" in s and "_route_trace.end_request(harness)" in s
    assert s.count("_route_trace.mark_last_failure(") >= 3
    for tag in ("stream error:", "stream read:", "empty stream"):
        assert tag in s


def test_mark_last_failure_flips_ok_attempt_once():
    rt.record_attempt("p", "m", True, status=200, latency_ms=3)
    rt.mark_last_failure("empty stream")
    s = rt.summary()
    assert s["attempts"][-1]["ok"] is False and s["attempts"][-1]["reason"] == "empty stream"
    assert s["failures"] == 1
    rt.mark_last_failure("again")
    assert rt.summary()["failures"] == 1
    rt.reset_trace()
    rt.mark_last_failure("none")
    assert rt.summary()["attempts"] == []
