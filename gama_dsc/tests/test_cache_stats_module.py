"""Offline characterization tests for gama_cache_stats.cache_stats and harness wrapper g._cache_stats.

Note: the module takes `args` but ignores it, reads no usage JSON file and does no
urllib fetch (urllib.parse.quote only); tests characterize the real behavior.
"""
import json
import os
import sqlite3
import time
import types
import urllib.parse

import gama_cache_stats as mod


def _ns(tmp_path, state=None, usage=None, ec=None):
    dbp = str(tmp_path / "sc.db")
    ns = types.SimpleNamespace(
        DATA_DIR=str(tmp_path),
        _EC_STATS=ec if ec is not None else {},
        _USAGE=usage if usage is not None else {},
        _fmt_bytes=lambda n: "%d B" % n,
        _semcache_state=(lambda: state) if state is not None else (lambda: (None, dbp, 100, 0.9, 50)),
        json=json, os=os, time=time, urllib=urllib,
    )
    return ns, dbp


def _mkdb(path, rows):
    c = sqlite3.connect(path)
    c.execute("CREATE TABLE sc (sid TEXT, ts REAL)")
    c.executemany("INSERT INTO sc VALUES (?,?)", rows)
    c.commit()
    c.close()


def test_state_error(tmp_path, monkeypatch):
    ns, _ = _ns(tmp_path)

    def boom():
        raise RuntimeError("x" * 500)
    ns._semcache_state = boom
    r = mod.cache_stats(ns)
    assert r["ok"] is False
    assert r["err"].startswith("cache_stats: ")
    assert len(r["err"]) == len("cache_stats: ") + 200


def test_enabled_env_modes(tmp_path, monkeypatch):
    ns, _ = _ns(tmp_path)
    for v, exp in (("1", True), ("TRUE", True), (" on ", True), ("yes", True), ("0", False), ("off", False), ("", False)):
        monkeypatch.setenv("GAMA_SEMCACHE", v)
        assert mod.cache_stats(ns)["enabled"] is exp
    monkeypatch.delenv("GAMA_SEMCACHE")
    assert mod.cache_stats(ns)["enabled"] is True


def test_args_ignored(tmp_path):
    ns, _ = _ns(tmp_path)
    assert mod.cache_stats(ns, args={"bogus": 1}) == mod.cache_stats(ns, args=None)
    assert mod.cache_stats(ns, "garbage") == mod.cache_stats(ns)


def test_missing_db(tmp_path):
    ns, dbp = _ns(tmp_path)
    r = mod.cache_stats(ns)
    assert r["ok"] is True and r["exists"] is False
    assert r["db"] == dbp and r["ttl_s"] == 100 and r["threshold"] == 0.9 and r["max"] == 50
    assert (r["rows"], r["expired"], r["global_rows"], r["sid_rows"], r["size_bytes"]) == (0, 0, 0, 0, 0)
    assert r["size_human"] == "0 B"


def test_empty_db_path(tmp_path):
    ns, _ = _ns(tmp_path, state=(None, "", 10, 0.5, 5))
    r = mod.cache_stats(ns)
    assert r["exists"] is False and r["db"] == ""


def test_db_counts(tmp_path):
    ns, dbp = _ns(tmp_path)
    now = time.time()
    _mkdb(dbp, [("a", now), ("b", now - 1000), ("", now - 1000), (None, now)])
    r = mod.cache_stats(ns)
    assert r["ok"] is True and r["exists"] is True
    assert r["rows"] == 4 and r["expired"] == 2
    assert r["sid_rows"] == 2 and r["global_rows"] == 2
    assert r["size_bytes"] == os.path.getsize(dbp)
    assert r["size_human"] == "%d B" % r["size_bytes"]


def test_ttl_zero_no_expired(tmp_path):
    ns, dbp = _ns(tmp_path, state=(None, str(tmp_path / "sc.db"), 0, 0.9, 5))
    _mkdb(dbp, [("a", 1.0)])
    r = mod.cache_stats(ns)
    assert r["expired"] == 0 and r["rows"] == 1


def test_no_sc_table(tmp_path):
    ns, dbp = _ns(tmp_path)
    c = sqlite3.connect(dbp)
    c.execute("CREATE TABLE other (x)")
    c.commit()
    c.close()
    r = mod.cache_stats(ns)
    assert r["ok"] is True and r["note"] == "tabela sc ne postoji" and r["rows"] == 0


def test_corrupt_db(tmp_path):
    ns, dbp = _ns(tmp_path)
    with open(dbp, "wb") as f:
        f.write(b"not a sqlite database" * 100)
    r = mod.cache_stats(ns)
    # corrupt file: COUNT fails -> treated as missing table
    assert r["exists"] is True
    assert r.get("note") == "tabela sc ne postoji" or r["ok"] is False


def test_path_with_special_chars_quoted(tmp_path):
    d = tmp_path / "sp ace#x"
    d.mkdir()
    dbp = str(d / "sc.db")
    ns, _ = _ns(tmp_path, state=(None, dbp, 100, 0.9, 5))
    _mkdb(dbp, [("a", time.time())])
    r = mod.cache_stats(ns)
    assert r["ok"] is True and r["rows"] == 1


def test_getsize_failure(tmp_path, monkeypatch):
    ns, dbp = _ns(tmp_path)
    _mkdb(dbp, [("a", time.time())])
    real = os.path.getsize

    def bad(p):
        raise OSError("no")
    fake_os = types.SimpleNamespace(environ=os.environ, path=types.SimpleNamespace(
        join=os.path.join, exists=os.path.exists, getsize=bad, dirname=os.path.dirname))
    ns.os = fake_os
    r = mod.cache_stats(ns)
    assert r["size_bytes"] == 0 and r["rows"] == 1
    assert real(dbp) > 0


def test_counters_file(tmp_path):
    ns, dbp = _ns(tmp_path)
    _mkdb(dbp, [("a", time.time())])
    sf = tmp_path / "_semcache_stats.json"
    sf.write_text(json.dumps({"hits": 3, "misses": 1, "puts": 2, "junk": 9, "updated": "t"}))
    r = mod.cache_stats(ns)
    assert r["counters"] == {"hits": 3, "misses": 1, "puts": 2, "updated": "t", "source": str(sf)}


def test_counters_file_variants(tmp_path):
    ns, dbp = _ns(tmp_path)
    _mkdb(dbp, [("a", time.time())])
    sf = tmp_path / "_semcache_stats.json"
    sf.write_text("{corrupt")
    assert "counters" not in mod.cache_stats(ns)
    sf.write_text(json.dumps({"other": 1}))
    assert "counters" not in mod.cache_stats(ns)
    sf.write_text(json.dumps([1, 2]))
    assert "counters" not in mod.cache_stats(ns)
    sf.write_text("null")
    assert "counters" not in mod.cache_stats(ns)


def test_prefix_cache_from_usage(tmp_path):
    ns, _ = _ns(tmp_path, usage={"cache_hit_tokens": 30, "cache_miss": 70, "calls": 5})
    r = mod.cache_stats(ns)
    assert r["prefix_cache"] == {"hit_tokens": 30, "miss_tokens": 70, "hit_ratio_pct": 30.0,
                                 "tracked_calls": 5, "source": "token_ledger"}


def test_prefix_cache_empty_usage(tmp_path):
    ns, _ = _ns(tmp_path)
    r = mod.cache_stats(ns)
    assert r["prefix_cache"]["hit_ratio_pct"] == 0.0 and r["prefix_cache"]["tracked_calls"] == 0


def test_prefix_cache_from_ledger(tmp_path):
    ns, _ = _ns(tmp_path, usage={"calls": 99})
    c = sqlite3.connect(str(tmp_path / "_token_ledger.db"))
    c.execute("CREATE TABLE token_ledger (cache_hit_tokens INT, prompt_tokens INT)")
    c.executemany("INSERT INTO token_ledger VALUES (?,?)", [(10, 40), (None, 60)])
    c.commit()
    c.close()
    r = mod.cache_stats(ns)
    assert r["prefix_cache"] == {"hit_tokens": 10, "miss_tokens": 90, "hit_ratio_pct": 10.0,
                                 "tracked_calls": 2, "source": "token_ledger"}


def test_prefix_cache_ledger_corrupt_omitted(tmp_path):
    ns, _ = _ns(tmp_path)
    (tmp_path / "_token_ledger.db").write_bytes(b"garbage" * 200)
    assert "prefix_cache" not in mod.cache_stats(ns)


def test_exact_cache(tmp_path):
    ns, _ = _ns(tmp_path, ec={"lookups": 7, "hits": 2})
    r = mod.cache_stats(ns)
    assert r["exact_cache"] == {"lookups": 7, "hits": 2, "rows": None}
    c = sqlite3.connect(str(tmp_path / "_exact_cache.db"))
    c.execute("CREATE TABLE exact_cache (k)")
    c.executemany("INSERT INTO exact_cache VALUES (?)", [(1,), (2,), (3,)])
    c.commit()
    c.close()
    assert mod.cache_stats(ns)["exact_cache"]["rows"] == 3


def test_exact_cache_none_stats_and_bad_db(tmp_path):
    ns, _ = _ns(tmp_path)
    ns._EC_STATS = None
    (tmp_path / "_exact_cache.db").write_bytes(b"junk" * 300)
    assert mod.cache_stats(ns)["exact_cache"] == {"lookups": 0, "hits": 0, "rows": None}


def test_wrapper_forwards_args(monkeypatch):
    import gama_harness as g
    seen = {}

    def fake(h, args=None):
        seen["h"], seen["args"] = h, args
        return {"ok": True, "fake": 1}
    monkeypatch.setattr(g, "_cache_stats_core", fake)
    assert g._cache_stats({"a": 1}) == {"ok": True, "fake": 1}
    assert seen["h"] is g and seen["args"] == {"a": 1}
    g._cache_stats()
    assert seen["args"] is None
