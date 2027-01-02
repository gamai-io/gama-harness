"""Batch 171 (B): offline tests for provider-agnostic cache telemetry.
No network, no real providers; fake harness objects + tmp_path only."""
import json
import os
import sqlite3
import threading
import time
import types
from collections import deque
from functools import partial

import pytest

from gama_core.llm.cache_telemetry import normalize_usage, optional_cache_fields
from gama_core.llm import token_ledger as tl
from gama_core.storage import usage_add as ua_mod
from gama_core.storage import usage_file_agg as ufa_mod
from gama_core.text import prompt_cache_apply as pca_mod


# ------------------------------------------------------------------ normalize_usage
def test_normalize_empty_and_bad_inputs():
    for bad in (None, {}, [], "x", 5, object()):
        n = normalize_usage(bad)
        assert n["prompt_tokens"] == 0 and n["cache_read_tokens"] == 0
        assert n["cache_creation_tokens"] == 0 and n["cache_hit_pct"] == 0.0
        assert optional_cache_fields(bad) == {}


def test_normalize_deepseek():
    n = normalize_usage({"prompt_tokens": 100, "completion_tokens": 10,
                         "prompt_cache_hit_tokens": 80, "prompt_cache_miss_tokens": 20})
    assert n["cache_hit_tokens"] == 80 and n["cache_read_tokens"] == 80
    assert n["prompt_cache_miss_tokens"] == 20
    assert n["cache_hit_pct"] == 80.0
    assert n["prompt_tokens"] == 100 and n["completion_tokens"] == 10


def test_normalize_openai_variants():
    a = normalize_usage({"prompt_tokens": 200, "prompt_tokens_details": {"cached_tokens": 50}})
    assert a["cache_hit_tokens"] == 50 and a["cached_tokens"] == 50
    assert a["cache_hit_pct"] == 25.0 and a["prompt_cache_miss_tokens"] == 150
    b = normalize_usage({"prompt_tokens": 200, "cached_tokens": 40})
    assert b["cache_hit_tokens"] == 40 and b["cache_hit_pct"] == 20.0


def test_normalize_anthropic():
    n = normalize_usage({"input_tokens": 10, "output_tokens": 5,
                         "cache_read_input_tokens": 90, "cache_creation_input_tokens": 30})
    assert n["cache_read_tokens"] == 90 and n["cache_creation_tokens"] == 30
    assert n["prompt_tokens"] == 130 and n["completion_tokens"] == 5
    assert n["cache_hit_pct"] == round(100 * 90 / 130, 2)


def test_normalize_gemini():
    n = normalize_usage({"promptTokenCount": 100, "candidatesTokenCount": 7,
                         "cachedContentTokenCount": 60})
    assert n["prompt_tokens"] == 100 and n["completion_tokens"] == 7
    assert n["cache_hit_tokens"] == 60 and n["cache_hit_pct"] == 60.0


def test_normalize_clamps_and_sanitizes():
    n = normalize_usage({"prompt_tokens": 100, "prompt_cache_hit_tokens": 500})
    assert n["cache_hit_tokens"] == 100 and n["cache_hit_pct"] == 100.0
    n = normalize_usage({"prompt_tokens": 100, "prompt_cache_hit_tokens": -5})
    assert n["cache_hit_tokens"] == 0 and n["cache_hit_pct"] == 0.0
    n = normalize_usage({"prompt_tokens": "abc", "prompt_cache_hit_tokens": True,
                         "completion_tokens": float("nan"), "cached_tokens": float("inf")})
    assert n["prompt_tokens"] == 0 and n["cache_hit_tokens"] == 0 and n["completion_tokens"] == 0
    n = normalize_usage({"prompt_tokens": "100", "prompt_cache_hit_tokens": "25"})
    assert n["cache_hit_tokens"] == 25 and n["cache_hit_pct"] == 25.0


def test_normalize_zero_prompt_no_division():
    n = normalize_usage({"prompt_cache_hit_tokens": 10})
    assert n["cache_hit_pct"] == 0.0


def test_optional_cache_fields_only_when_present():
    assert optional_cache_fields({"prompt_tokens": 10, "completion_tokens": 2}) == {}
    f = optional_cache_fields({"prompt_tokens": 100, "prompt_cache_hit_tokens": 50})
    assert f == {"cache_read_tokens": 50, "cache_hit_pct": 50.0}
    f = optional_cache_fields({"input_tokens": 5, "cache_creation_input_tokens": 20})
    assert f["cache_creation_tokens"] == 20 and "cache_read_tokens" not in f
    json.dumps(f)


# ------------------------------------------------------------------ fake harness for usage_add
def _make_usage_harness(tmp_path, ctx=None, ledger=None):
    ctx = dict(ctx or {})
    h = types.SimpleNamespace()
    h._REQ_USAGE = {}
    h._REQ_USAGE_LOCK = threading.Lock()
    h._REQ_USAGE_ORDER = deque()
    h._USAGE = {"prompt": 0, "completion": 0, "calls": 0, "cache_hit": 0, "cache_miss": 0,
                "cache_hit_tokens": 0, "cost_usd": 0.0}
    h._USAGE_LOCK = threading.Lock()
    h._budget_account = lambda *a, **k: None
    h._cost_usd_for = lambda m, p, c: (0.001 * (p + c) / 1000.0, "test")
    h._data_root = lambda: str(tmp_path)
    h._llm_ctx_get = lambda k, d=None: ctx.get(k, d)
    h._model_actual_set = lambda m: None
    h._model_canon = lambda m: m
    h.ledger_calls = ledger if ledger is not None else []
    h._token_ledger_record = lambda **kw: h.ledger_calls.append(kw)
    h.json = json
    h.os = os
    h.time = time
    return h


def _read_jsonl(tmp_path):
    p = tmp_path / "out" / "usage.jsonl"
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()]


LEGACY_KEYS = {"ts", "request_id", "sid", "model", "prompt_tokens", "completion_tokens",
               "cache_hit_tokens", "cost_usd", "source", "price_src", "cached_tokens",
               "prompt_cache_miss_tokens"}


def test_usage_add_no_cache_keeps_legacy_record(tmp_path):
    h = _make_usage_harness(tmp_path)
    ua_mod.usage_add(h, {"model": "m1", "usage": {"prompt_tokens": 100, "completion_tokens": 10}})
    rec = _read_jsonl(tmp_path)[0]
    assert set(rec) == LEGACY_KEYS
    assert rec["cache_hit_tokens"] == 0
    assert h._USAGE["prompt"] == 100 and h._USAGE["calls"] == 1


def test_usage_add_deepseek_record_has_optional_fields(tmp_path):
    h = _make_usage_harness(tmp_path)
    ua_mod.usage_add(h, {"model": "m1", "usage": {
        "prompt_tokens": 100, "completion_tokens": 10,
        "prompt_cache_hit_tokens": 60, "prompt_cache_miss_tokens": 40}})
    rec = _read_jsonl(tmp_path)[0]
    assert LEGACY_KEYS <= set(rec)
    assert rec["cache_hit_tokens"] == 60 and rec["cache_read_tokens"] == 60
    assert rec["cache_hit_pct"] == 60.0
    assert "cache_creation_tokens" not in rec
    assert h._USAGE["cache_hit"] == 60 and h._USAGE["cache_miss"] == 40


def test_usage_add_anthropic_creation(tmp_path):
    h = _make_usage_harness(tmp_path)
    ua_mod.usage_add(h, {"model": "claude-x", "usage": {
        "prompt_tokens": 100, "completion_tokens": 5,
        "cache_read_input_tokens": 20, "cache_creation_input_tokens": 30}})
    rec = _read_jsonl(tmp_path)[0]
    assert rec["cache_creation_tokens"] == 30 and rec["cache_read_tokens"] == 20
    assert h._USAGE["cache_create_tokens"] == 30


def test_usage_add_ledger_kwargs_and_cache_key(tmp_path):
    h = _make_usage_harness(tmp_path, ctx={"tl_cache_key": "abc123"})
    ua_mod.usage_add(h, {"model": "m1", "usage": {
        "prompt_tokens": 100, "completion_tokens": 1, "prompt_cache_hit_tokens": 10,
        "cache_creation_input_tokens": 7}})
    kw = h.ledger_calls[0]
    assert kw["cache_hit_tokens"] == 10 and kw["cache_hit"] == 1
    assert kw.get("cache_creation_tokens") == 7
    assert kw.get("cache_read_tokens") == 10
    assert kw.get("cache_key") == "abc123"


def test_usage_add_old_style_ledger_still_works(tmp_path):
    """A ledger recorder without the new kwargs (TypeError) falls back to legacy call."""
    calls = []

    def old(sid=None, engine="", tier="", route="", tools_sent=0, schema_bytes=0,
            prompt_tokens=0, completion_tokens=0, model="", shortcircuit=0, cache_hit=0,
            cache_hit_tokens=0, phase=""):
        calls.append(cache_hit_tokens)

    h = _make_usage_harness(tmp_path)
    h._token_ledger_record = old
    ua_mod.usage_add(h, {"model": "m1", "usage": {"prompt_tokens": 50, "prompt_cache_hit_tokens": 5}})
    assert calls == [5]


def test_usage_add_never_raises_on_garbage(tmp_path):
    h = _make_usage_harness(tmp_path)
    ua_mod.usage_add(h, None)
    ua_mod.usage_add(h, {"usage": "nope"})
    ua_mod.usage_add(h, {"model": "m", "usage": {"prompt_tokens": "x"}})


# ------------------------------------------------------------------ token_ledger
def _make_ledger_harness(tmp_path):
    h = types.SimpleNamespace()
    h.os = os
    h.time = time
    h.json = json
    h._TL_LOCK = threading.Lock()
    h._TL_MEM_LOCK = threading.Lock()
    h._TL_MEM = {"rows": 0, "prompt": 0, "completion": 0, "saved": 0,
                 "schema_tokens": 0, "shortcircuits": 0, "cache_hits": 0}
    h._TL_STATS_CACHE = {"ts": 0.0, "val": None}
    h._TL_CONN = {"val": None, "ok": False, "tried": False}
    h._TL_DB_PATH = {"val": str(tmp_path / "ledger.db")}
    h._TL_BASELINE = {"ts": 0.0, "val": None}
    h._tl_baseline_schema_tokens = lambda: 1000
    h._tl_timeout = partial(tl.tl_timeout, h)
    h._tl_db_path = partial(tl.tl_db_path, h)
    h._tl_conn = partial(tl.tl_conn, h)
    h._call_with_timeout = lambda fn, t, default=None: fn()
    h._subagent_spend_snapshot = lambda: {"calls": 0, "tokens": 0, "cost_usd": 0.0}
    h._token_ledger_stats = partial(tl.token_ledger_stats, h)
    return h


STATS_KEYS = {"rows", "prompt_tokens", "completion_tokens", "saved_tokens", "cache_hit_tokens",
              "schema_tokens_avg", "shortcircuits", "cache_hits"}


def test_ledger_migrates_old_schema(tmp_path):
    db = tmp_path / "ledger.db"
    c = sqlite3.connect(str(db))
    c.execute("CREATE TABLE token_ledger ("
              " id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, sid TEXT, engine TEXT,"
              " tier TEXT, route TEXT, tools_sent INTEGER, schema_bytes INTEGER,"
              " schema_tokens_est INTEGER, baseline_schema_tokens INTEGER,"
              " prompt_tokens INTEGER, completion_tokens INTEGER, cache_hit_tokens INTEGER DEFAULT 0,"
              " phase TEXT, model TEXT, shortcircuit INTEGER, cache_hit INTEGER, saved_tokens INTEGER)")
    c.execute("INSERT INTO token_ledger (ts,sid,prompt_tokens,completion_tokens,cache_hit_tokens)"
              " VALUES (1,'old',10,2,3)")
    c.commit()
    c.close()
    h = _make_ledger_harness(tmp_path)
    row = tl.token_ledger_record(h, sid="s", prompt_tokens=100, completion_tokens=5,
                                 cache_hit=1, cache_hit_tokens=40,
                                 cache_creation_tokens=9, cache_read_tokens=40, cache_key="k1")
    assert row["cache_creation_tokens"] == 9 and row["cache_key"] == "k1"
    cc = h._TL_CONN["val"]
    cols = {r[1] for r in cc.execute("PRAGMA table_info(token_ledger)").fetchall()}
    assert {"cache_creation_tokens", "cache_read_tokens", "cache_key"} <= cols
    got = cc.execute("SELECT cache_creation_tokens,cache_read_tokens,cache_key FROM token_ledger"
                     " WHERE sid='s'").fetchone()
    assert got == (9, 40, "k1")
    assert cc.execute("SELECT COUNT(*) FROM token_ledger").fetchone()[0] == 2


def test_ledger_record_defaults_backward_compat(tmp_path):
    h = _make_ledger_harness(tmp_path)
    row = tl.token_ledger_record(h, sid="s", prompt_tokens=10, completion_tokens=1)
    assert row["cache_creation_tokens"] == 0 and row["cache_read_tokens"] == 0
    assert row["cache_key"] == ""
    assert row["prompt_tokens"] == 10


def test_ledger_stats_exact_shape_unchanged(tmp_path):
    h = _make_ledger_harness(tmp_path)
    tl.token_ledger_record(h, sid="s", prompt_tokens=100, completion_tokens=5,
                           cache_hit=1, cache_hit_tokens=40,
                           cache_creation_tokens=9, cache_read_tokens=40)
    st = tl.token_ledger_stats(h)
    assert set(st) == STATS_KEYS
    assert st["cache_hit_tokens"] == 40 and st["rows"] == 1


def test_ledger_stats_memory_fallback_shape(tmp_path):
    h = _make_ledger_harness(tmp_path)
    h._TL_DB_PATH["val"] = str(tmp_path / "missing" / "nodb.db")
    h._TL_CONN.update({"tried": True, "ok": False, "val": None})
    tl.token_ledger_record(h, sid="s", prompt_tokens=10, completion_tokens=1, cache_read_tokens=4)
    st = tl.token_ledger_stats(h)
    assert {"rows", "prompt_tokens", "completion_tokens", "saved_tokens", "schema_tokens_avg",
            "shortcircuits", "cache_hits"} <= set(st)
    assert st["rows"] == 1
    tot = tl.token_ledger_cache_totals(h)
    assert tot["cache_read_tokens"] == 4


def test_ledger_cache_totals_and_metrics_keys(tmp_path):
    h = _make_ledger_harness(tmp_path)
    tl.token_ledger_record(h, sid="a", prompt_tokens=100, cache_hit_tokens=50,
                           cache_read_tokens=50, cache_creation_tokens=10)
    tl.token_ledger_record(h, sid="b", prompt_tokens=100, cache_hit_tokens=0,
                           cache_read_tokens=0, cache_creation_tokens=5)
    h._TL_STATS_CACHE["ts"] = 0.0
    tot = tl.token_ledger_cache_totals(h)
    assert tot["cache_read_tokens"] == 50 and tot["cache_creation_tokens"] == 15
    h._TL_STATS_CACHE["ts"] = 0.0
    m = tl.token_metrics_values(h)
    for k in ("gama_tokens_saved_total", "gama_cache_hit_tokens_total", "gama_cache_hit_rate"):
        assert k in m
    assert m["gama_cache_read_tokens_total"] == 50
    assert m["gama_cache_creation_tokens_total"] == 15
    assert m["gama_prompt_cache_hit_pct"] == 25.0


def test_ledger_metrics_empty_db_zeros(tmp_path):
    h = _make_ledger_harness(tmp_path)
    m = tl.token_metrics_values(h)
    assert m["gama_cache_read_tokens_total"] == 0
    assert m["gama_cache_creation_tokens_total"] == 0
    assert m["gama_prompt_cache_hit_pct"] == 0.0


# ------------------------------------------------------------------ prompt_cache_apply
def _pca_harness(local=False):
    ctx = types.SimpleNamespace()
    h = types.SimpleNamespace(os=os, _provider_name_or_base_is_local=lambda *a: local, _LLM_CTX=ctx)
    return h, ctx


@pytest.fixture
def pca_env(monkeypatch):
    for k in ("GAMA_PROMPT_CACHE", "GAMA_PROMPT_CACHE_HOSTS", "GAMA_PROMPT_CACHE_KEY",
              "GAMA_ANTHROPIC_CACHE_CONTROL"):
        monkeypatch.delenv(k, raising=False)
    fake = types.ModuleType("gama_compaction")
    fake.prompt_cache_key = lambda model=None, messages=None, tools=None: "key-" + str(model)
    monkeypatch.setitem(__import__("sys").modules, "gama_compaction", fake)


def test_pca_sets_key_and_ctx_for_allowlisted_host(pca_env):
    h, ctx = _pca_harness()
    body = {"model": "m", "messages": [{"role": "user", "content": "hi"}]}
    out = pca_mod.prompt_cache_apply(h, dict(body), "https://api.openai.com/v1", "m")
    assert out["prompt_cache_key"] == "key-m"
    assert ctx.tl_cache_key == "key-m"
    assert {k: v for k, v in out.items() if k != "prompt_cache_key"} == body


def test_pca_no_key_for_unlisted_host(pca_env):
    h, ctx = _pca_harness()
    body = {"model": "m", "messages": []}
    out = pca_mod.prompt_cache_apply(h, dict(body), "https://evil.example.com/v1", "m")
    assert out == body
    assert not hasattr(ctx, "tl_cache_key")


def test_pca_local_and_disabled_untouched(pca_env, monkeypatch):
    h, ctx = _pca_harness()
    body = {"model": "m"}
    assert pca_mod.prompt_cache_apply(h, dict(body), "http://127.0.0.1:8000/v1", "m") == body
    hl, _ = _pca_harness(local=True)
    assert pca_mod.prompt_cache_apply(hl, dict(body), "https://api.openai.com/v1", "m") == body
    monkeypatch.setenv("GAMA_PROMPT_CACHE", "0")
    assert pca_mod.prompt_cache_apply(h, dict(body), "https://api.openai.com/v1", "m") == body
    assert not hasattr(ctx, "tl_cache_key")


def test_pca_extra_host_via_env_and_non_dict(pca_env, monkeypatch):
    h, ctx = _pca_harness()
    monkeypatch.setenv("GAMA_PROMPT_CACHE_HOSTS", "llm.corp.example")
    out = pca_mod.prompt_cache_apply(h, {"model": "m"}, "https://llm.corp.example/v1", "m")
    assert out["prompt_cache_key"] == "key-m"
    assert pca_mod.prompt_cache_apply(h, "notadict", "https://api.openai.com", "m") == "notadict"


# ------------------------------------------------------------------ cache_prefix_reorder
def test_cache_prefix_reorder_safe():
    from gama_core.parsers.cache_prefix_reorder import cache_prefix_reorder
    msgs = [{"role": "system", "content": "S0"},
            {"role": "user", "content": "u1"},
            {"role": "assistant", "content": "a1"},
            {"role": "system", "content": "dyn"},
            {"role": "user", "content": "u2"}]
    out = cache_prefix_reorder(None, list(msgs))
    assert [m["content"] for m in out] == ["S0", "u1", "a1", "dyn", "u2"]
    msgs2 = [{"role": "system", "content": "S0"}, {"role": "system", "content": "dyn"},
             {"role": "user", "content": "u1"}, {"role": "assistant", "content": "a1"},
             {"role": "user", "content": "u2"}]
    out2 = cache_prefix_reorder(None, list(msgs2))
    assert [m["content"] for m in out2] == ["S0", "u1", "a1", "dyn", "u2"]
    assert sorted(m["content"] for m in out2) == sorted(m["content"] for m in msgs2)
    short = [{"role": "user", "content": "x"}]
    assert cache_prefix_reorder(None, short) is short
    assert cache_prefix_reorder(None, "junk") == "junk"


# ------------------------------------------------------------------ usage_file_agg
def _agg_harness(tmp_path):
    return types.SimpleNamespace(
        _USAGE_FILE={"off": 0, "size": 0, "ino": 0, "by_model": {}, "by_sid": {}, "by_day": {},
                     "cost_usd": 0.0, "lines": 0, "prompt_tokens": 0, "completion_tokens": 0,
                     "cache_hit_tokens": 0},
        _USAGE_FILE_LOCK=threading.Lock(), _data_root=lambda: str(tmp_path),
        _model_canon=lambda m: m, json=json, os=os, time=time)


def _write_usage(tmp_path, recs):
    d = tmp_path / "out"
    d.mkdir(exist_ok=True)
    with open(d / "usage.jsonl", "a", encoding="utf-8") as f:
        for r in recs:
            f.write(json.dumps(r) + "\n")


BASE_AGG_KEYS = {"lines", "cost_usd", "prompt_tokens", "completion_tokens", "cache_hit_tokens",
                 "by_model", "by_sid", "by_day"}


def test_usage_file_agg_legacy_records_shape_unchanged(tmp_path):
    h = _agg_harness(tmp_path)
    _write_usage(tmp_path, [{"ts": 1700000000, "model": "m", "sid": "s", "prompt_tokens": 10,
                             "completion_tokens": 2, "cache_hit_tokens": 3, "cost_usd": 0.01}])
    r = ufa_mod.usage_file_agg(h)
    assert set(r) == BASE_AGG_KEYS
    assert r["lines"] == 1 and r["cache_hit_tokens"] == 3
    assert "cache_read_tokens" not in r["by_model"]["m"]
    assert "cache_hit_pct" not in r["by_model"]["m"]


def test_usage_file_agg_optional_fields(tmp_path):
    h = _agg_harness(tmp_path)
    _write_usage(tmp_path, [
        {"ts": 1700000000, "model": "m", "sid": "s", "prompt_tokens": 100, "completion_tokens": 2,
         "cache_hit_tokens": 50, "cost_usd": 0.01, "cache_read_tokens": 50,
         "cache_creation_tokens": 10, "cache_hit_pct": 50.0},
        {"ts": 1700000001, "model": "m", "sid": "s", "prompt_tokens": 100, "completion_tokens": 2,
         "cache_hit_tokens": 0, "cost_usd": 0.01}])
    r = ufa_mod.usage_file_agg(h)
    assert r["cache_read_tokens"] == 50 and r["cache_creation_tokens"] == 10
    assert r["cache_hit_pct"] == 25.0
    assert r["by_model"]["m"]["cache_read_tokens"] == 50
    assert r["by_sid"]["s"]["cache_creation_tokens"] == 10
    assert r["lines"] == 2


def test_usage_file_agg_incremental_and_bad_lines(tmp_path):
    h = _agg_harness(tmp_path)
    _write_usage(tmp_path, [{"ts": 1, "model": "m", "sid": "s", "prompt_tokens": 10,
                             "cache_read_tokens": 5}])
    with open(tmp_path / "out" / "usage.jsonl", "a", encoding="utf-8") as f:
        f.write("not json\n")
    r1 = ufa_mod.usage_file_agg(h)
    assert r1["cache_read_tokens"] == 5
    _write_usage(tmp_path, [{"ts": 2, "model": "m", "sid": "s", "prompt_tokens": 10,
                             "cache_read_tokens": 7}])
    r2 = ufa_mod.usage_file_agg(h)
    assert r2["cache_read_tokens"] == 12


# ------------------------------------------------------------------ metrics text / models_stream / llm cores
def test_prometheus_text_has_new_cache_metrics():
    from gama_core.runtime import metrics_text
    src = open(metrics_text.__file__, encoding="utf-8").read()
    for name in ("gama_cache_read_tokens_total", "gama_cache_creation_tokens_total",
                 "gama_prompt_cache_hit_pct"):
        assert "# TYPE %s " % name in src
    # legacy metrics preserved
    assert "gama_cache_hit_rate" in src and "gama_cache_hit_tokens_total" in src


def test_core_modules_import_cache_telemetry_helper():
    from gama_core.llm import llm_chat_core, llm_chat_stream_core, models_stream
    for m in (llm_chat_core, llm_chat_stream_core, models_stream):
        assert callable(m.optional_cache_fields)
    assert models_stream.optional_cache_fields({"prompt_tokens": 5}) == {}


def test_get_impl_additive_usage_keys_present():
    from gama_core.web import get_impl
    src = open(get_impl.__file__, encoding="utf-8").read()
    for k in ("cache_read_tokens", "cache_creation_tokens", "cache_hit_pct"):
        assert '_u["%s"]' % k in src
    # existing keys still emitted
    assert '_u["cache_hit_tokens"]' in src and '_u["total_tokens"]' in src
