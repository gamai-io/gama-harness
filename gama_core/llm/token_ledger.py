"""Extracted from gama_harness (gama_token_ledger); live harness context resolved at call time."""


def tl_timeout(harness, env_name, default):
    """TOKEN_LEDGER_NONBLOCK_V1: bounded lock/SQLite timeout (nikad globalni deadlock)."""
    h = harness
    os = h.os
    try:
        return max(0.02, float(os.environ.get(env_name, str(default)) or default))
    except Exception:
        return float(default)


def data_root(harness, ):
    """GAMA_DATA_DIR_V1: persistent state root (defaults to WORKDIR; Docker sets /data)."""
    h = harness
    return str(getattr(h, "DATA_DIR", None) or getattr(h, "WORKDIR", None) or "workspace")


def tl_db_path(harness, ):
    h = harness
    _TL_DB_PATH = h._TL_DB_PATH
    _data_root = getattr(h, "_data_root", None)
    os = h.os
    if _TL_DB_PATH["val"]:
        return _TL_DB_PATH["val"]
    _p = str(os.environ.get("GAMA_TOKEN_LEDGER_DB") or "").strip()
    if not _p:
        if callable(_data_root):
            _dr = _data_root()
        else:
            _dr = (getattr(h, "DATA_DIR", None) or getattr(h, "WORKDIR", None) or "workspace")
        _p = os.path.join(str(_dr), "_token_ledger.db")
    _TL_DB_PATH["val"] = _p
    return _p


def tl_conn(harness, ):
    """Lazy SQLite konekcija (WAL, thread-safe). None = fail-open na in-memory."""
    h = harness
    _TL_CONN = h._TL_CONN
    _TL_LOCK = h._TL_LOCK
    _tl_db_path = h._tl_db_path
    _tl_timeout = h._tl_timeout
    os = h.os
    if _TL_CONN.get("tried"):
        return _TL_CONN.get("val") if _TL_CONN.get("ok") else None
    if not _TL_LOCK.acquire(timeout=_tl_timeout("GAMA_TL_LOCK_TIMEOUT_S", 2.0)):
        # fail-open na in-memory umjesto da blokiramo LLM/health tok.
        return _TL_CONN.get("val") if _TL_CONN.get("ok") else None
    try:
        if _TL_CONN.get("tried"):
            return _TL_CONN.get("val") if _TL_CONN.get("ok") else None
        _TL_CONN["tried"] = True
        try:
            import sqlite3
            _p = _tl_db_path()
            _d = os.path.dirname(_p)
            if _d:
                try:
                    os.makedirs(_d, exist_ok=True)
                except Exception:
                    pass
            _c = sqlite3.connect(_p, timeout=1.0, check_same_thread=False)
            _c.execute("PRAGMA busy_timeout=1000")
            _c.execute("PRAGMA journal_mode=WAL")
            _c.execute("PRAGMA synchronous=NORMAL")
            _c.execute(
                "CREATE TABLE IF NOT EXISTS token_ledger ("
                " id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, sid TEXT, engine TEXT,"
                " tier TEXT, route TEXT, tools_sent INTEGER, schema_bytes INTEGER,"
                " schema_tokens_est INTEGER, baseline_schema_tokens INTEGER,"
                " prompt_tokens INTEGER, completion_tokens INTEGER, cache_hit_tokens INTEGER DEFAULT 0,"
                " phase TEXT, model TEXT,"
                " shortcircuit INTEGER, cache_hit INTEGER, saved_tokens INTEGER,"
                " cache_creation_tokens INTEGER DEFAULT 0, cache_read_tokens INTEGER DEFAULT 0,"
                " cache_key TEXT DEFAULT '')")
            try:
                _cols = {r[1] for r in _c.execute("PRAGMA table_info(token_ledger)").fetchall()}
                if "cache_hit_tokens" not in _cols:
                    _c.execute("ALTER TABLE token_ledger ADD COLUMN cache_hit_tokens INTEGER DEFAULT 0")
                if "phase" not in _cols:
                    _c.execute("ALTER TABLE token_ledger ADD COLUMN phase TEXT")
                if "cache_creation_tokens" not in _cols:
                    _c.execute("ALTER TABLE token_ledger ADD COLUMN cache_creation_tokens INTEGER DEFAULT 0")
                if "cache_read_tokens" not in _cols:
                    _c.execute("ALTER TABLE token_ledger ADD COLUMN cache_read_tokens INTEGER DEFAULT 0")
                if "cache_key" not in _cols:
                    _c.execute("ALTER TABLE token_ledger ADD COLUMN cache_key TEXT DEFAULT ''")
            except Exception:
                pass
            _c.execute("CREATE INDEX IF NOT EXISTS idx_tl_ts ON token_ledger(ts)")
            _c.commit()
            _TL_CONN["val"] = _c
            _TL_CONN["ok"] = True
            return _c
        except Exception:
            _TL_CONN["val"] = None
            _TL_CONN["ok"] = False
            return None
    finally:
        try:
            _TL_LOCK.release()
        except Exception:
            pass


def tl_baseline_schema_tokens(harness, ):
    """Cache once: (bytes of all schemas)/4 = how much the full tool prompt would cost."""
    h = harness
    _TL_BASELINE = h._TL_BASELINE
    _sc_schema_bytes_total = h._sc_schema_bytes_total
    all_tools = h.all_tools
    json = h.json
    time = h.time
    _now = time.time()
    if _TL_BASELINE["val"] is not None and (_now - float(_TL_BASELINE["ts"] or 0.0)) < 3600:
        return int(_TL_BASELINE["val"])
    _val = None
    try:
        _b = sum(len(json.dumps(t, ensure_ascii=False)) for t in all_tools())
        _val = int(_b / 4)
    except Exception:
        try:
            _val = int(_sc_schema_bytes_total() / 4)
        except Exception:
            _val = int(_TL_BASELINE.get("val") or 0)
    _TL_BASELINE["ts"] = _now
    _TL_BASELINE["val"] = int(_val or 0)
    return int(_val or 0)


def tl_schema_bytes_of(harness, tools):
    """Bytes of actually sent schemas; cache by name signature (same set = same bytes)."""
    h = harness
    _TL_SIG_CACHE = h._TL_SIG_CACHE
    hashlib = h.hashlib
    json = h.json
    try:
        _tl = list(tools or [])
        _sig = hashlib.sha256("|".join(
            str((t.get("function") or {}).get("name") or "") for t in _tl
        ).encode("utf-8", "replace")).hexdigest()
        _hit = _TL_SIG_CACHE.get(_sig)
        if _hit is not None:
            return int(_hit)
        _val = int(sum(len(json.dumps(t, ensure_ascii=False)) for t in _tl))
        if len(_TL_SIG_CACHE) < 256:
            _TL_SIG_CACHE[_sig] = _val
        return _val
    except Exception:
        try:
            return int(sum(len(json.dumps(t, ensure_ascii=False)) for t in (tools or [])))
        except Exception:
            return 0


def token_ledger_record(harness, sid=None, engine="", tier="", route="", tools_sent=0,
                         schema_bytes=0, prompt_tokens=0, completion_tokens=0,
                         model="", shortcircuit=0, cache_hit=0, cache_hit_tokens=0, phase="",
                         cache_creation_tokens=0, cache_read_tokens=0, cache_key=""):
    """Write one row to the ledger. Fail-open: SQLite error does not crash the call."""
    h = harness
    _TL_LOCK = h._TL_LOCK
    _TL_MEM = h._TL_MEM
    _TL_MEM_LOCK = h._TL_MEM_LOCK
    _TL_STATS_CACHE = h._TL_STATS_CACHE
    _tl_baseline_schema_tokens = h._tl_baseline_schema_tokens
    _tl_conn = h._tl_conn
    _tl_timeout = h._tl_timeout
    time = h.time
    try:
        _pt = int(prompt_tokens or 0)
        _ct = int(completion_tokens or 0)
        _sc = 1 if shortcircuit else 0
        _baseline = _tl_baseline_schema_tokens()
        _schema_tok = int(int(schema_bytes or 0) / 4)
        if _sc:
            _saved = int(_baseline) + 2000
        else:
            _saved = max(0, int(_baseline) - int(_schema_tok))
        _row = {
            "ts": round(time.time(), 3),
            "sid": str(sid or ""),
            "engine": str(engine or ""),
            "tier": str(tier or ""),
            "route": str(route or ""),
            "tools_sent": int(tools_sent or 0),
            "schema_bytes": int(schema_bytes or 0),
            "schema_tokens_est": int(_schema_tok),
            "baseline_schema_tokens": int(_baseline),
            "prompt_tokens": _pt,
            "completion_tokens": _ct,
            "model": str(model or ""),
            "shortcircuit": _sc,
            "cache_hit": 1 if cache_hit else 0,
            "cache_hit_tokens": int(cache_hit_tokens or 0),
            "phase": str(phase or ""),
            "saved_tokens": int(_saved),
            "cache_creation_tokens": int(cache_creation_tokens or 0),
            "cache_read_tokens": int(cache_read_tokens or 0),
            "cache_key": str(cache_key or ""),
        }
        if _TL_MEM_LOCK.acquire(timeout=_tl_timeout("GAMA_TL_MEM_LOCK_S", 0.1)):
            try:
                _TL_MEM["rows"] += 1
                _TL_MEM["prompt"] += _pt
                _TL_MEM["completion"] += _ct
                _TL_MEM["saved"] += int(_saved)
                _TL_MEM["schema_tokens"] += int(_schema_tok)
                _TL_MEM["shortcircuits"] += _sc
                _TL_MEM["cache_hits"] += int(_row["cache_hit"])
                _TL_MEM["cache_read_tokens"] = int(_TL_MEM.get("cache_read_tokens") or 0) + int(_row["cache_read_tokens"])
                _TL_MEM["cache_creation_tokens"] = int(_TL_MEM.get("cache_creation_tokens") or 0) + int(_row["cache_creation_tokens"])
            finally:
                try:
                    _TL_MEM_LOCK.release()
                except Exception:
                    pass
        _c = _tl_conn()
        if _c is None:
            return _row
        _cols = ("ts", "sid", "engine", "tier", "route", "tools_sent", "schema_bytes",
                 "schema_tokens_est", "baseline_schema_tokens", "prompt_tokens",
                 "completion_tokens", "model", "shortcircuit", "cache_hit", "cache_hit_tokens",
                 "phase", "saved_tokens")
        _cols_new = _cols + ("cache_creation_tokens", "cache_read_tokens", "cache_key")
        _sql = "INSERT INTO token_ledger (%s) VALUES (%s)" % (
            ",".join(_cols_new), ",".join("?" for _ in _cols_new))
        _sql_legacy = "INSERT INTO token_ledger (%s) VALUES (%s)" % (
            ",".join(_cols), ",".join("?" for _ in _cols))
        # lock zauzet (zaglavljen disk/SQLite), LLM poziv se NE blokira.
        if not _TL_LOCK.acquire(timeout=_tl_timeout("GAMA_TL_LOCK_TIMEOUT_S", 2.0)):
            return _row
        try:
            try:
                _c.execute(_sql, tuple(_row[k] for k in _cols_new))
            except Exception:
                # legacy/fake DB schema without new columns -> insert legacy columns
                try:
                    _c.rollback()
                except Exception:
                    pass
                _c.execute(_sql_legacy, tuple(_row[k] for k in _cols))
            _c.commit()
            _TL_STATS_CACHE["ts"] = 0.0
        except Exception:
            try:
                _c.rollback()
            except Exception:
                pass
        finally:
            try:
                _TL_LOCK.release()
            except Exception:
                pass
        return _row
    except Exception:
        return None


def token_ledger_stats(harness, ):
    """Aggregate from DB (or in-memory fallback). 2s cache so /metrics doesn't hit SQLite."""
    h = harness
    _TL_MEM = h._TL_MEM
    _TL_STATS_CACHE = h._TL_STATS_CACHE
    _call_with_timeout = h._call_with_timeout
    _tl_db_path = h._tl_db_path
    _tl_timeout = h._tl_timeout
    os = h.os
    time = h.time
    _now = time.time()
    _cached = _TL_STATS_CACHE.get("val")
    if _cached is not None and (_now - float(_TL_STATS_CACHE.get("ts") or 0.0)) < 2.0:
        return dict(_cached)
    _out = None
    # TOKEN_LEDGER_NONBLOCK_V1: /health ne smije cekati _TL_LOCK; citaj iz zasebne
    # short-lived SQLite connections with bounded timeout (daemon thread + join).
    _p = _tl_db_path()
    if _p and os.path.exists(_p):
        def _tl_query():
            import sqlite3 as _sq
            _cc = _sq.connect(_p, timeout=0.3)
            try:
                _cc.execute("PRAGMA busy_timeout=300")
                return _cc.execute(
                    "SELECT COUNT(*), COALESCE(SUM(prompt_tokens),0),"
                    " COALESCE(SUM(completion_tokens),0), COALESCE(SUM(saved_tokens),0),"
                    " COALESCE(SUM(cache_hit_tokens),0),"
                    " COALESCE(AVG(schema_tokens_est),0), COALESCE(SUM(shortcircuit),0),"
                    " COALESCE(SUM(cache_hit),0) FROM token_ledger").fetchone()
            finally:
                try:
                    _cc.close()
                except Exception:
                    pass
        try:
            _r = _call_with_timeout(_tl_query, _tl_timeout("GAMA_TL_STATS_TIMEOUT_S", 0.4), default=None)
        except Exception:
            _r = None
        if _r is not None:
            try:
                _out = {
                    "rows": int(_r[0] or 0),
                    "prompt_tokens": int(_r[1] or 0),
                    "completion_tokens": int(_r[2] or 0),
                    "saved_tokens": int(_r[3] or 0),
                    "cache_hit_tokens": int(_r[4] or 0),
                    "schema_tokens_avg": round(float(_r[5] or 0.0), 2),
                    "shortcircuits": int(_r[6] or 0),
                    "cache_hits": int(_r[7] or 0),
                }
            except Exception:
                _out = None
    if _out is None:
        try:
            _mem = dict(_TL_MEM)
        except Exception:
            _mem = {}
        _rows = int(_mem.get("rows") or 0)
        _out = {
            "rows": _rows,
            "prompt_tokens": int(_mem.get("prompt") or 0),
            "completion_tokens": int(_mem.get("completion") or 0),
            "saved_tokens": int(_mem.get("saved") or 0),
            "schema_tokens_avg": (round(float(_mem.get("schema_tokens") or 0) / _rows, 2) if _rows else 0.0),
            "shortcircuits": int(_mem.get("shortcircuits") or 0),
            "cache_hits": int(_mem.get("cache_hits") or 0),
        }
    _TL_STATS_CACHE["ts"] = _now
    _TL_STATS_CACHE["val"] = dict(_out)
    return _out


def token_ledger_cache_totals(harness, ):
    """Additive cache telemetry totals; fail-open zeros (keeps stats dict shape unchanged)."""
    h = harness
    out = {"cache_read_tokens": 0, "cache_creation_tokens": 0,
           "cache_hit_tokens": 0, "prompt_tokens": 0}
    try:
        _mem = getattr(h, "_TL_MEM", None)
        if isinstance(_mem, dict):
            out["cache_read_tokens"] = int(_mem.get("cache_read_tokens") or 0)
            out["cache_creation_tokens"] = int(_mem.get("cache_creation_tokens") or 0)
    except Exception:
        pass
    try:
        _path_fn = getattr(h, "_tl_db_path", None)
        _timeout_fn = getattr(h, "_tl_timeout", None)
        _cwt = getattr(h, "_call_with_timeout", None)
        _os = getattr(h, "os", None)
        _p = _path_fn() if callable(_path_fn) else ""
        if _p and _os is not None and _os.path.exists(_p):
            def _q():
                import sqlite3 as _sq
                _cc = _sq.connect(_p, timeout=0.3)
                try:
                    _cc.execute("PRAGMA busy_timeout=300")
                    return _cc.execute(
                        "SELECT COALESCE(SUM(cache_read_tokens),0),"
                        " COALESCE(SUM(cache_creation_tokens),0),"
                        " COALESCE(SUM(cache_hit_tokens),0),"
                        " COALESCE(SUM(prompt_tokens),0) FROM token_ledger").fetchone()
                finally:
                    try:
                        _cc.close()
                    except Exception:
                        pass
            _to = _timeout_fn("GAMA_TL_STATS_TIMEOUT_S", 0.4) if callable(_timeout_fn) else 0.4
            _r = _cwt(_q, _to, default=None) if callable(_cwt) else _q()
            if _r is not None:
                out["cache_read_tokens"] = int(_r[0] or 0)
                out["cache_creation_tokens"] = int(_r[1] or 0)
                out["cache_hit_tokens"] = int(_r[2] or 0)
                out["prompt_tokens"] = int(_r[3] or 0)
    except Exception:
        pass
    return out


def token_metrics_values(harness, ):
    """All token metrics in one place (for /metrics and /health)."""
    h = harness
    _call_with_timeout = h._call_with_timeout
    _subagent_spend_snapshot = h._subagent_spend_snapshot
    _token_ledger_stats = h._token_ledger_stats
    _s = _token_ledger_stats()
    _saved = int(_s.get("saved_tokens") or 0)
    _prompt = int(_s.get("prompt_tokens") or 0)
    _completion = int(_s.get("completion_tokens") or 0)
    _den = _saved + _prompt
    _pct = round((float(_saved) * 100.0 / float(_den)), 3) if _den > 0 else 0.0
    try:
        _ct = token_ledger_cache_totals(h)
    except Exception:
        _ct = {}
    _cr_tok = int(_s.get("cache_read_tokens") or _ct.get("cache_read_tokens") or 0)
    _cc_tok = int(_s.get("cache_creation_tokens") or _ct.get("cache_creation_tokens") or 0)
    _hit_pct_tok = int(_s.get("cache_hit_tokens") or _ct.get("cache_hit_tokens") or _cr_tok or 0)
    _pt_pct_tok = int(_s.get("prompt_tokens") or _ct.get("prompt_tokens") or 0)
    _cache_pct = round(100.0 * float(_hit_pct_tok) / float(_pt_pct_tok), 2) if _pt_pct_tok > 0 else 0.0
    _out = {
        "gama_tokens_saved_total": _saved,
        "gama_tokens_prompt_total": _prompt,
        "gama_tokens_completion_total": _completion,
        "gama_schema_tokens_avg": float(_s.get("schema_tokens_avg") or 0.0),
        "gama_shortcircuits_total": int(_s.get("shortcircuits") or 0),
        "gama_cache_hits_total": int(_s.get("cache_hits") or 0),
        "gama_tokens_saved_pct": _pct,
        "rows": int(_s.get("rows") or 0),
        "gama_cache_hit_tokens_total": int(_s.get("cache_hit_tokens") or 0),
        "gama_cache_hit_rate": (round(float(int(_s.get("cache_hit_tokens") or 0)) / float(_prompt), 4)
                                if _prompt > 0 else 0.0),
        "gama_cache_read_tokens_total": _cr_tok,
        "gama_cache_creation_tokens_total": _cc_tok,
        "gama_prompt_cache_hit_pct": _cache_pct,
    }
    try:
        _ss = _subagent_spend_snapshot()
        _out["gama_subagent_calls_total"] = int(_ss.get("calls") or 0)
        _out["gama_subagent_tokens_total"] = int(_ss.get("tokens") or 0)
        _out["gama_subagent_cost_usd_total"] = float(_ss.get("cost_usd") or 0.0)
    except Exception:
        pass
    try:
        import gama_byte_cache as _BC
        _bs = _call_with_timeout(lambda: _BC.stats(), 0.3, default={}) or {}
        _b = _bs.get("runtime", {})
        _out["gama_byte_cache_lookups_total"] = int(_b.get("lookups", 0))
        _out["gama_byte_cache_hits_total"] = int(_b.get("hits", 0))
        _out["gama_byte_cache_model_reject_total"] = int(_b.get("model_reject", 0))
    except Exception:
        pass
    try:
        import gama_ocr_router as _ORs
        _os = _ORs.stats()
        _out["gama_ocr_calls_total"] = int(_os.get("calls", 0))
        _out["gama_ocr_fallback_total"] = int(_os.get("fallback", 0))
        _out["gama_ocr_vlm_fail_total"] = int(_os.get("vlm_fail", 0))
        _out["gama_ocr_fallback_rate"] = float(_os.get("fallback_rate", 0.0))
    except Exception:
        pass
    return _out


def llm_ctx_set_tl(harness, tools_n=None, schema_bytes=None, engine=None, tier=None, route=None, sid=None, phase=None):
    """Postavi TOKEN_LEDGER kontekst za tekuci LLM poziv (thread-local)."""
    h = harness
    _LLM_CTX = h._LLM_CTX
    try:
        if tools_n is not None:
            _LLM_CTX.tl_tools_n = int(tools_n)
        if schema_bytes is not None:
            _LLM_CTX.tl_schema_bytes = int(schema_bytes)
        if engine is not None:
            _LLM_CTX.tl_engine = str(engine)
        if tier is not None:
            _LLM_CTX.tl_tier = str(tier)
        if route is not None:
            _LLM_CTX.tl_route = str(route)
        if sid is not None:
            _LLM_CTX.tl_sid = str(sid)
        if phase is not None:
            _LLM_CTX.tl_phase = str(phase)
    except Exception:
        pass


def llm_ctx_get(harness, k, d=None):
    h = harness
    _LLM_CTX = h._LLM_CTX
    try:
        return getattr(_LLM_CTX, k, d)
    except Exception:
        return d


def llm_ctx_set(harness, request_id=None, sid=None, source=None):
    h = harness
    _LLM_CTX = h._LLM_CTX
    try:
        if request_id is not None:
            _LLM_CTX.request_id = str(request_id)
        if sid is not None:
            _LLM_CTX.sid = str(sid)
        if source is not None:
            _LLM_CTX.source = str(source)
    except Exception:
        pass


