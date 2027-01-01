"""Extracted from gama_harness (gama_cache_stats); live harness context resolved at call time."""


def cache_stats(harness, args=None):
    """CORE_E_CACHE_STATS_V1: read-only view of semantic cache (no changes)."""
    h = harness
    DATA_DIR = h.DATA_DIR
    _EC_STATS = h._EC_STATS
    _USAGE = h._USAGE
    _fmt_bytes = h._fmt_bytes
    _semcache_state = h._semcache_state
    json = h.json
    os = h.os
    time = h.time
    urllib = h.urllib
    out = {"ok": True,
           "enabled": str(os.environ.get("GAMA_SEMCACHE", "1")).strip().lower() in ("1", "true", "on", "yes")}
    try:
        SC, dbp, ttl, thr, mx = _semcache_state()
    except Exception as e:
        return {"ok": False, "err": "cache_stats: %s" % str(e)[:200]}
    out.update({"db": dbp, "ttl_s": ttl, "threshold": thr, "max": mx})
    # PREFIX_CACHE_REPORT_V1 (2026-11-18): provajder-side prefix kes; istorija iz token_ledger DB.
    try:
        import sqlite3 as _sq
        _lp = os.path.join(DATA_DIR, "_token_ledger.db")
        _hit = _miss = _calls = 0
        if os.path.exists(_lp):
            _c = _sq.connect("file:" + _lp + "?mode=ro", uri=True, timeout=4)
            try:
                _r = _c.execute("SELECT COALESCE(SUM(cache_hit_tokens),0),"
                                " COALESCE(SUM(prompt_tokens),0), COUNT(*) FROM token_ledger").fetchone()
                _hit, _pt, _calls = int(_r[0] or 0), int(_r[1] or 0), int(_r[2] or 0)
                _miss = max(0, _pt - _hit)
            finally:
                _c.close()
        if not _calls:
            _hit = int(_USAGE.get("cache_hit_tokens") or 0)
            _miss = int(_USAGE.get("cache_miss") or 0)
            _calls = int(_USAGE.get("calls") or 0)
        out["prefix_cache"] = {"hit_tokens": _hit, "miss_tokens": _miss,
                               "hit_ratio_pct": round(100.0 * _hit / max(1, _hit + _miss), 1),
                               "tracked_calls": _calls, "source": "token_ledger"}
    except Exception:
        pass
    try:  # EXACT_CACHE_REPORT_V1
        _ex_rows = None
        try:
            import sqlite3 as _sq2
            _xp = os.path.join(DATA_DIR, "_exact_cache.db")
            if os.path.exists(_xp):
                _c2 = _sq2.connect("file:" + _xp + "?mode=ro", uri=True, timeout=4)
                try:
                    _ex_rows = int(_c2.execute("SELECT COUNT(*) FROM exact_cache").fetchone()[0])
                finally:
                    _c2.close()
        except Exception:
            _ex_rows = None
        out["exact_cache"] = {"lookups": int((_EC_STATS or {}).get("lookups") or 0),
                              "hits": int((_EC_STATS or {}).get("hits") or 0),
                              "rows": _ex_rows}
    except Exception:
        pass
    if not dbp or not os.path.exists(dbp):
        out.update({"exists": False, "rows": 0, "expired": 0, "global_rows": 0, "sid_rows": 0,
                    "size_bytes": 0, "size_human": "0 B"})
        return out
    try:
        size = int(os.path.getsize(dbp))
    except Exception:
        size = 0
    out.update({"exists": True, "size_bytes": size, "size_human": _fmt_bytes(size),
                "rows": 0, "expired": 0, "global_rows": 0, "sid_rows": 0})
    try:
        import sqlite3
        _uri = "file:" + urllib.parse.quote(dbp) + "?mode=ro"
        c = sqlite3.connect(_uri, uri=True, timeout=5)
        try:
            try:
                rows = int(c.execute("SELECT COUNT(*) FROM sc").fetchone()[0])
            except Exception:
                out["note"] = "tabela sc ne postoji"
                return out
            now = time.time()
            try:
                expired = int(c.execute("SELECT COUNT(*) FROM sc WHERE ts < ?", (now - ttl,)).fetchone()[0]) if ttl > 0 else 0
            except Exception:
                expired = 0
            try:
                sid_rows = int(c.execute("SELECT COUNT(*) FROM sc WHERE sid IS NOT NULL AND sid != ''").fetchone()[0])
            except Exception:
                sid_rows = 0
            out.update({"rows": rows, "expired": expired, "sid_rows": sid_rows,
                        "global_rows": max(0, rows - sid_rows)})
        finally:
            try:
                c.close()
            except Exception:
                pass
    except Exception as e:
        out.update({"ok": False, "err": "cache_stats db: %s" % str(e)[:200]})
        return out
    try:
        _sf = os.path.join(os.path.dirname(dbp) or ".", "_semcache_stats.json")
        if os.path.exists(_sf):
            with open(_sf, encoding="utf-8") as _f:
                _st = json.load(_f) or {}
            if isinstance(_st, dict) and any(k in _st for k in ("hits", "misses", "puts")):
                out["counters"] = {k: _st.get(k) for k in
                                   ("hits", "misses", "puts", "put_skip", "empty", "embed_err",
                                    "neg_guard", "updated") if k in _st}
                out["counters"]["source"] = _sf
    except Exception:
        pass
    return out


