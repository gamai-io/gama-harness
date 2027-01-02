"""Offline characterization tests for extracted gama_token_ledger.py (fake harness namespace)."""
import hashlib
import json
import os
import sqlite3
import sys
import threading
import time
import types

import pytest

_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

import gama_token_ledger as tl  # noqa: E402


def _call_with_timeout(fn, timeout, default=None):
    return fn()


def make_h(tmp_path, **over):
    h = types.SimpleNamespace()
    h.os = os
    h.time = time
    h.json = json
    h.hashlib = hashlib
    h.DATA_DIR = str(tmp_path)
    h.WORKDIR = str(tmp_path / "wd")
    h._TL_CONN = {}
    h._TL_LOCK = threading.Lock()
    h._TL_DB_PATH = {"val": None}
    h._TL_BASELINE = {"ts": 0.0, "val": None}
    h._TL_MEM = {"rows": 0, "prompt": 0, "completion": 0, "saved": 0,
                 "schema_tokens": 0, "shortcircuits": 0, "cache_hits": 0}
    h._TL_MEM_LOCK = threading.Lock()
    h._TL_STATS_CACHE = {"ts": 0.0, "val": None}
    h._TL_SIG_CACHE = {}
    h._LLM_CTX = threading.local()
    h._sc_schema_bytes_total = lambda: 400
    h.all_tools = lambda: [{"function": {"name": "a"}}, {"function": {"name": "b"}}]
    h._call_with_timeout = _call_with_timeout
    h._subagent_spend_snapshot = lambda: {"calls": 2, "tokens": 30, "cost_usd": 0.5}
    h._data_root = lambda: tl.data_root(h)
    h._tl_timeout = lambda n, d: tl.tl_timeout(h, n, d)
    h._tl_db_path = lambda: tl.tl_db_path(h)
    h._tl_conn = lambda: tl.tl_conn(h)
    h._tl_baseline_schema_tokens = lambda: tl.tl_baseline_schema_tokens(h)
    h._token_ledger_stats = lambda: tl.token_ledger_stats(h)
    for k, v in over.items():
        setattr(h, k, v)
    return h


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    for k in ("GAMA_TOKEN_LEDGER_DB", "GAMA_TL_LOCK_TIMEOUT_S", "GAMA_TL_MEM_LOCK_S",
              "GAMA_TL_STATS_TIMEOUT_S", "X_T"):
        monkeypatch.delenv(k, raising=False)


# ---- tl_timeout ----
def test_timeout_default_valid_invalid_and_floor(tmp_path, monkeypatch):
    h = make_h(tmp_path)
    assert tl.tl_timeout(h, "X_T", 2.0) == 2.0
    monkeypatch.setenv("X_T", "0.5")
    assert tl.tl_timeout(h, "X_T", 2.0) == 0.5
    monkeypatch.setenv("X_T", "abc")
    assert tl.tl_timeout(h, "X_T", 2.0) == 2.0
    monkeypatch.setenv("X_T", "0")  # falsy-ish string "0" is truthy -> float 0 -> floor
    assert tl.tl_timeout(h, "X_T", 2.0) == 0.02
    monkeypatch.setenv("X_T", "")
    assert tl.tl_timeout(h, "X_T", 3) == 3.0


# ---- data_root ----
def test_data_root_fallbacks(tmp_path):
    h = types.SimpleNamespace(DATA_DIR="/d", WORKDIR="/w")
    assert tl.data_root(h) == "/d"
    h = types.SimpleNamespace(DATA_DIR="", WORKDIR="/w")
    assert tl.data_root(h) == "/w"
    h = types.SimpleNamespace(DATA_DIR=None, WORKDIR=None)
    assert tl.data_root(h) == "workspace"
    assert tl.data_root(types.SimpleNamespace()) == "workspace"


# ---- db path ----
def test_db_path_default_env_and_cached(tmp_path, monkeypatch):
    h = make_h(tmp_path)
    p = tl.tl_db_path(h)
    assert p == os.path.join(str(tmp_path), "_token_ledger.db")
    assert h._TL_DB_PATH["val"] == p
    monkeypatch.setenv("GAMA_TOKEN_LEDGER_DB", "/other.db")
    assert tl.tl_db_path(h) == p  # cached
    h2 = make_h(tmp_path)
    assert tl.tl_db_path(h2) == "/other.db"


# ---- conn ----
def test_conn_success_creates_table_and_caches(tmp_path):
    h = make_h(tmp_path, DATA_DIR=str(tmp_path / "sub" / "dir"))
    c = tl.tl_conn(h)
    assert c is not None
    assert h._TL_CONN["ok"] is True and h._TL_CONN["tried"] is True
    cols = {r[1] for r in c.execute("PRAGMA table_info(token_ledger)").fetchall()}
    assert {"cache_hit_tokens", "phase", "saved_tokens"} <= cols
    assert tl.tl_conn(h) is c
    assert os.path.isdir(tmp_path / "sub" / "dir")
    c.close()


def test_conn_error_fail_open(tmp_path, monkeypatch):
    h = make_h(tmp_path)
    h._TL_DB_PATH["val"] = str(tmp_path)  # directory -> sqlite cannot open as db
    assert tl.tl_conn(h) is None
    assert h._TL_CONN["ok"] is False and h._TL_CONN["tried"] is True
    assert tl.tl_conn(h) is None


def test_conn_lock_timeout_returns_none(tmp_path, monkeypatch):
    h = make_h(tmp_path)
    monkeypatch.setenv("GAMA_TL_LOCK_TIMEOUT_S", "0.02")
    h._TL_LOCK.acquire()
    try:
        assert tl.tl_conn(h) is None
        assert "tried" not in h._TL_CONN
    finally:
        h._TL_LOCK.release()


# ---- baseline ----
def test_baseline_compute_cache_and_fallbacks(tmp_path):
    h = make_h(tmp_path)
    expected = int(sum(len(json.dumps(t)) for t in h.all_tools()) / 4)
    assert tl.tl_baseline_schema_tokens(h) == expected
    h.all_tools = lambda: (_ for _ in ()).throw(RuntimeError("x"))
    assert tl.tl_baseline_schema_tokens(h) == expected  # cached (<3600s)
    h._TL_BASELINE["ts"] = 0.0
    assert tl.tl_baseline_schema_tokens(h) == 100  # 400/4 fallback
    h._TL_BASELINE["ts"] = 0.0
    h._sc_schema_bytes_total = lambda: (_ for _ in ()).throw(RuntimeError("y"))
    assert tl.tl_baseline_schema_tokens(h) == 100  # previous val retained


def test_baseline_all_fail_zero(tmp_path):
    h = make_h(tmp_path)
    h.all_tools = lambda: 1 / 0
    h._sc_schema_bytes_total = lambda: 1 / 0
    assert tl.tl_baseline_schema_tokens(h) == 0


# ---- schema bytes ----
def test_schema_bytes_of_and_cache(tmp_path):
    h = make_h(tmp_path)
    tools = [{"function": {"name": "a"}}, {"function": {"name": "b"}}]
    n = sum(len(json.dumps(t)) for t in tools)
    assert tl.tl_schema_bytes_of(h, tools) == n
    assert len(h._TL_SIG_CACHE) == 1
    h._TL_SIG_CACHE[next(iter(h._TL_SIG_CACHE))] = 7
    assert tl.tl_schema_bytes_of(h, tools) == 7
    assert tl.tl_schema_bytes_of(h, None) == 0


def test_schema_bytes_of_bad_items_fallback(tmp_path):
    h = make_h(tmp_path)
    assert tl.tl_schema_bytes_of(h, ["abc"]) == len(json.dumps("abc"))  # sig fails -> fallback
    assert tl.tl_schema_bytes_of(h, [object()]) == 0


def test_schema_bytes_cache_cap(tmp_path):
    h = make_h(tmp_path)
    h._TL_SIG_CACHE.update({str(i): 1 for i in range(256)})
    tl.tl_schema_bytes_of(h, [{"function": {"name": "z"}}])
    assert len(h._TL_SIG_CACHE) == 256


# ---- record / stats / metrics ----
def _mem_conn(h):
    c = sqlite3.connect(":memory:", check_same_thread=False)
    c.execute(
        "CREATE TABLE token_ledger (id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, sid TEXT,"
        " engine TEXT, tier TEXT, route TEXT, tools_sent INTEGER, schema_bytes INTEGER,"
        " schema_tokens_est INTEGER, baseline_schema_tokens INTEGER, prompt_tokens INTEGER,"
        " completion_tokens INTEGER, cache_hit_tokens INTEGER DEFAULT 0, phase TEXT, model TEXT,"
        " shortcircuit INTEGER, cache_hit INTEGER, saved_tokens INTEGER)")
    h._tl_conn = lambda: c
    return c


def test_record_in_memory_sqlite(tmp_path):
    h = make_h(tmp_path)
    h._tl_baseline_schema_tokens = lambda: 1000
    c = _mem_conn(h)
    h._TL_STATS_CACHE["ts"] = 99.0
    row = tl.token_ledger_record(h, sid=5, engine="e", tier="t", route="r", tools_sent="3",
                                 schema_bytes=400, prompt_tokens=10, completion_tokens=5,
                                 model="m", cache_hit=1, cache_hit_tokens=4, phase="p")
    assert row["sid"] == "5" and row["tools_sent"] == 3
    assert row["schema_tokens_est"] == 100 and row["saved_tokens"] == 900
    assert row["baseline_schema_tokens"] == 1000 and row["cache_hit"] == 1
    assert h._TL_STATS_CACHE["ts"] == 0.0
    r = c.execute("SELECT sid,prompt_tokens,saved_tokens,phase,cache_hit_tokens FROM token_ledger").fetchall()
    assert r == [("5", 10, 900, "p", 4)]
    assert h._TL_MEM["rows"] == 1 and h._TL_MEM["prompt"] == 10 and h._TL_MEM["cache_hits"] == 1


def test_record_shortcircuit_and_saved_floor(tmp_path):
    h = make_h(tmp_path)
    h._tl_baseline_schema_tokens = lambda: 100
    h._tl_conn = lambda: None
    r = tl.token_ledger_record(h, shortcircuit=1)
    assert r["saved_tokens"] == 2100 and r["shortcircuit"] == 1
    r = tl.token_ledger_record(h, schema_bytes=4000)
    assert r["saved_tokens"] == 0
    assert h._TL_MEM["rows"] == 2 and h._TL_MEM["shortcircuits"] == 1


def test_record_failopen_cases(tmp_path):
    h = make_h(tmp_path)
    h._tl_baseline_schema_tokens = lambda: 10
    assert tl.token_ledger_record(h, prompt_tokens="bad") is None
    # sqlite insert error (no table) -> row still returned
    h._tl_conn = lambda: sqlite3.connect(":memory:")
    assert tl.token_ledger_record(h, prompt_tokens=1)["prompt_tokens"] == 1
    # lock busy -> row returned, nothing inserted
    c = _mem_conn(h)
    h._tl_timeout = lambda n, d: 0.02
    h._TL_LOCK.acquire()
    try:
        assert tl.token_ledger_record(h, prompt_tokens=1) is not None
    finally:
        h._TL_LOCK.release()
    assert c.execute("SELECT COUNT(*) FROM token_ledger").fetchone()[0] == 0


def test_stats_from_memory_fallback_and_cache(tmp_path):
    h = make_h(tmp_path)
    h._TL_MEM.update(rows=2, prompt=10, completion=4, saved=6, schema_tokens=9,
                     shortcircuits=1, cache_hits=2)
    s = tl.token_ledger_stats(h)
    assert s == {"rows": 2, "prompt_tokens": 10, "completion_tokens": 4, "saved_tokens": 6,
                 "schema_tokens_avg": 4.5, "shortcircuits": 1, "cache_hits": 2}
    h._TL_MEM["rows"] = 50
    assert tl.token_ledger_stats(h)["rows"] == 2  # 2s cache
    h2 = make_h(tmp_path)
    assert tl.token_ledger_stats(h2)["schema_tokens_avg"] == 0.0


def test_stats_from_sqlite_file(tmp_path):
    h = make_h(tmp_path)
    c = tl.tl_conn(h)
    h._tl_baseline_schema_tokens = lambda: 100
    tl.token_ledger_record(h, prompt_tokens=10, completion_tokens=2, schema_bytes=40,
                           cache_hit=1, cache_hit_tokens=3, shortcircuit=0)
    tl.token_ledger_record(h, prompt_tokens=5, shortcircuit=1)
    s = tl.token_ledger_stats(h)
    assert s["rows"] == 2 and s["prompt_tokens"] == 15 and s["completion_tokens"] == 2
    assert s["cache_hit_tokens"] == 3 and s["shortcircuits"] == 1 and s["cache_hits"] == 1
    assert s["saved_tokens"] == 90 + 2100
    assert s["schema_tokens_avg"] == 5.0
    c.close()


def test_stats_sqlite_timeout_falls_back_to_mem(tmp_path):
    h = make_h(tmp_path)
    open(tmp_path / "_token_ledger.db", "w").close()
    h._call_with_timeout = lambda fn, t, default=None: default
    h._TL_MEM["rows"] = 1
    assert tl.token_ledger_stats(h)["rows"] == 1
    h2 = make_h(tmp_path)
    h2._call_with_timeout = lambda fn, t, default=None: (_ for _ in ()).throw(RuntimeError)
    h2._TL_MEM["rows"] = 3
    assert tl.token_ledger_stats(h2)["rows"] == 3


def test_metrics_values(tmp_path, monkeypatch):
    h = make_h(tmp_path)
    h._token_ledger_stats = lambda: {"saved_tokens": 30, "prompt_tokens": 70, "completion_tokens": 5,
                                     "schema_tokens_avg": 2.5, "shortcircuits": 1, "cache_hits": 2,
                                     "rows": 4, "cache_hit_tokens": 35}
    for m in ("gama_byte_cache", "gama_ocr_router"):
        monkeypatch.setitem(sys.modules, m, None)  # force import failure -> skipped
    o = tl.token_metrics_values(h)
    assert o["gama_tokens_saved_pct"] == 30.0
    assert o["gama_cache_hit_rate"] == 0.5
    assert o["gama_subagent_calls_total"] == 2 and o["gama_subagent_tokens_total"] == 30
    assert o["gama_subagent_cost_usd_total"] == 0.5
    assert o["rows"] == 4 and "gama_byte_cache_lookups_total" not in o
    assert "gama_ocr_calls_total" not in o


def test_metrics_values_empty_and_optional_modules(tmp_path, monkeypatch):
    h = make_h(tmp_path)
    h._token_ledger_stats = lambda: {}
    h._subagent_spend_snapshot = lambda: 1 / 0
    bc = types.ModuleType("gama_byte_cache")
    bc.stats = lambda: {"runtime": {"lookups": 4, "hits": 2, "model_reject": 1}}
    oc = types.ModuleType("gama_ocr_router")
    oc.stats = lambda: {"calls": 3, "fallback": 1, "vlm_fail": 0, "fallback_rate": 0.25}
    monkeypatch.setitem(sys.modules, "gama_byte_cache", bc)
    monkeypatch.setitem(sys.modules, "gama_ocr_router", oc)
    o = tl.token_metrics_values(h)
    assert o["gama_tokens_saved_pct"] == 0.0 and o["gama_cache_hit_rate"] == 0.0
    assert "gama_subagent_calls_total" not in o
    assert o["gama_byte_cache_lookups_total"] == 4 and o["gama_byte_cache_hits_total"] == 2
    assert o["gama_byte_cache_model_reject_total"] == 1
    assert o["gama_ocr_calls_total"] == 3 and o["gama_ocr_fallback_rate"] == 0.25


# ---- llm ctx ----
def test_ctx_set_tl_defaults_and_values(tmp_path):
    h = make_h(tmp_path)
    tl.llm_ctx_set_tl(h)
    assert tl.llm_ctx_get(h, "tl_tools_n") is None
    assert tl.llm_ctx_get(h, "tl_tools_n", 9) == 9
    tl.llm_ctx_set_tl(h, tools_n="3", schema_bytes="40", engine=1, tier=2, route=3, sid=4, phase=5)
    c = h._LLM_CTX
    assert (c.tl_tools_n, c.tl_schema_bytes) == (3, 40)
    assert (c.tl_engine, c.tl_tier, c.tl_route, c.tl_sid, c.tl_phase) == ("1", "2", "3", "4", "5")


def test_ctx_set_tl_errors_swallowed(tmp_path):
    h = make_h(tmp_path)
    tl.llm_ctx_set_tl(h, tools_n="bad")  # int() error swallowed
    assert tl.llm_ctx_get(h, "tl_tools_n") is None
    h._LLM_CTX = object()  # setattr fails
    tl.llm_ctx_set_tl(h, engine="x")
    assert tl.llm_ctx_get(h, "tl_engine", "d") == "d"


def test_ctx_set_and_get(tmp_path):
    h = make_h(tmp_path)
    tl.llm_ctx_set(h)
    assert tl.llm_ctx_get(h, "request_id") is None
    tl.llm_ctx_set(h, request_id=1, sid=2, source=3)
    assert (h._LLM_CTX.request_id, h._LLM_CTX.sid, h._LLM_CTX.source) == ("1", "2", "3")
    h._LLM_CTX = object()
    tl.llm_ctx_set(h, request_id=1)
    assert tl.llm_ctx_get(h, "request_id", "z") == "z"


def test_live_seams_resolved_at_call_time(tmp_path):
    h = make_h(tmp_path)
    assert tl.data_root(h) == str(tmp_path)
    h.DATA_DIR = None
    assert tl.data_root(h) == h.WORKDIR
    h._tl_baseline_schema_tokens = lambda: 40
    h._tl_conn = lambda: None
    assert tl.token_ledger_record(h, schema_bytes=40)["saved_tokens"] == 30
    h._tl_baseline_schema_tokens = lambda: 80
    assert tl.token_ledger_record(h, schema_bytes=40)["saved_tokens"] == 70


# ---- harness wrappers ----
@pytest.fixture(scope="module")
def gh():
    try:
        import gama_harness
    except Exception as e:  # pragma: no cover
        pytest.skip("gama_harness not importable offline: %r" % (e,))
    return gama_harness


def test_wrapper_record_forwards_kwargs(gh, monkeypatch):
    seen = {}

    def fake(h, **kw):
        seen["h"] = h
        seen["kw"] = kw
        return "R"

    monkeypatch.setattr(gh, "_token_ledger_record_core", fake)
    assert gh._token_ledger_record("s", "e", "t", "r", 1, 2, 3, 4, "m", 1, 1, 5, "p") == "R"
    assert seen["h"] is gh
    assert seen["kw"] == dict(sid="s", engine="e", tier="t", route="r", tools_sent=1, schema_bytes=2,
                              prompt_tokens=3, completion_tokens=4, model="m", shortcircuit=1,
                              cache_hit=1, cache_hit_tokens=5, phase="p",
                              cache_creation_tokens=0, cache_read_tokens=0, cache_key="")


def test_wrapper_ctx_and_simple_forwarding(gh, monkeypatch):
    calls = []
    for name in ("llm_ctx_set_tl", "llm_ctx_set", "llm_ctx_get", "tl_timeout", "tl_schema_bytes_of"):
        monkeypatch.setattr(gh, "_%s_core" % name,
                            (lambda n: lambda h, *a, **k: calls.append((n, h, a, k)) or n)(name))
    assert gh._llm_ctx_set_tl(tools_n=1, phase="p") == "llm_ctx_set_tl"
    assert calls[-1][3] == dict(tools_n=1, schema_bytes=None, engine=None, tier=None,
                                route=None, sid=None, phase="p")
    assert gh._llm_ctx_set(request_id="r") == "llm_ctx_set"
    assert calls[-1][3] == dict(request_id="r", sid=None, source=None)
    gh._llm_ctx_get("k", 5)
    assert calls[-1][2] == ("k",) and calls[-1][3] == {"d": 5}
    gh._tl_timeout("E", 1)
    assert calls[-1][2] == ("E", 1)
    gh._tl_schema_bytes_of([1])
    assert calls[-1][1] is gh and calls[-1][2] == ([1],)


def test_wrapper_zero_arg_forwarding(gh, monkeypatch):
    for w, core in (("_data_root", "_data_root_core"), ("_tl_db_path", "_tl_db_path_core"),
                    ("_tl_conn", "_tl_conn_core"),
                    ("_tl_baseline_schema_tokens", "_tl_baseline_schema_tokens_core"),
                    ("_token_ledger_stats", "_token_ledger_stats_core"),
                    ("_token_metrics_values", "_token_metrics_values_core")):
        monkeypatch.setattr(gh, core, lambda h, _w=w: (_w, h))
        assert getattr(gh, w)() == (w, gh)
