#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GAMA AUTO-ROUTER (GAMA_AUTO_ROUTER_V1) — štedljiv izbor modela bez LLM-a.

Redoslijed (tvrd, deterministički):
  1. deterministički short-circuit (matematika, status, PDV, SQL šifra, cache)
  2. lokalni model za jednostavne zadatke (klasifikacija, kratak odgovor)
  3. free/credit modeli dok ima dnevnog budžeta (najkvalitetniji, pa least-used)
  4. plaćeni modeli (DeepSeek je ZADNJI među plaćenima)
  5. pretplate (Claude/ChatGPT/Gemini) samo za najteže ili kad sve padne

Javni API:
  pick(task, ctx) -> model_id | None
  pick_detail(task, ctx) -> dict (model, tier, reason, fallback_chain, quota)
  claim(task, ctx) -> dict (pick + atomska rezervacija kvote; tvrdi stop)
  record_usage(model, tokens, cost) -> dict
  reserve(model, units=1) / release(model, units=1) -> dict
  record_failure(model, reason) -> dict
  status() -> dict

Bez mreže, bez LLM-a, stdlib + opcioni PyYAML. Greske su fail-open za čitanje
konfiguracije, a fail-closed za kvotu (ako SQLite padne, ruter ne šalje plaćeno).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sqlite3
import sys
import threading
import time
from datetime import date

MODULE = "GAMA_AUTO_ROUTER_V1"
DEFAULT_CONFIG = "/opt/gama-harness/models.yaml"
DEFAULT_DB = "/opt/gama-harness/_auto_router.db"
TIER_ORDER = {"free_credit": 0, "local": 1, "paid": 2, "subscription": 3}
VALID_TIERS = set(TIER_ORDER)

_CFG_LOCK = threading.RLock()
_CFG_CACHE = {"path": None, "mtime": None, "cfg": None}
_COOLDOWN = {}
_COOLDOWN_LOCK = threading.RLock()
_DB_STATE = {"ok": True, "err": None, "path": None}
_DB_LOCK = threading.RLock()

# --------------------------------------------------------------------------
# Minimalni ugrađeni config: ruter radi i ako models.yaml nestane.
# --------------------------------------------------------------------------
_BUILTIN = {
    "version": 1,
    "defaults": {"daily_limit": 500, "cooldown_s": 90, "context": 32768,
                 "quality": 50, "latency_ms": 1500, "capabilities": ["json"]},
    "settings": {"simple_max_chars": 600, "simple_max_complexity": 35,
                 "local_first": True, "free_tiers": ["free_credit", "local"],
                 "paid_tiers": ["paid"], "subscription_tiers": ["subscription"],
                 "deepseek_last": True, "hard_kinds": ["reasoning", "code_review"],
                 "subscription_kinds": ["code_review", "long_reasoning"],
                 "escalate_min_complexity": 92, "quality_slack": 4,
                 "paid_daily_cost_usd": 20.0, "fallback_model": "deepseek:deepseek-flash"},
    "models": [
        {"id": "internal:deterministic", "provider": "internal", "opencode_model": None,
         "tier": "free_credit", "price": {"in_per_1m": 0.0, "out_per_1m": 0.0},
         "daily_limit": 100000000, "quality": 100, "latency_ms": 1,
         "context": 1000000, "capabilities": ["math", "json", "status", "sql", "cache"],
         "enabled": True},
        {"id": "local:fallback", "provider": "lumi-l40",
         "opencode_model": "lumi-l40/lumi-9b", "tier": "local",
         "price": {"in_per_1m": 0.0, "out_per_1m": 0.0}, "daily_limit": 100000,
         "quality": 55, "latency_ms": 400, "context": 8192,
         "capabilities": ["tools", "json"], "enabled": True},
        {"id": "deepseek:deepseek-flash", "provider": "deepseek",
         "opencode_model": "deepseek/deepseek-flash", "tier": "paid",
         "price": {"in_per_1m": 0.28, "out_per_1m": 0.42}, "daily_limit": 5000,
         "daily_cost_usd": 20.0, "quality": 86, "latency_ms": 1300,
         "context": 131072, "capabilities": ["tools", "json", "long"],
         "deepseek_last": True, "enabled": True},
        {"id": "subscription:claude", "provider": "claude-code",
         "opencode_model": "claude-code/claude-sonnet-5-5", "tier": "subscription",
         "price": {"in_per_1m": 0.0, "out_per_1m": 0.0}, "daily_limit": 300,
         "quality": 96, "latency_ms": 6000, "context": 200000,
         "capabilities": ["tools", "json", "long", "reasoning", "code"],
         "enabled": True},
    ],
}


# --------------------------------------------------------------------------
# Konfiguracija
# --------------------------------------------------------------------------
def _config_path(path=None):
    return str(path or os.environ.get("GAMA_AUTO_ROUTER_MODELS") or DEFAULT_CONFIG)


def _db_path(path=None):
    return str(path or os.environ.get("GAMA_AUTO_ROUTER_DB") or DEFAULT_DB)


def _read_doc(path):
    """YAML prvo (PyYAML), pa JSON. Vraća dict ili baca."""
    with open(path, encoding="utf-8", errors="replace") as fh:
        raw = fh.read()
    try:
        import yaml  # type: ignore
        doc = yaml.safe_load(raw)
    except ImportError:
        doc = json.loads(raw)
    except Exception:
        doc = json.loads(raw)
    if not isinstance(doc, dict):
        raise ValueError("config root mora biti mapa")
    return doc


def _as_int(value, default=0):
    try:
        if value is None or value == "":
            return int(default)
        return int(value)
    except (TypeError, ValueError):
        return int(default)


def _as_float(value, default=None):
    try:
        if value is None or value == "":
            return default
        return float(value)
    except (TypeError, ValueError):
        return default


def _clamp(value, lo, hi):
    return max(lo, min(hi, value))


def _normalize_model(row, defaults, settings):
    if not isinstance(row, dict):
        return None
    mid = str(row.get("id") or "").strip()
    if not mid:
        return None
    tier = str(row.get("tier") or "paid").strip().lower()
    if tier not in VALID_TIERS:
        tier = "paid"
    price = row.get("price") if isinstance(row.get("price"), dict) else {}
    caps = row.get("capabilities")
    if not isinstance(caps, list):
        caps = defaults.get("capabilities") or ["json"]
    caps = sorted({str(c).strip().lower() for c in caps if str(c).strip()})
    affinity = row.get("affinity") if isinstance(row.get("affinity"), dict) else {}
    affinity = {str(k): _as_int(v, 0) for k, v in affinity.items()}
    provider = str(row.get("provider") or mid.split(":", 1)[0] or "unknown")
    deepseek_last = bool(row.get("deepseek_last"))
    if not deepseek_last and settings.get("deepseek_last", True):
        deepseek_last = ("deepseek" in mid.lower() or provider.lower() == "deepseek")
    return {
        "id": mid,
        "provider": provider,
        "opencode_model": row.get("opencode_model"),
        "tier": tier,
        "price_in": _as_float(price.get("in_per_1m"), None),
        "price_out": _as_float(price.get("out_per_1m"), None),
        "price": {"in_per_1m": _as_float(price.get("in_per_1m"), None),
                  "out_per_1m": _as_float(price.get("out_per_1m"), None)},
        "daily_limit": max(0, _as_int(row.get("daily_limit"), defaults.get("daily_limit", 500))),
        "daily_cost_usd": _as_float(row.get("daily_cost_usd"), defaults.get("daily_cost_usd")),
        "quality": _clamp(_as_int(row.get("quality"), defaults.get("quality", 50)), 0, 100),
        "latency_ms": max(0, _as_int(row.get("latency_ms"), defaults.get("latency_ms", 1500))),
        "context": max(0, _as_int(row.get("context"), defaults.get("context", 32768))),
        "capabilities": caps,
        "enabled": bool(row.get("enabled", True)),
        "deepseek_last": deepseek_last,
        "affinity": affinity,
        "raw": row,
    }


def _normalize_doc(doc, path="<builtin>"):
    defaults = doc.get("defaults") if isinstance(doc.get("defaults"), dict) else {}
    settings = doc.get("settings") if isinstance(doc.get("settings"), dict) else {}
    merged_settings = {
        "simple_max_chars": _as_int(settings.get("simple_max_chars"), 600),
        "simple_max_complexity": _as_int(settings.get("simple_max_complexity"), 35),
        "local_first": bool(settings.get("local_first", True)),
        "free_tiers": settings.get("free_tiers") or ["free_credit", "local"],
        "paid_tiers": settings.get("paid_tiers") or ["paid"],
        "subscription_tiers": settings.get("subscription_tiers") or ["subscription"],
        "deepseek_last": bool(settings.get("deepseek_last", True)),
        "hard_kinds": settings.get("hard_kinds") or ["reasoning", "code_review", "long_reasoning"],
        "subscription_kinds": settings.get("subscription_kinds") or ["code_review", "long_reasoning"],
        "escalate_min_complexity": _as_int(settings.get("escalate_min_complexity"), 92),
        "quality_slack": _clamp(_as_int(settings.get("quality_slack"), 4), 0, 20),
        "paid_daily_cost_usd": _as_float(settings.get("paid_daily_cost_usd"), 20.0),
        "fallback_model": settings.get("fallback_model") or "deepseek:deepseek-flash",
    }
    models = []
    for row in doc.get("models") or []:
        model = _normalize_model(row, defaults, merged_settings)
        if model:
            models.append(model)
    return {
        "version": _as_int(doc.get("version"), 1),
        "currency": str(doc.get("currency") or "USD"),
        "defaults": defaults,
        "settings": merged_settings,
        "models": models,
        "by_id": {m["id"]: m for m in models},
        "path": path,
    }


def load_models(path=None, force=False):
    """Učitaj i keširaj models.yaml (mtime). Nikad ne baca."""
    path = _config_path(path)
    try:
        mtime = os.path.getmtime(path)
    except OSError:
        mtime = None
    with _CFG_LOCK:
        if (not force and _CFG_CACHE["cfg"] is not None
                and _CFG_CACHE["path"] == path and _CFG_CACHE["mtime"] == mtime):
            return _CFG_CACHE["cfg"]
        try:
            if mtime is None:
                raise FileNotFoundError(path)
            cfg = _normalize_doc(_read_doc(path), path)
            if not cfg["models"]:
                raise ValueError("nema modela")
        except Exception as exc:  # fallback je namjera
            cfg = _normalize_doc(_BUILTIN, "<builtin>")
            cfg["load_error"] = "%s: %s" % (type(exc).__name__, exc)
        _CFG_CACHE.update({"path": path, "mtime": mtime, "cfg": cfg})
        return cfg


def _reset_cooldowns():
    """Test/CLI hook: isprazni in-memory cooldown-e."""
    with _COOLDOWN_LOCK:
        _COOLDOWN.clear()


def _reset_cache():
    """Test/CLI hook: isprazni config keš i cooldown-e."""
    with _CFG_LOCK:
        _CFG_CACHE.update({"path": None, "mtime": None, "cfg": None})
    _reset_cooldowns()


# --------------------------------------------------------------------------
# Klasifikacija zadatka (bez LLM-a)
# --------------------------------------------------------------------------
def _fold(text):
    return (str(text or "").replace("č", "c").replace("ć", "c")
            .replace("š", "s").replace("ž", "z").replace("đ", "d"))


_MATH_ONLY = re.compile(
    r"^\s*(?:(?:koliko\s+je|izracunaj|izračunaj|compute|calculate|zbroj|=)\s*:?\s*)?"
    r"[-+*/().\d\s%^×÷]+\s*$", re.I)
_MATH_HAS_DIGIT = re.compile(r"\d")
_MATH_HAS_OP = re.compile(r"[+\-*/^×÷%]")
_STATUS = re.compile(
    r"^\s*(?:gama\s+)?(?:status|health|ping|uptime|verzija|version|whoami|"
    r"koji\s+je\s+status|stanje\s+sistema)\b", re.I)
_PDV = re.compile(r"\bpdv\b", re.I)
_SQL_LOOKUP = re.compile(
    r"(?:\b(?:sifra|šifra|sifmat)\b\s*[:#-]?\s*\d{2,})|"
    r"^\s*(?:koja\s+je\s+)?(?:cijena|stanje|zaliha|lager)\s+(?:za\s+)?"
    r"(?:sifru|šifru|artikal|artikla)?\s*\d{2,}\s*$", re.I)
_SQL_HINT = re.compile(r"\b(vp2026|mp2026|kupdob|konto|kontni|vkalk|kustavke)\b", re.I)

_CODE = re.compile(
    r"\b(kod|code|funkcij|function|python|typescript|javascript|bash|shell|"
    r"skript|script|debug|refaktor|refactor|unit\s*test|pytest|class|api|"
    r"regex|implementiraj|napisi\s+(?:program|funkciju|skript)|"
    r"napiši\s+(?:program|funkciju|skript)|sql\s+upit|endpoint)\b", re.I)
_REVIEW = re.compile(
    r"\b(code\s*review|review|sigurnosn|security|audit|pronadji\s+bug|"
    r"nadji\s+bug|pronadi\s+bug|ranjivost|vulnerabilit|procijeni\s+kod)\b", re.I)
_REASON = re.compile(
    r"\b(analiziraj|analiza|arhitektur|dizajn|plan|strategij|uporedi|"
    r"procijeni|zasto|zasto\s+je|objasni|dokaz|hipotez|optimizuj|"
    r"trade-?off|decision|odluci|razlozi)\b", re.I)
_TRANSLATE = re.compile(r"\b(prevedi|prevesti|translate|prijevod|prevod)\b", re.I)
_SUMMARY = re.compile(r"\b(sazmi|sažmi|summarizuj|summarize|rezimiraj|kratak\s+sažetak)\b", re.I)
_EXTRACT = re.compile(r"\b(izvuci|extract|parsiraj|parse|izdvoji)\b", re.I)
_CLASSIFY = re.compile(r"\b(klasifikuj|kategorisi|oznaci|classify|categorize)\b", re.I)
_VISION = re.compile(
    r"\b(ocr|screenshot|ekran|procitaj\s+slik|procitaj\s+sa\s+slike|"
    r"analiziraj\s+slik|opis\s+slike|faktura\s+slika|image|photo)\b", re.I)
_MULTI = re.compile(r"\b(prvo|zatim|potom|korak\s*\d|then|step\s*\d|multi-?step)\b", re.I)
_TOOL_WORD = re.compile(
    r"\b(koristi\s+alat|pozovi\s+alat|tool\s*:|fajl|file|bash|shell|"
    r"gama_[a-z_]+|sql\s+upit|procitaj\s+fajl|read\s+file|write\s+file)\b", re.I)

_MIN_Q = {
    "chat": 45, "classify": 42, "extract": 48, "summary": 52,
    "translate": 52, "tool": 58, "code": 66, "code_review": 80,
    "reasoning": 78, "long_reasoning": 84, "vision": 55, "media": 50,
}


def _deterministic_kind(text, ctx):
    if ctx.get("cache_hit"):
        return "cache"
    s = str(text or "").strip()
    if not s or len(s) > 200:
        return None
    low = _fold(s.lower())
    if _CODE.search(low):
        return None
    if _MATH_ONLY.match(s) and _MATH_HAS_DIGIT.search(s) and _MATH_HAS_OP.search(s):
        return "math"
    if _STATUS.match(low):
        return "status"
    if _PDV.search(low) and re.search(r"\d", s):
        return "pdv"
    if (_SQL_LOOKUP.search(low) or (_SQL_HINT.search(low) and re.search(r"\b(cijena|stanje|zaliha|sifra)\b", low))):
        return "sql"
    if ctx.get("deterministic") is True:
        return "forced"
    return None


def analyze(task, ctx=None):
    """Vrati {kind, caps, tokens, complexity, simple, min_quality, deterministic}."""
    ctx = dict(ctx or {})
    text = str(task or "")
    low = _fold(text.lower())
    tokens = _as_int(ctx.get("tokens"), 0)
    if tokens <= 0:
        tokens = max(1, len(text) // 4)

    det = _deterministic_kind(text, ctx)
    if det:
        return {"kind": "deterministic", "det_kind": det, "caps": ["deterministic"],
                "tokens": tokens, "complexity": 0, "simple": False,
                "min_quality": 0, "deterministic": True, "hardest": False}

    caps = set()
    if ctx.get("images") or _VISION.search(low):
        caps.add("vision")
    if ctx.get("tools") or _TOOL_WORD.search(low):
        caps.add("tools")
    if ctx.get("long") or tokens >= 16000:
        caps.add("long")
    if ctx.get("json") or "json" in low:
        caps.add("json")

    is_review = bool(_REVIEW.search(low))
    is_reason = bool(_REASON.search(low))
    is_code = bool(_CODE.search(low))
    kind = "chat"
    if "vision" in caps:
        kind = "vision"
    elif is_review:
        kind = "code_review"
    elif is_reason:
        kind = "reasoning"
    elif is_code:
        kind = "code"
    elif "tools" in caps:
        kind = "tool"
    elif _TRANSLATE.search(low):
        kind = "translate"
    elif _SUMMARY.search(low):
        kind = "summary"
    elif _EXTRACT.search(low):
        kind = "extract"
    elif _CLASSIFY.search(low):
        kind = "classify"

    if kind in ("reasoning", "code_review") and ("long" in caps or tokens >= 16000):
        kind = "long_reasoning"

    complexity = 15 + min(25, len(text) // 200)
    if is_code or is_review:
        complexity += 20
    if is_review:
        complexity += 10
    if is_reason or kind in ("reasoning", "long_reasoning"):
        complexity += 15
    if "long" in caps:
        complexity += 10
    if "tools" in caps:
        complexity += 8
    if _MULTI.search(low):
        complexity += 12
    complexity = _clamp(complexity + _as_int(ctx.get("complexity"), 0), 0, 100)

    settings = load_models()["settings"]
    simple = (kind in ("chat", "classify", "extract", "summary", "translate")
              and len(text) <= settings["simple_max_chars"]
              and complexity <= settings["simple_max_complexity"]
              and not (caps & {"tools", "vision", "long"}))
    min_quality = _MIN_Q.get(kind, 50)
    escalate_min = settings["escalate_min_complexity"]
    sub_kind = kind in (settings.get("subscription_kinds") or [])
    # Najteže = eksplicitna eskalacija, ili težak review/reasoning (dugi kontekst
    # ili complexity iznad 75), ili bilo šta iznad globalnog praga.
    hardest = (bool(ctx.get("escalate"))
               or complexity >= escalate_min
               or (sub_kind and (complexity >= min(escalate_min, 75)
                                 or tokens >= 16000)))
    return {"kind": kind, "det_kind": None, "caps": sorted(caps), "tokens": tokens,
            "complexity": complexity, "simple": simple, "min_quality": min_quality,
            "deterministic": False, "hardest": hardest}


# --------------------------------------------------------------------------
# SQLite kvota (model, day, used, limit, tokens, cost; reset u ponoć)
# --------------------------------------------------------------------------
_SCHEMA = """
CREATE TABLE IF NOT EXISTS quota (
    model       TEXT NOT NULL,
    day         TEXT NOT NULL,
    used        INTEGER NOT NULL DEFAULT 0,
    limit_units INTEGER NOT NULL DEFAULT 0,
    tokens      INTEGER NOT NULL DEFAULT 0,
    cost        REAL NOT NULL DEFAULT 0.0,
    fails       INTEGER NOT NULL DEFAULT 0,
    last_ts     REAL,
    PRIMARY KEY (model, day)
);
CREATE TABLE IF NOT EXISTS events (
    id       INTEGER PRIMARY KEY AUTOINCREMENT,
    ts       REAL NOT NULL,
    day      TEXT NOT NULL,
    model    TEXT NOT NULL,
    tokens   INTEGER NOT NULL DEFAULT 0,
    cost     REAL NOT NULL DEFAULT 0.0,
    kind     TEXT,
    ok       INTEGER NOT NULL DEFAULT 1,
    reason   TEXT
);
CREATE INDEX IF NOT EXISTS idx_events_day_model ON events(day, model);
"""


def _today():
    override = os.environ.get("GAMA_AUTO_ROUTER_TODAY")
    if override and re.match(r"^\d{4}-\d{2}-\d{2}$", override):
        return override
    return date.today().isoformat()


def _connect():
    path = _db_path()
    parent = os.path.dirname(path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    conn = sqlite3.connect(path, timeout=5.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout=5000")
    try:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA synchronous=NORMAL")
    except sqlite3.DatabaseError:
        pass
    conn.executescript(_SCHEMA)
    conn.commit()
    return conn


def _db_call(fn, default=None):
    """Izvrši fn(conn) pod lock-om; na grešci upiši stanje i vrati default."""
    try:
        with _DB_LOCK:
            conn = _connect()
            try:
                result = fn(conn)
                conn.commit()
                _DB_STATE.update({"ok": True, "err": None, "path": _db_path()})
                return result
            finally:
                conn.close()
    except Exception as exc:
        _DB_STATE.update({"ok": False, "err": "%s: %s" % (type(exc).__name__, exc),
                          "path": _db_path()})
        return default


def _row_dict(row):
    return dict(row) if row is not None else None


def _usage_map(day=None):
    day = day or _today()

    def _run(conn):
        rows = conn.execute(
            "SELECT model, used, limit_units, tokens, cost, fails, last_ts "
            "FROM quota WHERE day=?", (day,)).fetchall()
        return {r["model"]: _row_dict(r) for r in rows}

    return _db_call(_run, default={}) or {}


def _current_row(conn, model, day):
    return conn.execute(
        "SELECT model, used, limit_units, tokens, cost, fails, last_ts "
        "FROM quota WHERE model=? AND day=?", (model, day)).fetchone()


def _limit_of(model, row):
    limit = _as_int(model.get("daily_limit"), 0)
    if limit <= 0 and row:
        limit = _as_int(row["limit_units"], 0)
    return max(0, limit)


def _cap_of(model):
    if model.get("daily_cost_usd") is not None:
        return model.get("daily_cost_usd")
    return None


def _exhausted(model, row):
    if not row:
        return False
    limit = _limit_of(model, row)
    cap = _cap_of(model)
    return ((limit > 0 and _as_int(row["used"], 0) >= limit)
            or (cap is not None and cap > 0
                and _as_float(row["cost"], 0.0) >= cap))


def _cooldown_left(model_id):
    now = time.time()
    with _COOLDOWN_LOCK:
        until = _COOLDOWN.get(model_id, 0.0)
        if until <= now:
            _COOLDOWN.pop(model_id, None)
            return 0
        return round(until - now)


def _estimated_cost(model, tokens):
    out = model.get("price_out")
    if out is None:
        return 0.0
    return max(0.0, float(tokens or 0) / 1e6 * float(out))


def record_usage(model, tokens=0, cost=None, count_request=True, kind=None):
    """Zabilježi potrošnju. cost=None -> procjena iz cijene modela (out rate)."""
    cfg = load_models()
    mid = str(model or "").strip()
    m = cfg["by_id"].get(mid)
    tokens = max(0, _as_int(tokens, 0))
    if cost is None:
        cost = _estimated_cost(m, tokens) if m else 0.0
        estimated = True
    else:
        cost = max(0.0, _as_float(cost, 0.0))
        estimated = False
    if not mid:
        return {"ok": False, "err": "model je prazan"}
    day = _today()
    units = 1 if count_request else 0

    def _run(conn):
        row = _current_row(conn, mid, day)
        used = _as_int(row["used"], 0) if row else 0
        lim = _limit_of(m or {}, row)
        if count_request and lim > 0 and used + units > lim:
            return {"ok": False, "err": "quota", "model": mid, "day": day,
                    "used": used, "limit": lim, "remaining": max(0, lim - used)}
        new_used = used + units
        conn.execute(
            "INSERT INTO quota(model, day, used, limit_units, tokens, cost, fails, last_ts) "
            "VALUES(?,?,?,?,?,?,0,?) "
            "ON CONFLICT(model, day) DO UPDATE SET "
            "used=quota.used+excluded.used, tokens=quota.tokens+excluded.tokens, "
            "cost=quota.cost+excluded.cost, limit_units=excluded.limit_units, "
            "last_ts=excluded.last_ts",
            (mid, day, units, lim, tokens, cost, time.time()))
        conn.execute(
            "INSERT INTO events(ts, day, model, tokens, cost, kind, ok, reason) "
            "VALUES(?,?,?,?,?,?,1,?)",
            (time.time(), day, mid, tokens, cost, kind, None))
        return {"ok": True, "model": mid, "day": day, "used": new_used,
                "limit": lim, "remaining": (max(0, lim - new_used) if lim > 0 else None),
                "tokens_total": (tokens + (_as_int(row["tokens"], 0) if row else 0)),
                "cost_usd": round(cost + (_as_float(row["cost"], 0.0) if row else 0.0), 8),
                "cost_estimated": estimated}

    result = _db_call(_run)
    if result is None:
        return {"ok": False, "err": "db", "detail": _DB_STATE.get("err")}
    return result


def reserve(model, units=1):
    """Atomski uzmi `units` iz dnevnog limita. Tvrdi stop: nikad preko limita."""
    cfg = load_models()
    mid = str(model or "").strip()
    m = cfg["by_id"].get(mid)
    if not mid:
        return {"ok": False, "err": "model je prazan"}
    units = max(1, _as_int(units, 1))
    day = _today()

    def _run(conn):
        conn.execute("BEGIN IMMEDIATE")
        row = _current_row(conn, mid, day)
        used = _as_int(row["used"], 0) if row else 0
        lim = _limit_of(m or {}, row)
        cap = _cap_of(m or {})
        spent = _as_float(row["cost"], 0.0) if row else 0.0
        if lim > 0 and used + units > lim:
            conn.execute("ROLLBACK")
            return {"ok": False, "err": "quota", "model": mid, "day": day,
                    "used": used, "limit": lim, "remaining": max(0, lim - used)}
        if cap is not None and cap > 0 and spent >= cap:
            conn.execute("ROLLBACK")
            return {"ok": False, "err": "cost_cap", "model": mid, "day": day,
                    "cost_usd": round(spent, 8), "cap_usd": cap}
        conn.execute(
            "INSERT INTO quota(model, day, used, limit_units, tokens, cost, fails, last_ts) "
            "VALUES(?,?,?,?,0,0.0,0,?) "
            "ON CONFLICT(model, day) DO UPDATE SET used=quota.used+excluded.used, "
            "limit_units=excluded.limit_units, last_ts=excluded.last_ts",
            (mid, day, units, lim, time.time()))
        return {"ok": True, "model": mid, "day": day, "used": used + units,
                "limit": lim, "remaining": (max(0, lim - (used + units)) if lim > 0 else None)}

    result = _db_call(_run)
    if result is None:
        return {"ok": False, "err": "db", "detail": _DB_STATE.get("err")}
    return result


def release(model, units=1):
    """Vrati rezervaciju (npr. provider je pao prije stvarnog poziva)."""
    mid = str(model or "").strip()
    units = max(1, _as_int(units, 1))
    day = _today()

    def _run(conn):
        row = _current_row(conn, mid, day)
        if not row:
            return {"ok": True, "model": mid, "used": 0, "released": 0}
        used = _as_int(row["used"], 0)
        new_used = max(0, used - units)
        conn.execute("UPDATE quota SET used=? WHERE model=? AND day=?",
                     (new_used, mid, day))
        return {"ok": True, "model": mid, "used": new_used,
                "released": used - new_used}

    result = _db_call(_run)
    if result is None:
        return {"ok": False, "err": "db", "detail": _DB_STATE.get("err")}
    return result


def record_failure(model, reason="", cooldown_s=None):
    cfg = load_models()
    mid = str(model or "").strip()
    if not mid:
        return {"ok": False, "err": "model je prazan"}
    if cooldown_s is None:
        cooldown_s = _as_int(cfg["defaults"].get("cooldown_s"), 90)
    cooldown_s = max(1, _as_int(cooldown_s, 90))
    with _COOLDOWN_LOCK:
        _COOLDOWN[mid] = time.time() + cooldown_s
    day = _today()

    def _run(conn):
        conn.execute(
            "INSERT INTO quota(model, day, used, limit_units, tokens, cost, fails, last_ts) "
            "VALUES(?,?,0,0,0,0.0,1,?) "
            "ON CONFLICT(model, day) DO UPDATE SET fails=quota.fails+1, last_ts=excluded.last_ts",
            (mid, day, time.time()))
        conn.execute(
            "INSERT INTO events(ts, day, model, tokens, cost, kind, ok, reason) "
            "VALUES(?,?,?,0,0.0,NULL,0,?)",
            (time.time(), day, mid, str(reason or "")[:300]))
        return True

    _db_call(_run)
    return {"ok": True, "model": mid, "cooldown_s": cooldown_s,
            "cooldown_until": round(_COOLDOWN[mid], 3)}


# --------------------------------------------------------------------------
# Ruter
# --------------------------------------------------------------------------
def _caps_ok(model, required):
    return set(required or []).issubset(set(model.get("capabilities") or []))


def _context_ok(model, tokens):
    ctx = _as_int(model.get("context"), 0)
    return ctx <= 0 or tokens <= ctx


def _eligible(cfg, tiers, info, ctx, used, tried):
    out = []
    min_quality = max(0, _as_int(info.get("min_quality"), 0)
                      - _as_int(cfg["settings"].get("quality_slack"), 4))
    if ctx.get("min_quality") is not None:
        min_quality = _as_int(ctx.get("min_quality"), 0)
    max_latency = _as_int(ctx.get("max_latency_ms"), 0)
    now_models = cfg["models"]
    for m in now_models:
        if not m.get("enabled", True) or m["tier"] not in tiers:
            continue
        # internal:* se koristi SAMO kroz korak 1 (deterministički short-circuit),
        # nikad kao običan free model u koraku 3.
        if m.get("provider") == "internal" and not ctx.get("allow_internal"):
            continue
        if m["id"] in tried:
            continue
        if m.get("quality", 0) < min_quality:
            continue
        if not _caps_ok(m, info.get("caps")):
            continue
        if not _context_ok(m, _as_int(info.get("tokens"), 0)):
            continue
        row = used.get(m["id"])
        if _exhausted(m, row):
            continue
        if _cooldown_left(m["id"]) > 0:
            continue
        if max_latency and m.get("latency_ms", 0) > max_latency:
            continue
        out.append(m)
    return out


def _price_sum(model):
    p = model.get("price") or {}
    total = 0.0
    for key in ("in_per_1m", "out_per_1m"):
        val = p.get(key)
        if val is None:
            return 0.0
        total += float(val)
    return total


def _rank_key(model, used, info, cfg):
    row = used.get(model["id"]) or {}
    u = _as_int(row.get("used"), 0)
    affinity = model.get("affinity") or {}
    q = model.get("quality", 0) + _as_int(affinity.get(info.get("kind")), 0)
    if model["tier"] == "paid":
        deepseek_last = 1 if (model.get("deepseek_last")
                              and cfg["settings"].get("deepseek_last", True)) else 0
        return (deepseek_last, _price_sum(model), -q, u,
                model.get("latency_ms", 0), model["id"])
    if model["tier"] == "local":
        return (-q, model.get("latency_ms", 0), u, model["id"])
    if model["tier"] == "free_credit":
        # BESPLATNO PRVO: modeli sa stvarnom cijenom 0 idu prije credit modela,
        # pa tek onda kvalitet (i least-used kao round-robin).
        zero_cost = 0 if _price_sum(model) <= 0.0 else 1
        return (zero_cost, -q, u, model.get("latency_ms", 0), model["id"])
    return (-q, u, model.get("latency_ms", 0), model["id"])


def _pick_from(cfg, tiers, info, ctx, used, tried):
    candidates = _eligible(cfg, set(tiers), info, ctx, used, set(tried))
    if not candidates:
        return None
    candidates.sort(key=lambda m: _rank_key(m, used, info, cfg))
    return candidates[0]


def _paid_required(info, ctx, best_free):
    if ctx.get("force_tier") == "paid" or ctx.get("allow_paid") is True:
        return True
    if best_free is None:
        return True
    if best_free.get("quality", 0) < info.get("min_quality", 0):
        return True
    if info.get("kind") in ("reasoning", "code_review", "long_reasoning") \
            and best_free.get("quality", 0) < 80:
        return True
    return (info.get("complexity", 0) >= 85
            and best_free.get("quality", 0) < 78)


def _should_escalate(info, ctx, cfg):
    if ctx.get("force_tier") == "subscription":
        return True
    if ctx.get("escalate") is True:
        return True
    if ctx.get("prefer_subscription") is True and info.get("hardest"):
        return True
    min_complexity = _as_int(cfg["settings"].get("escalate_min_complexity"), 92)
    if info.get("complexity", 0) >= min_complexity:
        return True
    return (info.get("kind") in (cfg["settings"].get("subscription_kinds") or [])
            and info.get("complexity", 0) >= min_complexity - 5)


def _detail(model, info, reason, tried, chain=None, ok=True, err=None):
    if not model:
        return {"ok": False, "err": err or "no_eligible", "reason": reason,
                "model_id": None, "task": info, "fallback_chain": list(chain or tried)}
    return {"ok": ok, "model_id": model["id"], "model": model["id"],
            "provider": model.get("provider"),
            "opencode_model": model.get("opencode_model"),
            "tier": model.get("tier"), "quality": model.get("quality"),
            "latency_ms": model.get("latency_ms"), "context": model.get("context"),
            "reason": reason, "task": info, "fallback_chain": list(chain or []),
            "deterministic": bool(info.get("deterministic"))}


def pick_detail(task, ctx=None):
    """Vrati punu odluku: model, tier, razlog, lanac fallbacka, kvota."""
    ctx = dict(ctx or {})
    cfg = load_models()
    info = analyze(task, ctx)
    tried = [str(x) for x in (ctx.get("exclude") or []) if x]
    chain = list(tried)
    settings = cfg["settings"]

    if info.get("deterministic"):
        model = cfg["by_id"].get("internal:deterministic")
        if model and model.get("enabled", True):
            return _detail(model, info, "deterministic:%s" % info.get("det_kind"),
                           tried, chain)
        return _detail(None, info, "deterministic (model nije konfigurisan)",
                       tried, chain, err="no_deterministic")

    used = _usage_map()
    if not _DB_STATE.get("ok", True) and not ctx.get("allow_untracked"):
        model = _pick_from(cfg, {"local"}, info, ctx, used, tried)
        if model:
            return _detail(model, info, "quota_db_unavailable:local_only", tried, chain)
        return _detail(None, info, "quota_db_unavailable", tried, chain, err="quota_db")

    force = str(ctx.get("force_tier") or "").strip().lower() or None
    allow_sub = bool(ctx.get("allow_subscription", True))
    free_tiers = set(settings.get("free_tiers") or ["free_credit", "local"])
    free_tiers.discard("local")
    paid_tiers = set(settings.get("paid_tiers") or ["paid"])
    sub_tiers = set(settings.get("subscription_tiers") or ["subscription"])

    # 2) lokalno za jednostavno — SAMO za mehanicke zadatke (nikad chat/kod/plan/tools)
    _local_kinds = set(settings.get("local_kinds") or
                       ["classify", "classify_intent", "extract", "translate", "embed"])
    _kind = str(info.get("kind") or "")
    _tools = bool((ctx or {}).get("tools"))
    if (info.get("simple") and settings.get("local_first", True)
            and force in (None, "local")
            and _kind in _local_kinds and not _tools
            and int(info.get("min_quality") or 0) <= 60):
        model = _pick_from(cfg, {"local"}, info, ctx, used, tried)
        if model:
            return _detail(model, info, "simple:local", tried, chain)
        if force == "local":
            return _detail(None, info, "simple:local_exhausted", tried, chain)

    if force == "local":
        model = _pick_from(cfg, {"local"}, info, ctx, used, tried)
        if model:
            return _detail(model, info, "forced:local", tried, chain)
        return _detail(None, info, "local_exhausted", tried, chain)

    # 3) free/credit
    best_free = None
    if force in (None, "free", "free_credit", "local"):
        best_free = _pick_from(cfg, free_tiers, info, ctx, used, tried)
        if best_free:
            chain.append(best_free["id"])
            escalate = _should_escalate(info, ctx, cfg)
            if not _paid_required(info, ctx, best_free) and not escalate:
                return _detail(best_free, info, "free:%s" % best_free["tier"],
                               tried, chain)
        if force in ("free", "free_credit"):
            if best_free:
                return _detail(best_free, info, "free_forced", tried, chain)
            return _detail(None, info, "free_exhausted", tried, chain)

    # 5) pretplata za najteže (prije plaćenog samo kad je stvarno hardest)
    if (allow_sub and force in (None, "subscription")
            and _should_escalate(info, ctx, cfg)):
        model = _pick_from(cfg, sub_tiers, info, ctx, used, tried)
        if model:
            chain.append(model["id"])
            return _detail(model, info, "escalate:subscription", tried, chain)
        if force == "subscription":
            return _detail(None, info, "subscription_exhausted", tried, chain)

    # 4) plaćeno (DeepSeek zadnji); i kao fallback ako je pretplata pala
    if force in (None, "paid"):
        need_paid = (force == "paid" or _paid_required(info, ctx, best_free)
                     or _should_escalate(info, ctx, cfg))
        if need_paid or best_free is None:
            model = _pick_from(cfg, paid_tiers, info, ctx, used, tried)
            if model:
                chain.append(model["id"])
                return _detail(model, info, "paid", tried, chain)

    # 5b) pretplata kao fallback (kad free/paid nisu dostupni)
    if allow_sub and force in (None, "subscription"):
        model = _pick_from(cfg, sub_tiers, info, ctx, used, tried)
        if model:
            chain.append(model["id"])
            return _detail(model, info, "fallback:subscription", tried, chain)

    # finalni fallback: najbolji free bez quality praga, pa local, pa paid ako dozvoljeno
    relaxed = dict(ctx)
    relaxed["min_quality"] = 0
    for tiers, reason in ((free_tiers, "fallback:free_relaxed"),
                          ({"local"}, "fallback:local_relaxed")):
        model = _pick_from(cfg, tiers, info, relaxed, used, tried)
        if model:
            chain.append(model["id"])
            return _detail(model, info, reason, tried, chain)
    if ctx.get("allow_paid") is True:
        model = _pick_from(cfg, paid_tiers, info, relaxed, used, tried)
        if model:
            chain.append(model["id"])
            return _detail(model, info, "fallback:paid_relaxed", tried, chain)

    return _detail(None, info, "all_exhausted_or_incompatible", tried, chain,
                   err="no_eligible")


def pick(task, ctx=None):
    """Glavni API: vrati model_id ili None. Nikad ne baca."""
    try:
        return pick_detail(task, ctx).get("model_id")
    except Exception:  # ruter ne smije srusiti poziv
        return None


def claim(task, ctx=None):
    """pick + atomska rezervacija. Tvrdi dnevni stop (nikad preko limita)."""
    ctx = dict(ctx or {})
    tried = [str(x) for x in (ctx.get("exclude") or []) if x]
    for _ in range(64):
        detail = pick_detail(task, dict(ctx, exclude=tried))
        if not detail.get("ok"):
            return detail
        mid = detail["model_id"]
        r = reserve(mid)
        if r.get("ok"):
            detail["reserved"] = r
            detail["reason"] = detail.get("reason") + "+reserved"
            return detail
        tried.append(mid)
    return {"ok": False, "err": "no_eligible", "reason": "reserve_loop",
            "model_id": None, "fallback_chain": tried}


# --------------------------------------------------------------------------
# Status
# --------------------------------------------------------------------------
def status():
    cfg = load_models()
    used = _usage_map()
    day = _today()
    rows = []
    totals = {"requests": 0, "tokens": 0, "cost_usd": 0.0,
              "paid_cost_usd": 0.0, "free_cost_usd": 0.0}
    known = set()
    for m in cfg["models"]:
        known.add(m["id"])
        row = used.get(m["id"]) or {}
        limit = _limit_of(m, row)
        req = _as_int(row.get("used"), 0)
        tokens = _as_int(row.get("tokens"), 0)
        cost = round(_as_float(row.get("cost"), 0.0), 8)
        rows.append({
            "model": m["id"], "tier": m["tier"], "quality": m["quality"],
            "used": req, "limit": limit or None,
            "remaining": (max(0, limit - req) if limit > 0 else None),
            "tokens": tokens, "cost_usd": cost,
            "cost_cap_usd": _cap_of(m), "exhausted": _exhausted(m, row),
            "cooldown_s": _cooldown_left(m["id"]),
            "enabled": m.get("enabled", True),
        })
        totals["requests"] += req
        totals["tokens"] += tokens
        totals["cost_usd"] += cost
        if m["tier"] == "paid":
            totals["paid_cost_usd"] += cost
        else:
            totals["free_cost_usd"] += cost
    for mid, row in used.items():
        if mid in known:
            continue
        rows.append({"model": mid, "tier": "unknown",
                     "used": _as_int(row.get("used"), 0),
                     "limit": _as_int(row.get("limit_units"), 0) or None,
                     "tokens": _as_int(row.get("tokens"), 0),
                     "cost_usd": round(_as_float(row.get("cost"), 0.0), 8),
                     "exhausted": False, "cooldown_s": _cooldown_left(mid),
                     "enabled": False})
    rows.sort(key=lambda r: (TIER_ORDER.get(r["tier"], 9),
                             -_as_int(r.get("quality"), 0), r["model"]))
    totals["cost_usd"] = round(totals["cost_usd"], 8)
    totals["paid_cost_usd"] = round(totals["paid_cost_usd"], 8)
    totals["free_cost_usd"] = round(totals["free_cost_usd"], 8)
    return {
        "ok": True, "module": MODULE, "day": day,
        "config": cfg["path"], "config_load_error": cfg.get("load_error"),
        "db": _db_path(), "db_ok": bool(_DB_STATE.get("ok", True)),
        "db_error": _DB_STATE.get("err"),
        "models": rows, "totals": totals,
        "counts": {
            "models": len(rows),
            "exhausted": sum(1 for r in rows if r.get("exhausted")),
            "cooling": sum(1 for r in rows if (r.get("cooldown_s") or 0) > 0),
        },
    }


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------
def _ctx_from(arg):
    if not arg:
        return {}
    try:
        value = json.loads(arg)
        return value if isinstance(value, dict) else {}
    except Exception:
        return {}


def _read_task(arg):
    if arg:
        return arg
    try:
        return sys.stdin.read()
    except Exception:
        return ""


def main(argv=None):
    parser = argparse.ArgumentParser(prog="gama_auto_router", description=MODULE)
    parser.add_argument("--db", help="SQLite putanja (ili GAMA_AUTO_ROUTER_DB)")
    parser.add_argument("--models", help="models.yaml (ili GAMA_AUTO_ROUTER_MODELS)")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_pick = sub.add_parser("pick", help="izaberi model")
    p_pick.add_argument("task", nargs="?", default="")
    p_pick.add_argument("--ctx", default="")
    p_pick.add_argument("--claim", action="store_true", help="rezerviši kvotu atomski")
    p_pick.add_argument("--json", action="store_true")

    p_explain = sub.add_parser("explain", help="puna odluka (JSON)")
    p_explain.add_argument("task", nargs="?", default="")
    p_explain.add_argument("--ctx", default="")

    p_rec = sub.add_parser("record", help="zabilježi potrošnju")
    p_rec.add_argument("--model", required=True)
    p_rec.add_argument("--tokens", type=int, default=0)
    p_rec.add_argument("--cost", type=float, default=None)
    p_rec.add_argument("--no-count", action="store_true")
    p_rec.add_argument("--kind", default=None)

    p_res = sub.add_parser("reserve", help="atomski uzmi kvotu")
    p_res.add_argument("--model", required=True)
    p_res.add_argument("--units", type=int, default=1)

    p_rel = sub.add_parser("release", help="vrati kvotu")
    p_rel.add_argument("--model", required=True)
    p_rel.add_argument("--units", type=int, default=1)

    p_fail = sub.add_parser("fail", help="cooldown + zabilježi pad")
    p_fail.add_argument("--model", required=True)
    p_fail.add_argument("--reason", default="")
    p_fail.add_argument("--cooldown", type=int, default=None)

    p_status = sub.add_parser("status", help="stanje kvota")
    p_status.add_argument("--json", action="store_true")

    args = parser.parse_args(argv)
    if args.db:
        os.environ["GAMA_AUTO_ROUTER_DB"] = args.db
    if args.models:
        os.environ["GAMA_AUTO_ROUTER_MODELS"] = args.models

    if args.cmd in ("pick", "explain"):
        task = _read_task(args.task)
        ctx = _ctx_from(getattr(args, "ctx", ""))
        detail = claim(task, ctx) if getattr(args, "claim", False) else pick_detail(task, ctx)
        if args.cmd == "pick" and not getattr(args, "json", False):
            print(detail.get("model_id") or "")
            return 0 if detail.get("ok") else 3
        print(json.dumps(detail, ensure_ascii=False, indent=2))
        return 0 if detail.get("ok") else 3

    if args.cmd == "record":
        res = record_usage(args.model, args.tokens, args.cost,
                           count_request=not args.no_count, kind=args.kind)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res.get("ok") else 1

    if args.cmd == "reserve":
        res = reserve(args.model, args.units)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res.get("ok") else 1

    if args.cmd == "release":
        res = release(args.model, args.units)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res.get("ok") else 1

    if args.cmd == "fail":
        res = record_failure(args.model, args.reason, args.cooldown)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0

    if args.cmd == "status":
        res = status()
        if args.json:
            print(json.dumps(res, ensure_ascii=False, indent=2))
        else:
            print("GAMA auto-router %s  day=%s  db=%s" % (
                res["day"], "OK" if res["db_ok"] else "ERR", res["db"]))
            for row in res["models"]:
                if not row.get("enabled") and row.get("tier") != "unknown":
                    continue
                lim = row.get("limit")
                print("  %-38s %-13s q=%-3s %5s/%-5s  $%.4f  cd=%ss%s" % (
                    row["model"], row["tier"], row.get("quality", "-"),
                    row.get("used", 0), lim if lim else "inf",
                    row.get("cost_usd", 0.0), row.get("cooldown_s", 0),
                    "  EXHAUSTED" if row.get("exhausted") else ""))
            t = res["totals"]
            print("  TOTAL requests=%s tokens=%s cost=$%.6f (paid=$%.6f free=$%.6f)" % (
                t["requests"], t["tokens"], t["cost_usd"],
                t["paid_cost_usd"], t["free_cost_usd"]))
        return 0

    return 2


if __name__ == "__main__":
    sys.exit(main())
