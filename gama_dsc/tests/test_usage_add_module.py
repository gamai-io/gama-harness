"""Offline characterization tests for gama_usage_add.usage_add and harness wrapper g._usage_add."""
import collections
import json as _json
import os
import threading
import time as _time
import types

import gama_usage_add as ua
import gama_harness as g


def _ns(tmp_path, ctx=None, **kw):
    ctx = dict(ctx or {})
    calls = types.SimpleNamespace(budget=[], ledger=[], actual=[], cost=[])

    def _cost(model, pt, ct):
        calls.cost.append((model, pt, ct))
        return 0.5, "tbl"

    ns = types.SimpleNamespace(
        _REQ_USAGE={},
        _REQ_USAGE_LOCK=threading.Lock(),
        _REQ_USAGE_ORDER=collections.deque(),
        _USAGE={"prompt": 0, "completion": 0, "calls": 0, "cache_hit": 0,
                "cache_miss": 0, "cache_hit_tokens": 0},
        _USAGE_LOCK=threading.Lock(),
        _budget_account=lambda *a: calls.budget.append(a),
        _cost_usd_for=_cost,
        _data_root=lambda: str(tmp_path),
        _llm_ctx_get=lambda k, d=None: ctx.get(k, d),
        _model_actual_set=lambda m: calls.actual.append(m),
        _model_canon=lambda m: m.upper() if m else "",
        _token_ledger_record=lambda **k: calls.ledger.append(k),
        json=_json, os=os, time=_time,
    )
    for k, v in kw.items():
        setattr(ns, k, v)
    ns.calls = calls
    return ns


def _lines(tmp_path):
    p = tmp_path / "out" / "usage.jsonl"
    if not p.exists():
        return []
    return [_json.loads(x) for x in p.read_text(encoding="utf-8").splitlines()]


def test_basic_tokens_and_file(tmp_path):
    ns = _ns(tmp_path, ctx={"request_id": "r1", "sid": "s1", "source": "cli"})
    ua.usage_add(ns, {"model": "m", "usage": {"prompt_tokens": 10, "completion_tokens": 4}})
    assert ns._USAGE["prompt"] == 10 and ns._USAGE["completion"] == 4 and ns._USAGE["calls"] == 1
    assert ns._USAGE["cost_usd"] == 0.5
    assert ns.calls.cost == [("M", 10, 4)]
    assert ns.calls.budget == [(10, 4, "M")]
    assert ns.calls.actual == ["m"]
    (rec,) = _lines(tmp_path)
    assert rec["model"] == "M" and rec["model_actual"] == "m"
    assert rec["request_id"] == "r1" and rec["sid"] == "s1" and rec["source"] == "cli"
    assert rec["price_src"] == "tbl" and rec["cost_usd"] == 0.5
    assert rec["prompt_tokens"] == 10 and rec["completion_tokens"] == 4


def test_cache_fields_max_and_miss(tmp_path):
    ns = _ns(tmp_path)
    ua.usage_add(ns, {"model": "m", "usage": {
        "prompt_tokens": 100, "completion_tokens": 1,
        "prompt_cache_hit_tokens": 10, "cached_tokens": 30, "cache_read_input_tokens": 20}})
    assert ns._USAGE["cache_hit"] == 30 and ns._USAGE["cache_hit_tokens"] == 30
    assert ns._USAGE["cache_miss"] == 70
    rec = _lines(tmp_path)[0]
    assert rec["cache_hit_tokens"] == 30 and rec["cached_tokens"] == 30
    assert rec["prompt_cache_miss_tokens"] == 70
    assert ns.calls.ledger[0]["cache_hit"] == 1 and ns.calls.ledger[0]["cache_hit_tokens"] == 30


def test_cached_tokens_from_details_and_explicit_miss(tmp_path):
    ns = _ns(tmp_path)
    ua.usage_add(ns, {"model": "m", "usage": {
        "prompt_tokens": 50, "completion_tokens": 1,
        "prompt_tokens_details": {"cached_tokens": 5}, "prompt_cache_miss_tokens": 7}})
    rec = _lines(tmp_path)[0]
    assert rec["cached_tokens"] == 5 and rec["cache_hit_tokens"] == 5
    assert rec["prompt_cache_miss_tokens"] == 7


def test_thinking_and_cache_create(tmp_path):
    ns = _ns(tmp_path)
    u = {"prompt_tokens": 1, "completion_tokens": 1,
         "completion_tokens_details": {"reasoning_tokens": 9}, "cache_creation_input_tokens": 3}
    ua.usage_add(ns, {"model": "m", "usage": u})
    ua.usage_add(ns, {"model": "m", "usage": u})
    assert ns._USAGE["thinking_tokens"] == 18
    assert ns._USAGE["cache_create_tokens"] == 6
    assert ns._USAGE["cost_usd"] == 1.0


def test_model_fallback_order(tmp_path):
    u = {"prompt_tokens": 1, "completion_tokens": 1}
    ns = _ns(tmp_path, ctx={"model": "ctxm"})
    ua.usage_add(ns, {"usage": u}, model="argm")
    assert ns.calls.actual == ["argm"]
    ua.usage_add(ns, {"usage": u})
    assert ns.calls.actual == ["argm", "ctxm"]
    ua.usage_add(ns, {"model": "resp", "usage": u}, model="argm")
    assert ns.calls.actual[-1] == "resp"


def test_model_same_as_canon_no_model_actual(tmp_path):
    ns = _ns(tmp_path)
    ns._model_canon = lambda m: m
    ua.usage_add(ns, {"model": "x", "usage": {"prompt_tokens": 1}})
    assert "model_actual" not in _lines(tmp_path)[0]


def test_req_usage_update(tmp_path):
    ns = _ns(tmp_path, ctx={"request_id": "r"})
    u = {"prompt_tokens": 2, "completion_tokens": 3, "cache_read_input_tokens": 1}
    ua.usage_add(ns, {"model": "a", "usage": u})
    ua.usage_add(ns, {"model": "a", "usage": u})
    ua.usage_add(ns, {"model": "b", "usage": u})
    r = ns._REQ_USAGE["r"]
    assert r["prompt_tokens"] == 6 and r["completion_tokens"] == 9
    assert r["cache_hit_tokens"] == 3 and r["llm_calls"] == 3
    assert r["cost_usd"] == 1.5 and r["models"] == {"A": 2, "B": 1}
    assert list(ns._REQ_USAGE_ORDER) == ["r"]


def test_req_usage_no_rid_skipped(tmp_path):
    ns = _ns(tmp_path)
    ua.usage_add(ns, {"model": "a", "usage": {"prompt_tokens": 1}})
    assert ns._REQ_USAGE == {}


def test_req_usage_order_cap(tmp_path):
    ns = _ns(tmp_path)
    for i in range(500):
        ns._REQ_USAGE["old%d" % i] = {}
        ns._REQ_USAGE_ORDER.append("old%d" % i)
    ns._llm_ctx_get = lambda k, d=None: "new" if k == "request_id" else d
    ua.usage_add(ns, {"model": "a", "usage": {"prompt_tokens": 1}})
    assert len(ns._REQ_USAGE_ORDER) == 500
    assert "old0" not in ns._REQ_USAGE and "new" in ns._REQ_USAGE
    assert ns._REQ_USAGE_ORDER[-1] == "new"


def test_req_usage_unknown_model_key(tmp_path):
    ns = _ns(tmp_path, ctx={"request_id": "r"})
    ua.usage_add(ns, {"usage": {"prompt_tokens": 1}})
    assert ns._REQ_USAGE["r"]["models"] == {"unknown": 1}


def test_ledger_ctx_fields(tmp_path):
    ctx = {"sid": "S", "tl_sid": "TS", "tl_engine": "eng", "tl_tier": "t", "tl_route": "rt",
           "tl_tools_n": "4", "tl_schema_bytes": 12, "tl_phase": "ph"}
    ns = _ns(tmp_path, ctx=ctx)
    ua.usage_add(ns, {"model": "m", "usage": {"prompt_tokens": 2, "completion_tokens": 1}})
    (k,) = ns.calls.ledger
    assert k["sid"] == "TS" and k["engine"] == "eng" and k["tier"] == "t" and k["route"] == "rt"
    assert k["tools_sent"] == 4 and k["schema_bytes"] == 12 and k["phase"] == "ph"
    assert k["prompt_tokens"] == 2 and k["completion_tokens"] == 1 and k["model"] == "M"
    assert k["shortcircuit"] == 0 and k["cache_hit"] == 0


def test_ledger_defaults_and_error_swallowed(tmp_path):
    ns = _ns(tmp_path, ctx={"sid": "S"})
    ua.usage_add(ns, {"model": "m", "usage": {"prompt_tokens": 1}})
    k = ns.calls.ledger[0]
    assert k["sid"] == "S" and k["engine"] == "llm"

    def boom(**k):
        raise RuntimeError("x")
    ns2 = _ns(tmp_path, _token_ledger_record=boom)
    ua.usage_add(ns2, {"model": "m", "usage": {"prompt_tokens": 1}})
    assert len(_lines(tmp_path)) == 2


def test_zero_tokens_early_return(tmp_path):
    ns = _ns(tmp_path)
    ua.usage_add(ns, {"model": "m", "usage": {}})
    assert ns._USAGE["calls"] == 1
    assert ns.calls.ledger and ns.calls.budget == [(0, 0, "M")]
    assert _lines(tmp_path) == []


def test_no_model_early_return(tmp_path):
    ns = _ns(tmp_path)
    ua.usage_add(ns, {"usage": {"prompt_tokens": 5}})
    assert ns._USAGE["prompt"] == 5 and ns.calls.actual == []
    assert _lines(tmp_path) == []


def test_none_j(tmp_path):
    ns = _ns(tmp_path)
    ua.usage_add(ns, None, model="m")
    assert ns._USAGE["calls"] == 1
    assert _lines(tmp_path) == []


def test_appends_multiple(tmp_path):
    ns = _ns(tmp_path)
    for _ in range(3):
        ua.usage_add(ns, {"model": "m", "usage": {"prompt_tokens": 1}})
    assert len(_lines(tmp_path)) == 3


def test_exceptions_swallowed(tmp_path):
    ns = _ns(tmp_path)
    ns._cost_usd_for = lambda *a: (_ for _ in ()).throw(ValueError("x"))
    assert ua.usage_add(ns, {"model": "m", "usage": {"prompt_tokens": 1}}) is None
    assert ns._USAGE["calls"] == 0
    # bad token value
    ns = _ns(tmp_path)
    assert ua.usage_add(ns, {"model": "m", "usage": {"prompt_tokens": "abc"}}) is None
    assert ns._USAGE["calls"] == 0


def test_bad_reasoning_details_zeroed(tmp_path):
    ns = _ns(tmp_path)
    ua.usage_add(ns, {"model": "m", "usage": {"prompt_tokens": 1,
                                              "completion_tokens_details": {"reasoning_tokens": "zz"}}})
    assert ns._USAGE["thinking_tokens"] == 0 and ns._USAGE["cache_create_tokens"] == 0


def test_file_write_error_swallowed(tmp_path):
    bad = tmp_path / "file"
    bad.write_text("x")
    ns = _ns(tmp_path, _data_root=lambda: str(bad))
    assert ua.usage_add(ns, {"model": "m", "usage": {"prompt_tokens": 1}}) is None
    assert ns._USAGE["calls"] == 1


def test_wrapper_default_and_keyword(monkeypatch):
    seen = []
    monkeypatch.setattr(g, "_usage_add_core",
                        lambda h, j, model=None: seen.append((h, j, model)) or "r")
    assert g._usage_add({"a": 1}) == "r"
    assert g._usage_add({"b": 2}, model="mm") == "r"
    assert g._usage_add({"c": 3}, "pos") == "r"
    assert seen[0][0] is g and seen[0][1:] == ({"a": 1}, None)
    assert seen[1][1:] == ({"b": 2}, "mm")
    assert seen[2][1:] == ({"c": 3}, "pos")
