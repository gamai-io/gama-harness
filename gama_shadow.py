#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gama_shadow.py — SHADOW MODE v1 (observational, read-only).

Every call records what the harness *would* have done deterministically, without
changing anything: no routing decision, no tool call, no model call, no session
state. The hook is pure and fail-open — any error is swallowed and ``None`` is
returned.

One JSON line per call is appended to ``out/shadow.jsonl``::

    {ts, sid, text_hash, len, intent_registry_match, sc_pattern_match,
     embed_intent, embed_sim, would_be_deterministic, tier, route_taken, model,
     prompt_tokens, completion_tokens, + additive: intent_confidence,
     intent_engine, det_reason, route_source, tier_source}

Privacy: raw text is never stored — only a SHA-256 prefix and its length. Raw
bytes of the query cannot leak through this journal.

Inputs are all best-effort and independent:
  * intent registry   — ``gama_intent.classify`` (regex, <1 ms)
  * structured short-circuit patterns — the same five patterns the harness
    executes in ``_structured_shortcircuit`` (time/date, read_file, fleet,
    brain_search, sql), mirrored here as pure detection (no execution)
  * semantic intent   — cosine of the query embedding vs the intent catalog
    (``:8064`` bge-m3, short timeout, cooldown on failure)
  * predicted route   — ``gama_router2.classify`` (used when the caller does
    not pass the real ``route_taken``)
  * own L0 tier approximation (READ/DRAFT/SEND/IRREVERSIBLE) — only when the
    caller does not pass the real ``tier``

CLI::

    python3 gama_shadow.py --report [--days N] [--json] [--log PATH] [--out PATH]
    python3 gama_shadow.py --text "koliko ima kupaca" [--sid S] [--no-embed]
    python3 gama_shadow.py --report --days 7

``--report`` defaults to today (local midnight). ``--days N`` uses the last N
days. ``--out`` writes the report atomically with mode 0600.
"""
from __future__ import annotations

import argparse
import atexit
import contextlib
import fcntl
import hashlib
import json
import os
import queue
import re
import threading
import time
import urllib.request
from collections import Counter
from datetime import datetime

SCHEMA = "shadow-v1"
DEFAULT_LOG = "/opt/gama-harness/out/shadow.jsonl"
DEFAULT_OUT = "/opt/gama-harness/out/shadow_report_v2.json"
SC_MAX_CHARS = 400
HASH_HEX = 16
EMBED_URL = os.environ.get("GAMA_EMBED_URL", "http://127.0.0.1:8064/v1/embeddings")
EMBED_MODEL = os.environ.get("GAMA_EMBED_MODEL", "bge-m3")
EMBED_TIMEOUT = float(os.environ.get("GAMA_SHADOW_EMBED_TIMEOUT", "2.5"))
EMBED_COOLDOWN = float(os.environ.get("GAMA_SHADOW_EMBED_COOLDOWN", "60"))
EMBED_CHUNK = max(1, int(os.environ.get("GAMA_SHADOW_EMBED_CHUNK", "16")))
EMBED_TIMEOUT_CATALOG = float(os.environ.get("GAMA_SHADOW_EMBED_TIMEOUT_CATALOG", "10"))
EMBED_THRESHOLD = float(os.environ.get("GAMA_SHADOW_EMBED_TH", "0.65"))
EMBED_CACHE_MAX = 256
EMBED_ENABLED_DEFAULT = "1"
EMBED_MODE_DEFAULT = "async"
EMBED_CACHE_PATH = os.environ.get(
    "GAMA_SHADOW_EMBED_CACHE", "/opt/gama-harness/out/shadow_embed_cache.json")
QUEUE_MAX = int(os.environ.get("GAMA_SHADOW_QUEUE_MAX", "2000"))

# Engines whose answer consumes no LLM tokens on the happy path.
DET_ENGINES = frozenset({"block", "motor", "hc", "wa", "media"})
# Intent-registry tools that solve the request deterministically.
DET_TOOLS = frozenset({"ponuda", "doc", "sql", "brain_search", "brain_write"})

_FOLD = str.maketrans({"č": "c", "ć": "c", "ž": "z", "š": "s", "đ": "d"})
_WRITE_LOCK = threading.Lock()
_QUEUE = queue.Queue(maxsize=QUEUE_MAX)
_WORKER = [None]
_WORKER_LOCK = threading.Lock()
_STATS = {"queued": 0, "written": 0, "dropped": 0, "errors": 0}

# --------------------------------------------------------------------------
# Structured short-circuit detection (mirrors gama_harness._structured_shortcircuit)
# --------------------------------------------------------------------------
_RE_TIME = (r"^\s*(?:hej\s+)?(?:koliko\s+je\s+(?:sada\s+)?sati"
            r"|koliko\s+sati\s+je(?:\s+sada)?|trenutno\s+(?:je\s+)?vrijeme)"
            r"(?!\s+(?:u|na)\s+)\s*[?!.]*\s*$")
_RE_DATE = (r"^\s*(?:koji\s+je\s+(?:sada\s+)?(?:danasnji|današnji)?\s*datum"
            r"|koji\s+je\s+dan\s+danas|danasnji\s+datum|današnji\s+datum)"
            r"\s*[?!.]*\s*$")
_RE_READ = (r'^\s*(?:procitaj|pročitaj|read|otvori)\s+(?:fajl\s+|file\s+)?'
            r'["\'`]?([^\s"\'`]+)["\'`]?\s*[?!.]*\s*$')
_RE_READ_PATH = re.compile(r'^(?:/|~|\.{1,2}/|[A-Za-z]:[\\/]|\\\\/)')
_RE_READ_EXT = re.compile(r'\.[A-Za-z0-9]{1,8}$')
_RE_FLEET = (r"^\s*(?:status\s+flote|flota\s+status|stanje\s+flote|fleet\s+status"
             r"|koji\s+(?:cvorovi|čvorovi)\s+(?:rade|su\s+online|su\s+gore)"
             r"|koji\s+su\s+(?:cvorovi|čvorovi)\s+online)\s*[?!.]*\s*$")
_RE_BRAIN = (r"^\s*(?:brain[ _]?search|brain\s+search|pretrazi\s+memoriju|pretraži\s+memoriju)"
             r"\s*[:\-]?\s+(.+?)\s*[?!.]*\s*$")
_RE_SIFRA = re.compile(r"\b(?:sifra|šifra|sifru|šifru|sifrom|šifrom)\s*[:#]?\s*(\d{1,15})\b", re.I)
_RE_SQL_HINT = re.compile(r"\b(?:cijena|cijenu|cjena|cjenu|zaliha|zalihe|zalihu|stanje|lager|mpc|vpc|koliko)\b", re.I)
_RE_SQL_COUNT = re.compile(r"\bkoliko\b.*\b(?:kupaca|kupci|kupce|artikala|artikli|artikle)\b", re.I)


def sc_pattern(text):
    """Return the structured short-circuit pattern name, or ``None``.

    Pure detection: mirrors the harness regexes; never executes a tool. The
    read_file pattern requires the target to exist, exactly like the harness.
    """
    t = str(text or "").strip()
    if not t or len(t) > SC_MAX_CHARS:
        return None
    if re.match(_RE_TIME, t, re.I) or re.match(_RE_DATE, t, re.I):
        return "time_date"
    m = re.match(_RE_READ, t, re.I)
    if m:
        p = os.path.expanduser(m.group(1).strip())
        if p and len(p) <= 500 and (_RE_READ_PATH.match(p) or _RE_READ_EXT.search(p)):
            try:
                if os.path.isfile(p):
                    return "read_file"
            except OSError:
                pass
    if re.match(_RE_FLEET, t, re.I):
        return "fleet_status"
    m = re.match(_RE_BRAIN, t, re.I)
    if m:
        q = m.group(1).strip().strip('"\'`')
        if 2 <= len(q) <= 300:
            return "brain_search"
    m = _RE_SIFRA.search(t)
    if m and _RE_SQL_HINT.search(t):
        return "sql_artikal"
    if _RE_SQL_COUNT.search(t):
        return "sql_count"
    return None


# --------------------------------------------------------------------------
# Intent registry + semantic intent
# --------------------------------------------------------------------------
def registry_intent(text):
    """Best-effort ``gama_intent.classify`` → dict or ``None``."""
    try:
        from gama_intent import classify as _classify
        r = _classify(str(text or ""))
        if not isinstance(r, dict):
            return None
        name = str(r.get("intent") or "")
        if not name or name in ("prazno", "opce"):
            return None
        return {"intent": name, "engine": str(r.get("engine") or ""),
                "confidence": float(r.get("confidence") or 0.0),
                "tool": r.get("tool")}
    except Exception:
        return None


def predicted_route(text):
    """Best-effort ``gama_router2.classify`` → engine name or ``None``."""
    try:
        from gama_router2 import classify as _classify
        r = _classify(str(text or ""))
        return str((r or {}).get("engine") or "") or None
    except Exception:
        return None


_EMBED_FN = None            # optional injection (tests); fn(list[str]) -> list[vec] | None
_EMBED_DOWN_UNTIL = [0.0]
_EMBED_LOCK = threading.Lock()
_QUERY_CACHE = {}
_CATALOG = {"ts": 0.0, "items": [], "vecs": None, "hash": "", "det": {}}

# Curated semantic catalog for the *deterministic* intents only. Short registry
# names embed poorly ("sql koliko"), so each entry carries natural Bosnian
# example utterances. The name stays the registry name.
_SEMANTIC = [
    ("sql_koliko", "motor", "koliko ima kupaca, koliko artikala, broj zapisa u bazi", True),
    ("sql_cijena", "motor", "koja je cijena, koliko kosta, vpc mpc za sifru artikla", True),
    ("sql_zaliha", "motor", "ima li na stanju, zaliha, lager, stanje artikla", True),
    ("sql_upit", "motor", "sql upit, select iz baze, podaci iz baze vp2026", True),
    ("fleet_status", "hc", "status flote, koji cvorovi rade, online masine", True),
    ("hc_otvori", "hc", "otvori program, pokreni aplikaciju, klikni na racunaru", True),
    ("hc_screenshot", "hc", "screenshot, snimak ekrana, slikaj ekran", True),
    ("hc_ukucaj", "hc", "ukucaj tekst, tipkaj u aplikaciji", True),
    ("wa_poruka", "wa", "posalji whatsapp poruku, viber, sms poruka", True),
    ("mail", "chat", "posalji email, mejl kupcu", True),
    ("media_slika", "media", "generisi sliku, naslikaj, napravi fotografiju", True),
    ("media_video", "media", "generisi video, animacija", True),
    ("media_glas", "media", "tekst u govor, glas, tts", True),
    ("napravi_ponudu", "chat", "napravi ponudu za kupca, brza ponuda", True),
    ("napravi_dokument", "chat", "napravi word excel pdf dokument, izvjestaj, tabelu", True),
    ("time_date", "hc", "koliko je sati, koji je datum danas", True),
    ("brain_search", "chat", "pretrazi memoriju, brain search, sta znamo o tome", True),
    ("mem_write", "chat", "zapamti, zapisi u memoriju", True),
]


def _norm_vec(v):
    try:
        n = sum(float(x) * float(x) for x in v) ** 0.5
        return [float(x) / n for x in v] if n else None
    except Exception:
        return None


def _http_embed(texts, timeout=None):
    body = json.dumps({"model": EMBED_MODEL, "input": list(texts)}).encode("utf-8")
    req = urllib.request.Request(
        EMBED_URL, data=body, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=(timeout or EMBED_TIMEOUT)) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    rows = (data or {}).get("data") or []
    out = []
    for row in sorted(rows, key=lambda x: x.get("index", 0)):
        out.append(_norm_vec(row.get("embedding") or []))
    return out if len(out) == len(texts) else None


def embed_texts(texts, timeout=None):
    """Embed a batch; ``None`` on failure/cooldown/disabled. Never raises."""
    texts = [str(t or "") for t in (texts or [])]
    if not texts:
        return None
    if str(os.environ.get("GAMA_SHADOW_EMBED", EMBED_ENABLED_DEFAULT)).strip().lower() in (
            "0", "false", "no", "off"):
        return None
    fn = _EMBED_FN
    if fn is not None:
        try:
            return fn(texts)
        except Exception:
            return None
    now = time.time()
    if now < float(_EMBED_DOWN_UNTIL[0]):
        return None
    try:
        vecs = _http_embed(texts, timeout=timeout)
    except Exception:
        with _EMBED_LOCK:
            _EMBED_DOWN_UNTIL[0] = now + EMBED_COOLDOWN
        return None
    if not vecs:
        with _EMBED_LOCK:
            _EMBED_DOWN_UNTIL[0] = now + EMBED_COOLDOWN
    return vecs


def _catalog_items():
    """Semantic catalog as [(name, engine, text)] (curated deterministic intents)."""
    now = time.time()
    if _CATALOG["items"] and (now - _CATALOG["ts"]) < 600:
        return _CATALOG["items"]
    items = [(n, e, t) for n, e, t, _d in _SEMANTIC]
    _CATALOG["items"] = items
    _CATALOG["det"] = {n: bool(d) for n, _e, _t, d in _SEMANTIC}
    _CATALOG["ts"] = now
    return items


def _catalog_vecs(items):
    """Embed the intent catalog once; memory + disk cache (0600). Never raises."""
    if not items:
        return None
    sig = hashlib.sha256(
        (EMBED_MODEL + "|" + "|".join(t for _n, _e, t in items)).encode("utf-8")).hexdigest()[:16]
    if _CATALOG.get("vecs") and _CATALOG.get("hash") == sig:
        return _CATALOG["vecs"]
    if _EMBED_FN is None:
        try:
            with open(EMBED_CACHE_PATH, encoding="utf-8") as f:
                c = json.load(f)
            if (c.get("hash") == sig and c.get("model") == EMBED_MODEL
                    and len(c.get("vecs") or []) == len(items)):
                _CATALOG["vecs"], _CATALOG["hash"] = c["vecs"], sig
                return c["vecs"]
        except Exception:
            pass
    texts = [t for _n, _e, t in items]
    vecs = None
    try:  # chunked: one 33-item request takes ~4 s on the shared embedder
        acc = []
        for i in range(0, len(texts), EMBED_CHUNK):
            part = text_batch = texts[i:i + EMBED_CHUNK]
            got = embed_texts(text_batch, timeout=EMBED_TIMEOUT_CATALOG)
            if not got or len(got) != len(part):
                acc = None
                break
            acc.extend(got)
        vecs = acc
    except Exception:
        vecs = None
    if not vecs:
        return None
    _CATALOG["vecs"], _CATALOG["hash"] = vecs, sig
    if _EMBED_FN is None:  # never persist injected/test vectors
        try:
            d = os.path.dirname(EMBED_CACHE_PATH)
            if d:
                os.makedirs(d, exist_ok=True)
            tmp = "%s.tmp.%d" % (EMBED_CACHE_PATH, os.getpid())
            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump({"model": EMBED_MODEL, "hash": sig, "vecs": vecs}, f)
            os.chmod(tmp, 0o600)
            os.replace(tmp, EMBED_CACHE_PATH)
        except Exception:
            pass
    return vecs


def _cosine(a, b):
    try:
        return float(sum(x * y for x, y in zip(a, b, strict=False)))
    except Exception:
        return 0.0


def embed_intent(text):
    """Return ``(intent_name, similarity)`` or ``(None, 0.0)``. Never raises."""
    t = str(text or "").strip()
    if not t:
        return None, 0.0
    with _EMBED_LOCK:
        hit = _QUERY_CACHE.get(t)
    qv = hit
    if qv is None:
        got = embed_texts([t])
        qv = got[0] if got else None
        if qv:
            with _EMBED_LOCK:
                if len(_QUERY_CACHE) > EMBED_CACHE_MAX:
                    _QUERY_CACHE.clear()
                _QUERY_CACHE[t] = qv
    if not qv:
        return None, 0.0
    items = _catalog_items()
    if not items:
        return None, 0.0
    vecs = _catalog_vecs(items)
    if not vecs or len(vecs) != len(items):
        return None, 0.0
    best, best_sim = None, 0.0
    for (name, _engine, _txt), cv in zip(items, vecs, strict=False):
        if not cv:
            continue
        sim = _cosine(qv, cv)
        if sim > best_sim:
            best, best_sim = name, sim
    if not best:
        return None, 0.0
    return best, round(float(best_sim), 4)


# --------------------------------------------------------------------------
# Tier approximation (only used when caller does not pass the real tier)
# --------------------------------------------------------------------------
_DESTR_RE = re.compile(
    r"(rm\s+-rf|mkfs|\bdd\s+[^\n]*of=/dev/|shutdown|reboot|poweroff|"
    r"drop\s+(table|database|schema)|truncate\s+table|obrisi\s+sve|"
    r"format\s+[a-z]:|wipefs|\bshred\b)", re.I)
_SEND_RE = re.compile(
    r"(posalji|posaljite|send|objavi|publish)\b.{0,40}"
    r"(mail|email|mejl|wa|whatsapp|viber|sms|poruk|objav|post)", re.I)
_DRAFT_RE = re.compile(
    r"(napravi|napravi\s+mi|sastavi|pripremi|generisi|generiši|izradi|draft)\s+"
    r"(ponud|faktur|racun|račun|word|excel|pdf|dokument|izvjesta|izvještaj|plan)", re.I)


# Explicit negative feedback ("ne", "nije tačno", "pogrešno", "ne razumiješ").
# Evaluated at hook time so the journal stores only a boolean + code, never text.
_NEG_BARE = re.compile(r"^\s*(ne|nije)\s*[.!]*\s*$", re.I)
_NEG_HEAD = re.compile(
    r"^\s*(ne[,.!]|ne\s+[a-z]|nije\s+(tacno|tačno|dobro|ok|tako|uspjelo|uspelo)|"
    r"netacno|netačno|pogresno|pogrešno|greska|greška|to\s+nije\s+(tacno|tačno))", re.I)
_NEG_ANY = re.compile(
    r"(ne\s+razumijes|ne\s+razumiješ|ne\s+shvatas|ne\s+shvataš|"
    r"pogresan\s+odgovor|pogrešan\s+odgovor|to\s+nije\s+(tacno|tačno)|"
    r"nije\s+(tacno|tačno)|netacno|netačno|pogresno|pogrešno)", re.I)


def negative_feedback(text):
    """Return ``"explicit"`` / ``"bare"`` / ``""``. Pure; never raises."""
    t = str(text or "").strip()
    if not t:
        return ""
    if _NEG_BARE.match(t):
        return "bare"
    if _NEG_HEAD.match(t):
        return "explicit"
    if len(t) <= 300 and _NEG_ANY.search(t):
        return "explicit"
    return ""


def derive_tier(text):
    t = str(text or "").translate(_FOLD).lower()
    if _DESTR_RE.search(t):
        return "IRREVERSIBLE"
    if _SEND_RE.search(t):
        return "SEND"
    if _DRAFT_RE.search(t):
        return "DRAFT"
    return "READ"


# --------------------------------------------------------------------------
# Decision: would the request be deterministic?
# --------------------------------------------------------------------------
def _decide(intent, sc_pat, emb_intent, emb_sim, route, threshold):
    """Return ``(bool, reason)``. Conservative — only strong signals count."""
    if sc_pat:
        return True, "sc:%s" % sc_pat
    if (intent and str(intent.get("engine") or "") in DET_ENGINES
            and float(intent.get("confidence") or 0.0) >= 0.75):
        return True, "intent:%s" % intent.get("intent")
    if (intent and str(intent.get("tool") or "") in DET_TOOLS
            and float(intent.get("confidence") or 0.0) >= 0.75):
        return True, "intent_tool:%s" % intent.get("tool")
    if emb_intent and emb_sim >= threshold:
        _catalog_items()
        if _CATALOG.get("det", {}).get(emb_intent):
            return True, "embed:%s@%.3f" % (emb_intent, emb_sim)
    if str(route or "").lower() in ("deterministic", "shortcircuit"):
        return True, "route:deterministic"
    return False, ""


# --------------------------------------------------------------------------
# Journal I/O
# --------------------------------------------------------------------------
def log_path(path=None):
    return path or os.environ.get("GAMA_SHADOW_LOG") or DEFAULT_LOG


def append_record(rec, path=None):
    """Append one JSON line under an exclusive lock. Returns True on success."""
    target = log_path(path)
    line = json.dumps(rec, ensure_ascii=False, separators=(",", ":")) + "\n"
    try:
        d = os.path.dirname(target)
        if d:
            os.makedirs(d, exist_ok=True)
        with _WRITE_LOCK, open(target, "a", encoding="utf-8") as f:
            with contextlib.suppress(OSError):
                fcntl.flock(f.fileno(), fcntl.LOCK_EX)
            f.write(line)
            f.flush()
            with contextlib.suppress(OSError):
                fcntl.flock(f.fileno(), fcntl.LOCK_UN)
        return True
    except Exception:
        return False


def text_hash(text):
    return hashlib.sha256(str(text or "").encode("utf-8", "replace")).hexdigest()[:HASH_HEX]


def build_record(text, sid="", *, tier=None, route_taken=None, model=None,
                 prompt_tokens=0, completion_tokens=0, embed=True):
    """Build the shadow record. Pure; never raises for normal inputs."""
    t = str(text or "")
    intent = registry_intent(t)
    sc_pat = sc_pattern(t)
    route_pred = predicted_route(t)
    emb_intent, emb_sim = (None, 0.0)
    _embed_allowed = str(os.environ.get("GAMA_SHADOW_EMBED", EMBED_ENABLED_DEFAULT)).strip().lower() not in (
        "0", "false", "no", "off")
    if embed and _embed_allowed:
        try:
            emb_intent, emb_sim = embed_intent(t)
        except Exception:
            emb_intent, emb_sim = None, 0.0
        emb_status = "ok" if emb_intent else "error"
    else:
        emb_status = "skipped" if not embed else "off"
    real_route = str(route_taken or "")
    route = real_route or route_pred or ""
    det, reason = _decide(intent, sc_pat, emb_intent, emb_sim, route, EMBED_THRESHOLD)
    neg = negative_feedback(t)
    return {
        "ts": int(time.time()),
        "sid": str(sid or "")[:64],
        "text_hash": text_hash(t),
        "len": len(t),
        "intent_registry_match": (intent or {}).get("intent"),
        "sc_pattern_match": sc_pat,
        "embed_intent": emb_intent,
        "embed_sim": float(emb_sim or 0.0),
        "would_be_deterministic": bool(det),
        "tier": str(tier or derive_tier(t)),
        "route_taken": route,
        "model": str(model or ""),
        "prompt_tokens": int(prompt_tokens or 0),
        "completion_tokens": int(completion_tokens or 0),
        "intent_confidence": float((intent or {}).get("confidence") or 0.0),
        "intent_engine": str((intent or {}).get("engine") or ""),
        "det_reason": reason,
        "is_negative": bool(neg),
        "neg_kind": neg,
        "is_test": bool(is_test(sid, t)),
        "embed_status": emb_status,
        "route_source": "actual" if real_route else "predicted",
        "tier_source": "actual" if tier else "shadow_l0",
        "schema": SCHEMA,
    }


def _embed_mode():
    return str(os.environ.get("GAMA_SHADOW_EMBED_MODE", EMBED_MODE_DEFAULT)).strip().lower()


def _embed_enabled():
    return str(os.environ.get("GAMA_SHADOW_EMBED", EMBED_ENABLED_DEFAULT)).strip().lower() not in (
        "0", "false", "no", "off")


def _worker_loop():
    while True:
        item = _QUEUE.get()
        try:
            if item is None:
                return
            text, sid, meta, path = item
            rec = build_record(text, sid, **meta)
            if rec and append_record(rec, path):
                _STATS["written"] += 1
            else:
                _STATS["errors"] += 1
        except Exception:
            _STATS["errors"] += 1
        finally:
            _QUEUE.task_done()


def _ensure_worker():
    with _WORKER_LOCK:
        w = _WORKER[0]
        if w is None or not w.is_alive():
            w = threading.Thread(target=_worker_loop, name="gama-shadow-embed", daemon=True)
            _WORKER[0] = w
            w.start()
        return w


def _drain(timeout=3.0):
    """Best-effort flush at interpreter exit; never blocks longer than timeout."""
    try:
        deadline = time.time() + float(timeout)
        while time.time() < deadline and _QUEUE.unfinished_tasks:
            time.sleep(0.02)
    except Exception:
        pass


atexit.register(_drain)


def shadow_stats():
    """Observability for /health (queue, dropped, errors)."""
    return {"mode": _embed_mode(), "embed": _embed_enabled(), "queue": _QUEUE.qsize(),
            "max": QUEUE_MAX, "stats": dict(_STATS)}



# TEST_REAL_SPLIT_V1 (2026-11-15): razdvoji test od realnog prometa.
_TEST_SID_PREFIXES = ("test", "probe", "eval", "sigjit", "ingress-test", "soak", "bench", "mock", "demo")
_TEST_TEXT_MARKERS = ("TEST_", "test_", "probe", "smoke")


def is_test(sid="", text=""):
    """True ako je zahtjev test/probe (ne racuna se u realne metrike)."""
    s = str(sid or "").strip().lower()
    if s and any(s.startswith(p) for p in _TEST_SID_PREFIXES):
        return True
    t = str(text or "")
    if any(m in t for m in _TEST_TEXT_MARKERS):
        return True
    return False

def shadow_hook(text, sid="", *, log_path=None, **meta):
    """Read-only shadow hook.

    Records one observation and returns it (or ``None`` on any failure). The
    return value is informational; callers must not branch on it — it is not a
    routing decision. Nothing about the request, session or response changes.

    With ``GAMA_SHADOW_EMBED_MODE=async`` (default) the record is queued and
    written by a daemon thread — embedding costs ~0.4 s and must never sit in
    the request path. ``sync`` embeds inline; ``off`` skips embedding. Any
    failure is fail-open. In async mode the immediate return is a queued marker
    (``{"queued": True, ...}``), not the final record.
    """
    try:
        if _embed_mode() == "async" and _embed_enabled():
            try:
                _ensure_worker()
                _QUEUE.put_nowait((text, sid, meta, log_path))
                _STATS["queued"] += 1
                return {"queued": True, "ts": int(time.time()),
                        "sid": str(sid or "")[:64], "text_hash": text_hash(str(text or "")),
                        "embed_status": "pending", "would_be_deterministic": None}
            except queue.Full:
                _STATS["dropped"] += 1
                # fall through: still write the base record synchronously (no embed)
                meta = dict(meta)
                meta["embed"] = False
        rec = build_record(text, sid, **meta)
    except Exception:
        return None
    if not append_record(rec, log_path):
        return None
    return rec


# --------------------------------------------------------------------------
# Report
# --------------------------------------------------------------------------
def _day_start(ts=None):
    lt = time.localtime(ts if ts is not None else time.time())
    return time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday, 0, 0, 0, 0, 0, -1))


def _read_records(path=None, since=None):
    target = log_path(path)
    out, bad = [], 0
    try:
        with open(target, encoding="utf-8", errors="replace") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    rec = json.loads(line)
                except Exception:
                    bad += 1
                    continue
                if not isinstance(rec, dict):
                    bad += 1
                    continue
                try:
                    ts = int(rec.get("ts") or 0)
                except Exception:
                    ts = 0
                if since is not None and ts < int(since):
                    continue
                rec["_ts"] = ts
                out.append(rec)
    except FileNotFoundError:
        return [], 0
    except OSError:
        return [], bad
    return out, bad


def _pct(n, d):
    return round(100.0 * n / d, 2) if d else 0.0


def report(days=None, since=None, path=None):
    """Aggregate the shadow journal. ``days=None`` → today; ``days=N`` → last N days."""
    if since is None:
        since = _day_start()
        if days:
            since = time.time() - float(days) * 86400.0
    recs_all, bad = _read_records(path, since=since)
    # TEST_REAL_SPLIT_V1: realne metrike iskljucuju test/probe zapise.
    recs = [r for r in recs_all if not r.get("is_test")]
    recs_test = [r for r in recs_all if r.get("is_test")]
    total = len(recs)
    det = [r for r in recs if r.get("would_be_deterministic") is True]
    by_pattern = Counter((r.get("sc_pattern_match") or "none") for r in det)
    by_intent = Counter((r.get("intent_registry_match") or "none") for r in det)
    by_embed = Counter((r.get("embed_intent") or "none") for r in det if r.get("embed_intent"))
    by_tier = Counter((r.get("tier") or "?") for r in recs)
    by_route = Counter((r.get("route_taken") or "?") for r in recs)
    toks = sum(int(r.get("prompt_tokens") or 0) + int(r.get("completion_tokens") or 0) for r in recs)
    det_toks = sum(int(r.get("prompt_tokens") or 0) + int(r.get("completion_tokens") or 0) for r in det)
    reasons = Counter((r.get("det_reason") or "none") for r in det)
    emb_status = Counter((r.get("embed_status") or "unknown") for r in recs)
    emb_ok = sum(1 for r in recs if r.get("embed_intent"))
    ts_list = [r["_ts"] for r in recs if r.get("_ts")]
    return {
        "schema": "shadow-report-v3",
        "total_all": len(recs_all),
        "total_test_excluded": len(recs_test),
        "generated": datetime.now().astimezone().isoformat(timespec="seconds"),
        "window": {"since": int(since), "since_iso": datetime.fromtimestamp(since).astimezone().isoformat(timespec="seconds"),
                   "days": days},
        "log": log_path(path),
        "total": total,
        "bad_lines": bad,
        "first_ts": min(ts_list) if ts_list else None,
        "last_ts": max(ts_list) if ts_list else None,
        "would_be_deterministic": len(det),
        "would_be_deterministic_pct": _pct(len(det), total),
        "by_pattern": dict(by_pattern.most_common()),
        "by_intent": dict(by_intent.most_common()),
        "by_embed_intent": dict(by_embed.most_common()),
        "by_tier": dict(by_tier.most_common()),
        "by_route": dict(by_route.most_common()),
        "by_reason": dict(reasons.most_common()),
        "by_embed_status": dict(emb_status.most_common()),
        "tokens": {"observed_total": toks, "observed_in_deterministic": det_toks},
        "embed": {"enabled": str(os.environ.get("GAMA_SHADOW_EMBED", EMBED_ENABLED_DEFAULT)).strip().lower()
                  not in ("0", "false", "no", "off"),
                  "matched": emb_ok, "pct": _pct(emb_ok, total),
                  "threshold": EMBED_THRESHOLD},
    }


def _fmt_report(rep):
    lines = []
    lines.append("SHADOW REPORT  window=%s → now  log=%s" % (rep["window"]["since_iso"], rep["log"]))
    lines.append("total=%d  would_be_deterministic=%d (%.2f%%)  bad_lines=%d"
                 % (rep["total"], rep["would_be_deterministic"], rep["would_be_deterministic_pct"], rep["bad_lines"]))
    if rep["total"]:
        lines.append("tokens: observed=%d (in deterministic subset=%d)"
                     % (rep["tokens"]["observed_total"], rep["tokens"]["observed_in_deterministic"]))
    lines.append("")
    for title, key in (("BY PATTERN", "by_pattern"), ("BY INTENT", "by_intent"),
                       ("BY EMBED INTENT", "by_embed_intent"), ("BY TIER", "by_tier"),
                       ("BY ROUTE", "by_route"), ("BY REASON", "by_reason"),
                       ("BY EMBED STATUS", "by_embed_status")):
        data = rep.get(key) or {}
        if not data:
            continue
        lines.append(title)
        for k, v in data.items():
            lines.append("  %-28s %d" % (k, v))
        lines.append("")
    if not rep["total"]:
        lines.append("NEMA ZAPISA: shadow.jsonl je prazan ili nijedan zapis nije u traženom prozoru.")
        lines.append("Objašnjenje: shadow se puni tek kad se pozove shadow_hook iz harnessa")
        lines.append("(integracija dolazi kasnije) ili ručno: --text \"...\".")
    return "\n".join(lines).rstrip() + "\n"


def write_out(rep, path=None):
    target = path or DEFAULT_OUT
    try:
        d = os.path.dirname(target)
        if d:
            os.makedirs(d, exist_ok=True)
        tmp = "%s.tmp.%d" % (target, os.getpid())
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(rep, f, ensure_ascii=False, indent=2)
            f.write("\n")
        os.chmod(tmp, 0o600)
        os.replace(tmp, target)
        return target
    except Exception:
        return None


def main(argv=None):
    ap = argparse.ArgumentParser(description="GAMA shadow mode (read-only observation)")
    ap.add_argument("--report", action="store_true", help="ispiši agregat")
    ap.add_argument("--days", type=float, default=None, help="zadnjih N dana (default: danas)")
    ap.add_argument("--json", action="store_true", help="JSON izlaz")
    ap.add_argument("--log", default=None, help="putanja shadow.jsonl")
    ap.add_argument("--out", default=None, help="upiši report JSON (0600)")
    ap.add_argument("--text", default=None, help="ručno zabilježi jedan upit")
    ap.add_argument("--sid", default="manual", help="sid za --text")
    ap.add_argument("--no-embed", action="store_true", help="preskoči semantički intent")
    ap.add_argument("--mode", choices=("sync", "async", "off"), default=None,
                    help="embed mode (default: sync za --text, env za --report)")
    ap.add_argument("--tier", default=None, help="stvarni tier (ako ga caller zna)")
    ap.add_argument("--route", default=None, help="stvarna ruta (ako je caller zna)")
    ap.add_argument("--model", default=None, help="model koji je stvarno odgovorio")
    ap.add_argument("--prompt-tokens", type=int, default=0)
    ap.add_argument("--completion-tokens", type=int, default=0)
    args = ap.parse_args(argv)

    if args.text is not None:
        if args.mode:
            os.environ["GAMA_SHADOW_EMBED_MODE"] = args.mode
        else:
            os.environ.setdefault("GAMA_SHADOW_EMBED_MODE", "sync")
        rec = shadow_hook(
            args.text, args.sid, tier=args.tier, route_taken=args.route, model=args.model,
            prompt_tokens=args.prompt_tokens, completion_tokens=args.completion_tokens,
            embed=not args.no_embed, log_path=args.log)
        if args.json:
            print(json.dumps(rec, ensure_ascii=False, indent=2))
        else:
            print("zapisano: det=%s reason=%s pattern=%s intent=%s embed=%s@%.3f tier=%s status=%s"
                  % (rec and rec.get("would_be_deterministic"), rec and rec.get("det_reason"),
                     rec and rec.get("sc_pattern_match"), rec and rec.get("intent_registry_match"),
                     rec and rec.get("embed_intent"), (rec or {}).get("embed_sim") or 0.0,
                     rec and rec.get("tier"), rec and rec.get("embed_status")))
        return 0 if rec else 1

    rep = report(days=args.days, path=args.log)
    if args.out:
        write_out(rep, args.out)
    if args.json:
        print(json.dumps(rep, ensure_ascii=False, indent=2))
    else:
        print(_fmt_report(rep), end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
