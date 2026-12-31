"""Offline characterization tests for gama_usage_file_agg.usage_file_agg and harness wrapper g._usage_file_agg."""
import json as _json
import os
import threading
import time as _time
import types

import gama_usage_file_agg as ufa
import gama_harness as g


def _fresh():
    return {"off": 0, "size": 0, "ino": 0, "by_model": {}, "by_sid": {}, "by_day": {},
            "cost_usd": 0.0, "lines": 0, "prompt_tokens": 0, "completion_tokens": 0,
            "cache_hit_tokens": 0}


def _ns(tmp_path, state=None, canon=None):
    return types.SimpleNamespace(
        _USAGE_FILE=state if state is not None else _fresh(),
        _USAGE_FILE_LOCK=threading.Lock(),
        _data_root=lambda: str(tmp_path),
        _model_canon=canon or (lambda m: m),
        json=_json, os=os, time=_time)


def _path(tmp_path):
    p = tmp_path / "out"
    p.mkdir(exist_ok=True)
    return p / "usage.jsonl"


def _line(**kw):
    return _json.dumps(kw) + "\n"


TS = 1700000000
DAY = _time.strftime("%Y-%m-%d", _time.localtime(TS))


def test_missing_file_empty_result(tmp_path):
    ns = _ns(tmp_path)
    r = ufa.usage_file_agg(ns)
    assert r == {"lines": 0, "cost_usd": 0.0, "prompt_tokens": 0, "completion_tokens": 0,
                 "cache_hit_tokens": 0, "by_model": {}, "by_sid": {}, "by_day": {}}
    assert ns._USAGE_FILE["ino"] == 0


def test_empty_file(tmp_path):
    _path(tmp_path).write_bytes(b"")
    ns = _ns(tmp_path)
    r = ufa.usage_file_agg(ns)
    assert r["lines"] == 0 and r["by_model"] == {}
    assert ns._USAGE_FILE["off"] == 0


def test_basic_aggregation_and_shapes(tmp_path):
    p = _path(tmp_path)
    p.write_text(
        _line(model="m1", sid="s1", cost_usd=0.25, prompt_tokens=10, completion_tokens=5,
              cache_hit_tokens=3, ts=TS)
        + _line(model="m1", sid="s2", cost_usd=0.5, prompt_tokens=1, completion_tokens=2,
                cache_hit_tokens=0, ts=TS)
        + _line(model="m2", sid="s1", cost_usd=1.0, prompt_tokens=4, completion_tokens=4, ts=TS))
    ns = _ns(tmp_path)
    r = ufa.usage_file_agg(ns)
    assert r["lines"] == 3
    assert r["cost_usd"] == 1.75
    assert (r["prompt_tokens"], r["completion_tokens"], r["cache_hit_tokens"]) == (15, 11, 3)
    assert r["by_model"]["m1"] == {"llm_calls": 2, "prompt_tokens": 11, "completion_tokens": 7,
                                   "cache_hit_tokens": 3, "cost_usd": 0.75}
    assert r["by_model"]["m2"]["llm_calls"] == 1
    assert r["by_sid"]["s1"]["llm_calls"] == 2 and r["by_sid"]["s1"]["cost_usd"] == 1.25
    assert r["by_day"][DAY]["llm_calls"] == 3
    st = ns._USAGE_FILE
    assert st["off"] == p.stat().st_size == st["size"]
    assert st["ino"] == p.stat().st_ino


def test_defaults_for_missing_fields(tmp_path):
    _path(tmp_path).write_text("{}\n")
    r = ufa.usage_file_agg(_ns(tmp_path))
    assert r["lines"] == 1
    assert list(r["by_model"]) == ["unknown"]
    assert list(r["by_sid"]) == ["-"]
    assert list(r["by_day"]) == ["unknown"]


def test_empty_sid_becomes_dash_and_null_values(tmp_path):
    _path(tmp_path).write_text(_line(model=None, sid="", cost_usd=None, prompt_tokens=None, ts=None))
    r = ufa.usage_file_agg(_ns(tmp_path))
    assert list(r["by_sid"]) == ["-"] and list(r["by_model"]) == ["unknown"]
    assert r["cost_usd"] == 0.0


def test_model_canon_applied(tmp_path):
    seen = []

    def canon(m):
        seen.append(m)
        return m.upper()
    _path(tmp_path).write_text(_line(model="abc", ts=TS) + _line(ts=TS))
    r = ufa.usage_file_agg(_ns(tmp_path, canon=canon))
    assert seen == ["abc", "unknown"]
    assert set(r["by_model"]) == {"ABC", "UNKNOWN"}


def test_malformed_and_blank_lines_skipped(tmp_path):
    _path(tmp_path).write_bytes(
        b"not json\n\n   \n" + _line(model="m", ts=TS).encode() + b"\xff\xfe{bad\n")
    r = ufa.usage_file_agg(_ns(tmp_path))
    assert r["lines"] == 1
    assert r["by_model"]["m"]["llm_calls"] == 1


def test_non_numeric_field_error_is_swallowed(tmp_path):
    # int("x") raises inside the read try-block -> swallowed, size not updated
    p = _path(tmp_path)
    p.write_text(_line(model="m", prompt_tokens="x"))
    ns = _ns(tmp_path)
    r = ufa.usage_file_agg(ns)
    assert r["by_model"] == {}
    assert ns._USAGE_FILE["size"] == 0
    assert ns._USAGE_FILE["off"] == p.stat().st_size


def test_bad_ts_goes_unknown_day(tmp_path):
    _path(tmp_path).write_text(
        _line(model="m", ts="abc") + _line(model="m", ts=-5) + _line(model="m", ts=99999999999))
    r = ufa.usage_file_agg(_ns(tmp_path))
    assert list(r["by_day"]) == ["unknown"]
    assert r["by_day"]["unknown"]["llm_calls"] == 3


def test_strftime_failure_unknown_day(tmp_path):
    class T:
        @staticmethod
        def strftime(*a):
            raise ValueError("x")

        localtime = staticmethod(_time.localtime)
    ns = _ns(tmp_path)
    ns.time = T
    _path(tmp_path).write_text(_line(model="m", ts=TS))
    assert list(ufa.usage_file_agg(ns)["by_day"]) == ["unknown"]


def test_incremental_append_only_reads_new(tmp_path):
    p = _path(tmp_path)
    p.write_text(_line(model="m", cost_usd=1.0, ts=TS))
    ns = _ns(tmp_path)
    assert ufa.usage_file_agg(ns)["lines"] == 1
    off1 = ns._USAGE_FILE["off"]
    assert ufa.usage_file_agg(ns)["lines"] == 1
    assert ns._USAGE_FILE["off"] == off1
    with open(p, "a") as f:
        f.write(_line(model="m", cost_usd=2.0, ts=TS))
    r = ufa.usage_file_agg(ns)
    assert r["lines"] == 2 and r["cost_usd"] == 3.0
    assert ns._USAGE_FILE["off"] == p.stat().st_size


def test_unchanged_file_does_not_reopen(tmp_path, monkeypatch):
    p = _path(tmp_path)
    p.write_text(_line(model="m", ts=TS))
    ns = _ns(tmp_path)
    ufa.usage_file_agg(ns)
    opened = []
    real = open

    def spy(*a, **k):
        opened.append(a)
        return real(*a, **k)
    monkeypatch.setattr("builtins.open", spy)
    ufa.usage_file_agg(ns)
    assert opened == []


def test_partial_trailing_line_deferred(tmp_path):
    p = _path(tmp_path)
    full = _line(model="m", cost_usd=1.0, ts=TS)
    partial = _line(model="m", cost_usd=2.0, ts=TS)[:-10]
    p.write_text(full + partial)
    ns = _ns(tmp_path)
    r = ufa.usage_file_agg(ns)
    assert r["lines"] == 1
    assert ns._USAGE_FILE["off"] == len(full.encode())
    assert ns._USAGE_FILE["size"] == p.stat().st_size
    p.write_text(full + _line(model="m", cost_usd=2.0, ts=TS))
    r = ufa.usage_file_agg(ns)
    assert r["lines"] == 2 and r["cost_usd"] == 3.0


def test_only_partial_line_no_newline(tmp_path):
    p = _path(tmp_path)
    p.write_text('{"model":"m"')
    ns = _ns(tmp_path)
    r = ufa.usage_file_agg(ns)
    assert r["lines"] == 0
    assert ns._USAGE_FILE["off"] == 0


def test_truncation_resets_state(tmp_path):
    p = _path(tmp_path)
    p.write_text(_line(model="old", cost_usd=5.0, ts=TS) * 3)
    ns = _ns(tmp_path)
    assert ufa.usage_file_agg(ns)["lines"] == 3
    p.write_text(_line(model="new", cost_usd=1.0))
    r = ufa.usage_file_agg(ns)
    assert r["lines"] == 1 and "old" not in r["by_model"] and r["cost_usd"] == 1.0


def test_rotation_new_inode_resets(tmp_path):
    p = _path(tmp_path)
    p.write_text(_line(model="old", cost_usd=1.0))
    ns = _ns(tmp_path)
    ufa.usage_file_agg(ns)
    old_ino = ns._USAGE_FILE["ino"]
    os.rename(p, p.with_name("usage.jsonl.1"))
    p.write_text(_line(model="new", cost_usd=1.0) * 4)
    assert p.stat().st_ino != old_ino
    r = ufa.usage_file_agg(ns)
    assert set(r["by_model"]) == {"new"} and r["lines"] == 4
    assert ns._USAGE_FILE["ino"] == p.stat().st_ino


def test_file_deleted_after_data_resets(tmp_path):
    p = _path(tmp_path)
    p.write_text(_line(model="m", cost_usd=1.0))
    ns = _ns(tmp_path)
    ufa.usage_file_agg(ns)
    p.unlink()
    r = ufa.usage_file_agg(ns)
    assert r["lines"] == 0 and r["by_model"] == {}
    assert ns._USAGE_FILE["off"] == 0 and ns._USAGE_FILE["ino"] == 0


def test_stat_error_treated_as_missing(tmp_path):
    ns = _ns(tmp_path)

    class O:
        path = os.path

        @staticmethod
        def stat(p):
            raise OSError("boom")
    ns.os = O
    r = ufa.usage_file_agg(ns)
    assert r["lines"] == 0


def test_read_error_swallowed_state_kept(tmp_path, monkeypatch):
    p = _path(tmp_path)
    p.write_text(_line(model="m"))
    ns = _ns(tmp_path)
    real = open

    def bad(*a, **k):
        raise OSError("nope")
    monkeypatch.setattr("builtins.open", bad)
    r = ufa.usage_file_agg(ns)
    monkeypatch.setattr("builtins.open", real)
    assert r["lines"] == 0 and ns._USAGE_FILE["off"] == 0
    assert ufa.usage_file_agg(ns)["lines"] == 1


def test_preexisting_state_continues_and_is_mutated_in_place(tmp_path):
    p = _path(tmp_path)
    first = _line(model="m", cost_usd=1.0, ts=TS)
    p.write_text(first + _line(model="m", cost_usd=2.0, ts=TS))
    st = _fresh()
    st.update({"off": len(first), "ino": p.stat().st_ino, "lines": 1, "cost_usd": 1.0,
               "by_model": {"m": {"llm_calls": 1, "prompt_tokens": 0, "completion_tokens": 0,
                                  "cache_hit_tokens": 0, "cost_usd": 1.0}}})
    ns = _ns(tmp_path, state=st)
    r = ufa.usage_file_agg(ns)
    assert ns._USAGE_FILE is st
    assert r["lines"] == 2 and r["cost_usd"] == 3.0
    assert r["by_model"]["m"]["llm_calls"] == 2


def test_result_is_copy_and_rounded(tmp_path):
    _path(tmp_path).write_text(_line(model="m", sid="s", cost_usd=0.1234567891, ts=TS))
    ns = _ns(tmp_path)
    r = ufa.usage_file_agg(ns)
    assert r["by_model"]["m"]["cost_usd"] == 0.123457
    assert ns._USAGE_FILE["by_model"]["m"]["cost_usd"] == 0.12345679
    r["by_model"]["m"]["llm_calls"] = 99
    assert ns._USAGE_FILE["by_model"]["m"]["llm_calls"] == 1
    assert set(r) == {"lines", "cost_usd", "prompt_tokens", "completion_tokens",
                      "cache_hit_tokens", "by_model", "by_sid", "by_day"}


def test_lock_held_during_call(tmp_path):
    ns = _ns(tmp_path)
    held = []

    def canon(m):
        held.append(ns._USAGE_FILE_LOCK.locked())
        return m
    ns._model_canon = canon
    _path(tmp_path).write_text(_line(model="m"))
    ufa.usage_file_agg(ns)
    assert held == [True]
    assert not ns._USAGE_FILE_LOCK.locked()


def test_wrapper_forwards_live_harness(monkeypatch):
    got = []
    sentinel = {"lines": 7}

    def fake(h):
        got.append(h)
        return sentinel
    monkeypatch.setattr(g, "_usage_file_agg_core", fake)
    assert g._usage_file_agg() is sentinel
    assert got == [g]


def test_wrapper_uses_harness_state(tmp_path, monkeypatch):
    p = _path(tmp_path)
    p.write_text(_line(model="m", cost_usd=2.0, ts=TS))
    st = _fresh()
    monkeypatch.setattr(g, "_USAGE_FILE", st)
    monkeypatch.setattr(g, "_data_root", lambda: str(tmp_path))
    r = g._usage_file_agg()
    assert r["lines"] == 1 and r["cost_usd"] == 2.0
    assert st["lines"] == 1
