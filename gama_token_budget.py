#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gama_token_budget.py -- dodatne mjere ustede tokena (stdlib only, fail-open).

Tri nezavisna sloja (ne diraju gama_harness.py):

  OUTPUT_BUDGET_V1
      budget_for(tier, engine=None) -> {"max_tokens", "stop", ...}
      Ogranicava duzinu odgovora po riziku akcije (READ/DRAFT/SEND/IRREVERSIBLE)
      i po modu (chat/kod). Manji output = manje completion tokena i manje lutanja.

  EXACT_CACHE_V1
      get_cached(prompt_hash) / put_cached(prompt_hash, response, ttl=900)
      SQLite kes u /opt/gama-harness/_exact_cache.db. Vraca odgovor SAMO za
      identican prompt (hash), nikad semanticki slican -- sigurno za
      deterministicke odgovore (SQL, status, cijena, stanje).

  PROMPT_SLIMMING_V1
      slim_core_schemas(tools, ...) -> (slimmed_tools, stats)
      Skracuje opise CORE alata, uklanja nepotrebne kljuceve (examples/default/
      title/...), prazne "required" liste i ocigledne opise parametara.
      Vraca izmjerenu ustatu u bajtovima.

Sve funkcije su fail-open: greska vraca original/None/False, nikad ne rusi poziv.
"""

from __future__ import annotations

import copy
import hashlib
import json
import os
import re
import sqlite3
import threading
import time

OUTPUT_BUDGET_V1 = "OUTPUT_BUDGET_V1"
EXACT_CACHE_V1 = "EXACT_CACHE_V1"
PROMPT_SLIMMING_V1 = "PROMPT_SLIMMING_V1"

# ---------------------------------------------------------------------------
# OUTPUT_BUDGET_V1
# ---------------------------------------------------------------------------

_STOP_FULL = ["\n\n\n", "<|im_end|>"]
_STOP_CHAT = ["<|im_end|>"]

# tier -> (max_tokens, stop, rule)
_TIER_BUDGET = {
    "READ": (768, _STOP_FULL, "tier"),
    "DRAFT": (1024, _STOP_FULL, "tier"),
    "SEND": (512, _STOP_FULL, "tier"),
    # IRREVERSIBLE: kratko i jasno -- samo potvrda/objasnjenje, bez romana.
    "IRREVERSIBLE": (256, _STOP_FULL, "tier"),
}

# engine/mode -> (max_tokens, stop, rule)
_ENGINE_BUDGET = {
    "CHAT": (512, _STOP_CHAT, "engine"),
    "KOD": (2048, _STOP_CHAT, "engine"),
    "CODE": (2048, _STOP_CHAT, "engine"),
}

_DEFAULT_BUDGET = (512, _STOP_CHAT, "default")


def budget_for(tier, engine=None):
    """Vrati output budzet za (tier, engine).

    Precedenca: prepoznat tier (READ/DRAFT/SEND/IRREVERSIBLE) -> njegov budzet;
    inace prepoznat engine (chat/kod/code); inace default 512.
    Rezultat je dict sa svjezom kopijom stop liste (bez dijeljenog stanja).
    """
    try:
        tier_s = str(tier or "").strip().upper()
        eng_s = str(engine or "").strip().upper()
        if tier_s in _TIER_BUDGET:
            max_tokens, stop, rule = _TIER_BUDGET[tier_s]
        elif eng_s in _ENGINE_BUDGET:
            max_tokens, stop, rule = _ENGINE_BUDGET[eng_s]
        else:
            max_tokens, stop, rule = _DEFAULT_BUDGET
        return {
            "tier": tier_s or None,
            "engine": eng_s or None,
            "max_tokens": int(max_tokens),
            "stop": list(stop),
            "rule": rule,
        }
    except Exception:  # noqa: BLE001 - fail-open
        return {
            "tier": None,
            "engine": None,
            "max_tokens": 512,
            "stop": list(_STOP_CHAT),
            "rule": "fallback",
        }


# ---------------------------------------------------------------------------
# EXACT_CACHE_V1
# ---------------------------------------------------------------------------

CACHE_DB = os.environ.get("GAMA_EXACT_CACHE_DB", "/opt/gama-harness/_exact_cache.db")
# F6.1: nema globalnog locka preko SQLite I/O. Schema se inicijalizuje jednom
# (zaseban kratki init lock + flag po putanji), a svaki poziv koristi kratku
# vezu sa malim timeoutom i fail-open je ako je baza zakljucana/spora.
_INIT_LOCK = threading.Lock()
_SCHEMA_READY = set()
_CACHE_TIMEOUT_S = 0.2
_CACHE_BUSY_TIMEOUT_MS = int(_CACHE_TIMEOUT_S * 1000)

_SCHEMA = """
CREATE TABLE IF NOT EXISTS exact_cache (
    prompt_hash TEXT PRIMARY KEY,
    response    TEXT NOT NULL,
    created     REAL NOT NULL,
    expires     REAL NOT NULL,
    hits        INTEGER NOT NULL DEFAULT 0
)
"""


def _db_path():
    return os.environ.get("GAMA_EXACT_CACHE_DB") or CACHE_DB


def _new_conn(path):
    """Kratka SQLite veza sa malim timeoutom; baca izuzetak (pozivalac fail-open)."""
    conn = sqlite3.connect(path, timeout=_CACHE_TIMEOUT_S)
    try:
        conn.execute("PRAGMA busy_timeout=%d" % _CACHE_BUSY_TIMEOUT_MS)
        conn.execute("PRAGMA foreign_keys=ON")
        # Kes ne mora prezivjeti nestanak struje; NORMAL izbjegava fsync po hit-u.
        conn.execute("PRAGMA synchronous=NORMAL")
    except Exception:  # noqa: BLE001
        try:
            conn.close()
        except Exception:  # noqa: BLE001, S110
            pass
        raise
    return conn


def _ensure_schema(path):
    """Inicijalizuj WAL + tabelu jednom po putanji (bez globalnog I/O locka)."""
    if path in _SCHEMA_READY:
        return
    with _INIT_LOCK:
        if path in _SCHEMA_READY:
            return
        parent = os.path.dirname(path)
        if parent:
            try:
                os.makedirs(parent, exist_ok=True)
            except Exception:  # noqa: BLE001, S110
                pass
        conn = _new_conn(path)
        try:
            try:
                conn.execute("PRAGMA journal_mode=WAL")
            except Exception:  # noqa: BLE001, S110
                pass
            conn.execute(_SCHEMA)
            conn.commit()
        finally:
            try:
                conn.close()
            except Exception:  # noqa: BLE001, S110
                pass
        _SCHEMA_READY.add(path)


def _connect():
    """Vrati (conn, path) sa kratkom vezom; baca izuzetak (fail-open pozivalac)."""
    path = _db_path()
    _ensure_schema(path)
    return _new_conn(path), path


def _close_quiet(conn):
    try:
        conn.close()
    except Exception:  # noqa: BLE001, S110
        pass


def _delete_key(key):
    """Best-effort brisanje jednog kljuca; nikad ne baca."""
    conn = None
    try:
        conn, _path = _connect()
        conn.execute("DELETE FROM exact_cache WHERE prompt_hash=?", (key,))
        conn.commit()
    except Exception:  # noqa: BLE001
        pass
    finally:
        if conn is not None:
            _close_quiet(conn)


def prompt_hash(prompt):
    """Stabilan sha256 za string/bytes/dict/list (identican prompt -> isti hash)."""
    try:
        if isinstance(prompt, bytes):
            data = prompt
        elif isinstance(prompt, str):
            data = prompt.encode("utf-8")
        else:
            data = json.dumps(
                prompt, ensure_ascii=False, sort_keys=True, separators=(",", ":")
            ).encode("utf-8")
        return hashlib.sha256(data).hexdigest()
    except Exception:  # noqa: BLE001 - fail-open
        try:
            return hashlib.sha256(str(prompt).encode("utf-8", "replace")).hexdigest()
        except Exception:  # noqa: BLE001
            return ""


# EXACT_CACHE_SANITIZE_V1 (2026-11-15): nikad ne kesiraj/servira tool-call markup
# (DeepSeek DSML, <|...|>, <tool_call>) ni prazan "reasoning-only" sadrzaj.
_MARKUP_PATTERNS = [
    re.compile(r"(?is)<\s*\|*\s*DSML.*$"),
    re.compile(r"(?is)<\s*tool_(?:use|call)s?\s*>.*?<\s*/\s*tool_(?:use|call)s?\s*>"),
    re.compile(r"(?is)<\s*tool_(?:use|call)s?\s*>.*$"),
    re.compile(r"<\s*/?\s*(?:tool_calls?|tool_uses?|antml:invoke|antml:parameter)\b[^>]*>", re.I),
    re.compile(r"<\|[^|>]{1,48}\|>"),
]
_FW_MAP = {0xFF5C: "|", 0xFF1C: "<", 0xFF1E: ">", 0xFF0F: "/", 0xFE31: "|", 0xFFE8: "|", 0x2044: "/", 0x200B: ""}


def _sanitize_text(s):
    try:
        t = str(s or "")
    except Exception:
        return s
    if "DSML" not in t.upper() and "<" not in t:
        return t
    try:
        t = t.translate(_FW_MAP)
    except Exception:
        pass
    for _p in _MARKUP_PATTERNS:
        try:
            t = _p.sub("", t)
        except Exception:
            pass
    return t.strip()


def _sanitize_response(resp):
    """Vrati ociscenu kopiju odgovora; None = ne kesiraj / tretiraj kao miss."""
    try:
        if not isinstance(resp, dict):
            return resp
        msg = resp.get("message")
        if not isinstance(msg, dict):
            return resp
        content = msg.get("content")
        if content is None:
            return resp
        clean = _sanitize_text(content)
        out = dict(resp)
        m2 = dict(msg)
        m2["content"] = clean
        out["message"] = m2
        if not clean and not m2.get("tool_calls"):
            return None
        return out
    except Exception:
        return resp


def get_cached(prompt_hash_value):
    """Vrati kesiran odgovor ako hash postoji i nije istekao; inace None."""
    try:
        key = str(prompt_hash_value or "")
        if not key:
            return None
        now = time.time()
        try:
            conn, _path = _connect()
        except Exception:  # noqa: BLE001 - lock/timeout -> fail-open miss
            return None
        try:
            row = conn.execute(
                "SELECT response, expires FROM exact_cache WHERE prompt_hash=?",
                (key,),
            ).fetchone()
            if row is None:
                return None
            response, expires = row
            if float(expires) <= now:
                try:
                    conn.execute(
                        "DELETE FROM exact_cache WHERE prompt_hash=?", (key,)
                    )
                    conn.commit()
                except Exception:  # noqa: BLE001 - best-effort eviction
                    pass
                return None
            try:
                conn.execute(
                    "UPDATE exact_cache SET hits=hits+1 WHERE prompt_hash=?", (key,)
                )
                conn.commit()
            except Exception:  # noqa: BLE001 - hit counter je best-effort
                pass
        except Exception:  # noqa: BLE001 - lock/timeout -> fail-open miss
            return None
        finally:
            _close_quiet(conn)
        try:
            _d = json.loads(response)
            _d2 = _sanitize_response(_d)
            if _d2 is None:
                _delete_key(key)
                return None
            return _d2
        except Exception:
            return None
    except Exception:  # noqa: BLE001 - fail-open
        return None


def put_cached(prompt_hash_value, response, ttl=900):
    """Upsert odgovora sa TTL-om (sekunde). Vrati True/False (fail-open)."""
    try:
        key = str(prompt_hash_value or "")
        if not key:
            return False
        now = time.time()
        try:
            ttl_s = float(ttl)
        except Exception:  # noqa: BLE001
            ttl_s = 900.0
        response = _sanitize_response(response)
        if response is None:
            return False
        payload = json.dumps(response, ensure_ascii=False, separators=(",", ":"))
        try:
            conn, _path = _connect()
        except Exception:  # noqa: BLE001 - lock/timeout -> no-op
            return False
        try:
            conn.execute(
                "INSERT OR REPLACE INTO exact_cache"
                "(prompt_hash, response, created, expires, hits) "
                "VALUES (?, ?, ?, ?, 0)",
                (key, payload, now, now + ttl_s),
            )
            conn.commit()
            return True
        except Exception:  # noqa: BLE001 - lock/timeout -> fail-open no-op
            return False
        finally:
            _close_quiet(conn)
    except Exception:  # noqa: BLE001 - fail-open
        return False


def clear_cache():
    """Obrisi sve kesirane odgovore. Vrati broj obrisanih redova (ili -1)."""
    conn = None
    try:
        conn, _path = _connect()
        cur = conn.execute("DELETE FROM exact_cache")
        conn.commit()
        return int(cur.rowcount)
    except Exception:  # noqa: BLE001 - fail-open
        return -1
    finally:
        if conn is not None:
            _close_quiet(conn)


def cache_info():
    """Statistika kesa: path, entries, hits, expired (fail-open)."""
    conn = None
    try:
        now = time.time()
        conn, path = _connect()
        entries = conn.execute("SELECT COUNT(*) FROM exact_cache").fetchone()[0]
        hits = conn.execute("SELECT COALESCE(SUM(hits),0) FROM exact_cache").fetchone()[0]
        expired = conn.execute(
            "SELECT COUNT(*) FROM exact_cache WHERE expires <= ?", (now,)
        ).fetchone()[0]
        return {
            "path": path,
            "entries": int(entries),
            "hits": int(hits),
            "expired": int(expired),
        }
    except Exception:  # noqa: BLE001 - fail-open
        return {"path": _db_path(), "entries": 0, "hits": 0, "expired": 0}
    finally:
        if conn is not None:
            _close_quiet(conn)


# ---------------------------------------------------------------------------
# PROMPT_SLIMMING_V1
# ---------------------------------------------------------------------------

# Ocigledni skalarni argumenti: ime parametra dovoljno opisuje vrijednost.
_OBVIOUS_PARAMS = frozenset(
    {
        "path",
        "cmd",
        "content",
        "url",
        "q",
        "query",
        "pattern",
        "workdir",
        "cwd",
        "timeout",
        "timeout_s",
        "limit",
        "n",
        "k",
        "sid",
        "host",
        "db",
        "table",
        "goal",
        "question",
        "answer",
        "topic",
        "message",
        "repo",
        "name",
        "old",
        "new",
        "fact",
    }
)

_DROP_KEYS = frozenset(
    {"examples", "example", "default", "$comment", "title", "deprecated"}
)
_PREFIX_RE = re.compile(r"^[A-Z][A-Z0-9_]{3,}:\s*")
_DEFAULT_HINT_RE = re.compile(r"\s*\(default[^)]*\)", re.I)
_OPTIONAL_HINT_RE = re.compile(r"\s*\(opciono\)", re.I)


def estimate_bytes(tools):
    """Kompatna JSON velicina liste sema u bajtovima (bez razmaka)."""
    try:
        return len(
            json.dumps(list(tools), ensure_ascii=False, separators=(",", ":"))
        )
    except Exception:  # noqa: BLE001 - fail-open
        return 0


def _tool_name(tool):
    if not isinstance(tool, dict):
        return ""
    fn = tool.get("function") if isinstance(tool.get("function"), dict) else tool
    return str(fn.get("name") or "")


def _clean_text(text, max_len):
    """Ukloni version-prefiks i default hintove, skrati na max_len znakova."""
    s = _PREFIX_RE.sub("", str(text))
    s = _DEFAULT_HINT_RE.sub("", s)
    s = _OPTIONAL_HINT_RE.sub("", s)
    s = re.sub(r"\s+", " ", s).strip()
    if max_len > 0 and len(s) > max_len:
        s = s[: max(0, max_len - 1)].rstrip() + "\u2026"
    return s


def _clean_node(node, max_param_desc):
    if isinstance(node, dict):
        out = {}
        for key, value in node.items():
            if key in _DROP_KEYS:
                continue
            if key == "required" and isinstance(value, list) and not value:
                continue
            if key == "description" and isinstance(value, str):
                out[key] = _clean_text(value, max_param_desc)
            else:
                out[key] = _clean_node(value, max_param_desc)
        return out
    if isinstance(node, list):
        return [_clean_node(value, max_param_desc) for value in node]
    return node


def _slim_tool(tool, max_desc, max_param_desc):
    slim = copy.deepcopy(tool)
    fn = slim.get("function") if isinstance(slim.get("function"), dict) else slim
    if isinstance(fn.get("description"), str):
        fn["description"] = _clean_text(fn["description"], max_desc)

    params = fn.get("parameters")
    if isinstance(params, dict):
        props = params.get("properties")
        if isinstance(props, dict):
            for name, schema in props.items():
                if (
                    name in _OBVIOUS_PARAMS
                    and isinstance(schema, dict)
                    and "enum" not in schema
                ):
                    schema.pop("description", None)
        fn["parameters"] = _clean_node(params, max_param_desc)

    if isinstance(fn.get("required"), list) and not fn["required"]:
        fn.pop("required", None)
    return slim


def _empty_stats(core_count=0):
    return {
        "core_count": int(core_count),
        "before_bytes": 0,
        "after_bytes": 0,
        "saved_bytes": 0,
        "saved_pct": 0.0,
        "slimmed_names": [],
    }


def slim_core_schemas(tools, core_names=None, max_desc=120, max_param_desc=40):
    """Skrati CORE tool seme i vrati (slimmed_tools, stats).

    core_names=None -> svi prosledjeni alati se tretiraju kao CORE.
    Ostali alati (ako ih ima) prolaze nepromijenjeni. Ulaz se ne mutira.
    """
    try:
        items = list(tools)
    except Exception:  # noqa: BLE001 - fail-open
        return tools, _empty_stats()
    try:
        max_desc = int(max_desc)
        max_param_desc = int(max_param_desc)
    except Exception:  # noqa: BLE001
        max_desc, max_param_desc = 120, 40

    core_set = None
    if core_names is not None:
        try:
            core_set = set(core_names)
        except Exception:  # noqa: BLE001
            core_set = None

    out = []
    before_core = []
    after_core = []
    slimmed_names = []
    try:
        for tool in items:
            name = _tool_name(tool)
            is_core = bool(name) and (core_set is None or name in core_set)
            if not is_core:
                out.append(tool)
                continue
            before_core.append(tool)
            try:
                slimmed = _slim_tool(tool, max_desc, max_param_desc)
            except Exception:  # noqa: BLE001 - pojedinacni alat fail-open
                slimmed = tool
            out.append(slimmed)
            after_core.append(slimmed)
            if slimmed is not tool:
                slimmed_names.append(name)
        before_bytes = estimate_bytes(before_core)
        after_bytes = estimate_bytes(after_core)
        saved = max(0, before_bytes - after_bytes)
        stats = {
            "core_count": len(before_core),
            "before_bytes": before_bytes,
            "after_bytes": after_bytes,
            "saved_bytes": saved,
            "saved_pct": round(100.0 * saved / before_bytes, 2) if before_bytes else 0.0,
            "slimmed_names": slimmed_names,
            "max_desc": max_desc,
            "max_param_desc": max_param_desc,
        }
        return out, stats
    except Exception:  # noqa: BLE001 - fail-open
        return list(items), _empty_stats(len(before_core))


__all__ = [
    "OUTPUT_BUDGET_V1",
    "EXACT_CACHE_V1",
    "PROMPT_SLIMMING_V1",
    "budget_for",
    "prompt_hash",
    "get_cached",
    "put_cached",
    "clear_cache",
    "cache_info",
    "slim_core_schemas",
    "estimate_bytes",
]

# ---------------------------------------------------------------------------
# TSCG_LITE_V1: kompaktne seme alata (signature-first)
# ---------------------------------------------------------------------------
def _slim_param(props, required):
    """Zadrzi samo tip i enum; skrati opise parametara."""
    out = {}
    for k, v in (props or {}).items():
        if not isinstance(v, dict):
            out[k] = {"type": "string"}
            continue
        d = {"type": v.get("type") or "string"}
        if v.get("enum"):
            d["enum"] = v["enum"]
        if v.get("items") and isinstance(v.get("items"), dict):
            d["items"] = {"type": (v["items"] or {}).get("type") or "string"}
        if k in (required or []):
            d["req"] = 1
        desc = str(v.get("description") or "").strip()
        if desc:
            d["desc"] = desc[:48]
        out[k] = d
    return out


def slim_schemas(tools, level=0):
    """TSCG_LITE_V1: vrati kompaktne seme. level 0 = najkraca, 2 = originalna."""
    if level is None or level >= 2:
        return tools
    desc_cap = 60 if level == 0 else 120
    out = []
    for t in (tools or []):
        try:
            fn = (t or {}).get("function") or {}
            name = fn.get("name") or ""
            if not name:
                continue
            params = fn.get("parameters") or {}
            props = params.get("properties") or {}
            req = params.get("required") or []
            d = {
                "type": "function",
                "function": {
                    "name": name,
                    "description": str(fn.get("description") or "")[:desc_cap],
                    "parameters": {
                        "type": "object",
                        "properties": _slim_param(props, req),
                        "required": list(req),
                    },
                },
            }
            out.append(d)
        except Exception:
            out.append(t)
    return out
