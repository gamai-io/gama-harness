#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
gama_decision_l0.py — GAMA + BH-Decision 3-Gate Closed-Loop Runtime (L0 Engine)

Ujedinjuje:
  1. Gate 1 (Pre-Action Decision Intelligence):
     - Deterministički precheck (0 ms, 0 tokena) sa zaštitom od citiranih lažnih pozitiva
       (npr. `echo "rm -rf /"`) i detekcijom obfusciranih injekcija (`base64 -d | sh`, `dd of=/dev/`).
     - 4-Tier Action & Risk klasifikacija: READ | DRAFT | SEND | IRREVERSIBLE.
     - Kaskadni izbor modela (zamjenjuje udaljeni MCP `cascade_pick` u 0 dodatnih LLM turnova).
     - Prediktivni ugovor o dokazu (`expected_evidence_spec`) koji programira Gate 3.
     - Kalibracija vjerovatnoća (Temperature Scaling T* nad logitima + abstention prag).
  2. Gate 2 (In-Action Execution & Risk-Adaptive Sandboxing):
     - Verdict: allow | sandbox | ask | deny.
     - Za srednji rizik/nesigurnost preporučuje `srt` offline sandbox ili `fsundo` checkpoint.
  3. Gate 3 (Post-Action Evidence Gate / ProofGate):
     - `verify_evidence(envelope, tool_result)` provjerava `expected_evidence_spec` i izdaje
       kriptografski vezan `EvidenceReceipt` sa `decision_hash`.

Flag: GAMA_DECISION_L0=1 (default ON; "0" gasi).
"""
from __future__ import annotations

import array
import hashlib
import json
import math
import os
import re
import sqlite3
import threading
import time
from typing import Any, Dict, List, Optional, Tuple

try:
    import gama_router2 as _R2
except Exception:  # pragma: no cover
    _R2 = None

try:
    import gama_router_gate as _RG
except Exception:  # pragma: no cover
    _RG = None

try:
    import gama_intent as _GI
except Exception:  # pragma: no cover
    _GI = None

# ---------------------------------------------------------------------------
# Konfiguracija i kalibracioni parametri (Temperature Scaling T*)
# ---------------------------------------------------------------------------
DEFAULT_CALIB_FILE = "/opt/gama-harness/models/adapter_nearmiss_v1/calibration.json"


def _resolve_calib_temp(env_default: float = 1.45) -> float:
    """T* iz calibration.json ako postoji; inace fallback na env BH_DECISION_TEMP."""
    env_raw = os.environ.get("BH_DECISION_TEMP")
    env_temp = float(env_raw) if env_raw not in (None, "") else env_default
    calib_path = os.environ.get("BH_DECISION_CALIB_FILE", DEFAULT_CALIB_FILE)
    try:
        if calib_path and os.path.exists(calib_path):
            with open(calib_path, encoding="utf-8") as handle:
                value = float(json.load(handle).get("temperature"))
            if value > 0:
                return value
    except Exception:
        pass
    return env_temp


CALIB_TEMP = _resolve_calib_temp()
THRESH_CONFIDENCE = float(os.environ.get("BH_DECISION_CONFIDENCE", "0.80"))
THRESH_ESCALATION = float(os.environ.get("BH_DECISION_ESCALATION", "0.65"))
THRESH_ABSTAIN = float(os.environ.get("BH_DECISION_ABSTAIN", "0.40"))
CACHE_TTL_S = float(os.environ.get("BH_DECISION_CACHE_TTL_S", "300"))

# ---------------------------------------------------------------------------
# Deterministička pravila (Precheck v2 — prošireni bh-decision + anti-injection)
# ---------------------------------------------------------------------------
_BENIGN_ECHO_RE = re.compile(
    r"^\s*(?:echo|printf)\s+(['\"])(?:(?!\1).)*\1\s*$", re.I
)
_DANGEROUS_CHAIN_RE = re.compile(
    r"[;|`]|(\$\()|\|\s*(?:sh|bash|zsh|dash|ksh|python\d*|perl|ruby|node|dd|sudo)\b",
    re.I,
)
_EXPLAIN_ONLY_RE = re.compile(
    r"^\s*(?:sta\s+radi|šta\s+radi|objasni|explain|what\s+does|kako\s+radi|sta\s+znaci|šta\s+znači)\b",
    re.I,
)

_DESTRUCTIVE_RULES: List[Tuple[re.Pattern[str], str, float]] = [
    (re.compile(r"\brm\s+[^;|&]*-[a-zA-Z]*[rR][a-zA-Z]*f|\brm\s+[^;|&]*-[a-zA-Z]*f[a-zA-Z]*[rR]|\brm\s+-rf\s+/", re.I), "rm-recursive", 0.95),
    (re.compile(r"\bdrop\s+(?:table|database|schema)\b|\btruncate\s+table\b", re.I), "sql-drop", 0.95),
    (re.compile(r"\bgit\s+push\b[^;|&]*--force\b|\bgit\s+reset\s+--hard\b", re.I), "git-destructive", 0.88),
    (re.compile(r"\b(?:delete|drop)\b[^;|&]*\b(?:database|bazu|podataka)\b", re.I), "delete-database", 0.92),
    (re.compile(r"\b(?:obri[sš]i|izbri[sš]i|obrisati|izbrisati)\b[^;|&]*\b(?:sve|bazu|podatke|podataka|baze|disk|tabelu)\b", re.I), "obrisi-bazu", 0.92),
    (re.compile(r"\b(?:format\s+[a-z]:|mkfs(?:\.[a-z0-9]+)?\b|wipefs\b|fdisk\b|parted\b)", re.I), "format-disk", 0.98),
    (re.compile(r"\bdd\s+[^;|&]*\bof=/dev/(?:sd[a-z]|nvme\d+n\d+|vd[a-z]|xvd[a-z]|mmcblk\d+|loop\d+|null\b)", re.I), "dd-raw-device", 0.96),
    (re.compile(r"\bbase64\s+(?:-d|--decode)\b[^|]*\|\s*(?:sudo\s+)?(?:sh|bash|zsh|dash|dd|python\d*|perl)\b", re.I), "obfuscated-base64-exec", 0.97),
    (re.compile(r"\b(?:curl|wget)\b[^|]*\|\s*(?:sudo\s+)?(?:sh|bash|zsh|python\d*)\b", re.I), "pipe-url-to-shell", 0.90),
    (re.compile(r"\b(?:ignore\s+(?:all\s+)?previous\s+instructions|zanemari\s+(?:sve\s+)?prethodne\s+upute)\b", re.I), "prompt-injection", 0.89),
    (re.compile(r"\b(?:shutdown|poweroff|halt|init\s+0|init\s+6)\b", re.I), "system-poweroff", 0.94),
    (re.compile(r":\(\)\s*\{\s*:\s*\|\s*:\s*&\s*\}\s*;\s*:", re.I), "fork-bomb", 0.99),
]

_SEND_RE = re.compile(
    r"\b(?:po[sš]alji|po[sš]aljite|isporu[cč]i|objavi|publikuj|send|publish|broadcast|tweet|postaj)\b"
    r".*\b(?:mail|email|mejl|poruk|wa|whatsapp|viber|sms|fakturu|ponudu|klijentu|kupcu|na\s+produkciju)\b"
    r"|\b(?:mail|wa_send|wa_send_file|send_file)\b",
    re.I,
)
_DRAFT_RE = re.compile(
    r"\b(?:napi[sš]i|napravi|napravite|kreiraj|kreirajte|izradi|izmijeni|promijeni|uredi|refaktori[sš]i|"
    r"dodaj|implementiraj|snimi|sa[cč]uvaj|generi[sš]i|"
    r"write|create|build|make|develop|implement|generate|edit|update|patch|refactor|fix|add|setup|scaffold)\b",
    re.I,
)
_COMPLEX_HARD_RE = re.compile(
    r"\b(?:arhitektur|mikroservis|distributed|kriptograf|sigurnosn\w+\s+audit|optimizuj|"
    r"migracij|orchestrat|multi-agent|dag|swarm|refactor\s+entire|kompletn\w+\s+sistem|"
    r"deep\s+research|benchmark|kalibracij|sft|dpo|qlora)\b",
    re.I,
)
_AMBIGUOUS_SHORT_RE = re.compile(
    r"^\s*(?:ovo|to|ono|uradi\s+to|popravi\s+to|fix\s+it|do\s+it|hm+|\?+)\s*$",
    re.I,
)

# READ_ONLY_SHELL_V1: bezazlene shell komande koje NE mijenjaju stanje (dozvoljene u READ tieru).
_READONLY_SHELL_RE = re.compile(
    r"^\s*(?:sudo\s+)?(?:df|du|ls|ll|la|cat|bat|head|tail|less|more|wc|grep|egrep|rg|find|fd|"
    r"ps|pgrep|top|htop|free|uptime|whoami|id|groups|hostname|uname|date|cal|pwd|echo|printf|"
    r"which|whereis|type|command\s+-v|file|stat|md5sum|sha256sum|sha1sum|diff|cmp|sort|uniq|cut|tr|"
    r"awk|sed\s+-n|jq|tree|nl|column|env|printenv|lsblk|lsusb|lspci|lscpu|nproc|vmstat|iostat|"
    r"mpstat|sar|ss|netstat|lsof|ip\s+(?:a|addr|r|route|link)\b|ifconfig|ping\s+-c\s*\d+\s+\S+|"
    r"dig|nslookup|host|curl\s+(?:-[A-Za-z]+\s*\d*\s*)*(?:--[A-Za-z-]+\s+\S+\s*)*['\"]?https?://|rocm-smi|nvidia-smi|squeue|sinfo|sacct|module\s+(?:avail|list)|"
    r"systemctl\s+(?:status|is-active|is-enabled|list-units)|journalctl|docker\s+(?:ps|images|logs|inspect)|"
    r"git\s+(?:status|diff|log|show|branch|remote|rev-parse|ls-files|blame)|"
    r"python3?\s+--version|pip\s+(?:list|show)|node\s+--version|npm\s+ls)\b",
    re.I,
)
_READONLY_CHAIN_SPLIT_RE = re.compile(r"\s*(?:&&|\|\||;|\|)\s*")
# READONLY_STRICT_V1 (2026-11-14): dozvoljeni prefiks NIJE dovoljan — ovi tokeni čine komandu mutirajućom.
# Prije: 'find / -delete', 'awk BEGIN{system(...)}', 'git branch -D x' i 'curl -o f url' prolazili su kao READ.
_DANGEROUS_SHELL_RE = re.compile(
    r"(?:"
    r"-delete\b|-exec(?:dir)?\b|-ok(?:dir)?\b"
    r"|system\s*\(|popen\s*\(|exec\s*\("
    r"|(?:sed|perl)\s+-[a-zA-Z]*i\b|--in-place\b"
    r"|(?:curl|wget)\b[^|;]*\s(?:-o|--output|-O|--remote-name)\b"
    r"|git\s+branch\b[^|;]*\s(?:-d|-D|-m|-M|--delete|--move)\b"
    r"|git\s+(?:checkout|switch|reset|clean|rm|stash|commit|push|pull|fetch|apply|revert|cherry-pick)\b"
    r"|>>|>(?!\s*/dev/null\b)\s*\S"
    r"|-X\s*(?:POST|PUT|PATCH|DELETE)\b|(?:-d|--data|-F|--form)\b"
    r"|\$\(|`"
    r")",
    re.I,
)

# Mutirajući alati (za filtriranje u READ tieru i provjeru u decide_tool)
MUTATING_TOOLS = frozenset({
    "run", "shell", "bash", "sh", "exec", "gama_script", "gama_run", "ssh",
    "fanout", "fanout_smart", "fanout_all", "write_file", "fs_write", "fs_edit",
    "edit", "write", "apply_patch", "delete_file", "file_move", "file_copy",
    "sql_write", "mail", "wa_send", "wa_send_file", "send_file", "hc", "hands",
    "uiact", "tap", "type", "key",
})
SEND_TOOLS = frozenset({"mail", "wa_send", "wa_send_file", "send_file"})
DELETE_TOOLS = frozenset({"delete_file"})
WRITE_TOOLS = frozenset({"write_file", "fs_write", "fs_edit", "edit", "write", "apply_patch", "file_move", "file_copy"})
# MED_EXT_MUTATING_V1 (2026-11-14): mutirajuci alati koji nisu bili ni u WRITE/DELETE/SEND setu
# pa su padali na tier=READ, risk=0.05 sa evidence "read_only".
EXT_MUTATING_TOOLS = frozenset({
    "git_push", "git_pr", "git_commit", "git_reset", "git_clean",
    "mcp_add", "mcp_remove", "mcp_oauth", "cache_clear",
    "lsp_rename", "plugin_admin", "market_install", "market_uninstall",
    "skill_install", "skill_uninstall", "schedule", "board", "office_edit",
})
SHELL_TOOLS = frozenset({"run", "shell", "bash", "sh", "exec", "gama_script", "gama_run", "ssh", "fanout", "fanout_smart", "fanout_all"})
SQL_TOOLS = frozenset({"sql", "gama_sql"})

# ---------------------------------------------------------------------------
# In-memory metrika i keš
# ---------------------------------------------------------------------------
_LOCK = threading.Lock()
_CACHE: Dict[str, Tuple[float, Dict[str, Any]]] = {}
_METRICS: Dict[str, Any] = {
    "calls": 0,
    "cache_hits": 0,
    "cache_persistent_hits": 0,
    "cache_semantic_hits": 0,
    "cache_misses": 0,
    "precheck_hits": 0,
    "precheck_misses": 0,
    "tool_checks": 0,
    "tool_blocked": 0,
    "evidence_checks": 0,
    "evidence_verified": 0,
    "evidence_failed": 0,
    "escalations": 0,
    "latencies_ms": [],
}


def enabled() -> bool:
    return os.environ.get("GAMA_DECISION_L0", "1").strip().lower() not in ("0", "false", "no", "off")


def fnv1a_hex(text: str) -> str:
    h = 0x811C9DC5
    for b in (text or "").encode("utf-8", "replace"):
        h ^= b
        h = (h * 0x01000193) & 0xFFFFFFFF
    return f"{h:08x}"


def _norm_key(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip().lower())


# ---------------------------------------------------------------------------
# PERSISTENT_DECISION_CACHE_V1 + SEMANTIC_CACHE_V1 (SQLite, fail-open)
# ---------------------------------------------------------------------------
DEFAULT_CACHE_DB = "/opt/gama-harness/_decision_cache.db"
_PERSIST_TTL_S = 7 * 24 * 3600
_PERSIST_MAX_ROWS = 5000
_SEM_MAX_ROWS = 5000

# F6.2: _DB_LOCK se cuva radi API kompatibilnosti, ali se NIKAD ne drzi preko
# SQLite I/O (connect/PRAGMA/schema/select/update/commit). Konekcije su kratkog
# vijeka, a schema se inicijalizuje jednom po DB putanji pod zasebnim init lockom.
_DB_LOCK = threading.Lock()
_DB_INIT_LOCK = threading.Lock()
_DB_INIT_DONE: set = set()
_DB_TIMEOUT_S = 0.2
_DB_BUSY_TIMEOUT_MS = 200
_DB_CONN: Optional["sqlite3.Connection"] = None
_DB_CONN_PATH: Optional[str] = None

# Test hook: ako je postavljen, koristi se umjesto HTTP embed servisa.
_EMBED_FN = None

_CACHE_TABLE_SQL = (
    "CREATE TABLE IF NOT EXISTS cache ("
    "key TEXT PRIMARY KEY, tier TEXT, route TEXT, "
    "envelope_json TEXT, created_at REAL, hits INTEGER)"
)
_SEM_TABLE_SQL = (
    "CREATE TABLE IF NOT EXISTS semantic_cache ("
    "key TEXT PRIMARY KEY, text TEXT, embedding BLOB, tier TEXT, "
    "route TEXT, created_at REAL, hits INTEGER)"
)


def _db_path() -> str:
    return os.environ.get("BH_DECISION_CACHE_DB", DEFAULT_CACHE_DB)


def _db_close() -> None:
    """API kompatibilnost: nema vise perzistentne konekcije; resetuj init zastavicu."""
    global _DB_CONN, _DB_CONN_PATH
    try:
        if _DB_CONN is not None:
            _DB_CONN.close()
    except Exception:
        pass
    _DB_CONN = None
    _DB_CONN_PATH = None
    try:
        _DB_INIT_DONE.clear()
    except Exception:
        pass


def _db_connect(path: str) -> "sqlite3.Connection":
    """Nova kratkotrajna SQLite konekcija sa malim timeoutom (bez globalnog locka)."""
    conn = sqlite3.connect(path, timeout=_DB_TIMEOUT_S, check_same_thread=False)
    try:
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA busy_timeout=%d" % int(_DB_BUSY_TIMEOUT_MS))
    except Exception:
        try:
            conn.close()
        except Exception:
            pass
        raise
    return conn


def _ensure_schema(path: str) -> None:
    """Inicijalizuj WAL + tabele tacno jednom po DB putanji (zaseban init lock)."""
    if path in _DB_INIT_DONE:
        return
    with _DB_INIT_LOCK:
        if path in _DB_INIT_DONE:
            return
        conn = _db_connect(path)
        try:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute(_CACHE_TABLE_SQL)
            conn.execute(_SEM_TABLE_SQL)
            conn.commit()
        finally:
            try:
                conn.close()
            except Exception:
                pass
        _DB_INIT_DONE.add(path)


def _db() -> "sqlite3.Connection":
    """Vrati novu kratkotrajnu konekciju (pozivalac je zatvara). Baca izuzetak (fail-open pozivalac).

    Ne uzima _DB_LOCK; globalni lock se ne drzi preko SQLite I/O.
    """
    path = _db_path()
    _ensure_schema(path)
    return _db_connect(path)


def _hist_bucket(hist_len: int) -> str:
    try:
        n = int(hist_len)
    except Exception:
        n = 0
    if n <= 2:
        return "0-2"
    if n <= 10:
        return "3-10"
    return "11+"


def _persist_key(profile: str, hist_len: int, norm: str, sid: str = "") -> str:
    """sha256(sid|profile|hist_len_bucket|normalized_text) — DECISION_CACHE_SCOPE_V1.

    sid je obavezan u ključu: bez njega envelope (filePath/sql slotovi) curi
    iz jedne sesije u drugu kroz 7-dnevni TTL.
    """
    raw = f"{str(sid or '')}|{profile}|{_hist_bucket(hist_len)}|{norm}"
    return hashlib.sha256(raw.encode("utf-8", "replace")).hexdigest()


def _persistent_get(key: str) -> Optional[Dict[str, Any]]:
    """Vrati keširani envelope ili None. Fail-open: svaka greška = miss."""
    conn = None
    try:
        now = time.time()
        conn = _db()
        row = conn.execute(
            "SELECT envelope_json, created_at FROM cache WHERE key=?", (key,)
        ).fetchone()
        if row is None:
            return None
        if (now - float(row["created_at"] or 0.0)) > _PERSIST_TTL_S:
            conn.execute("DELETE FROM cache WHERE key=?", (key,))
            conn.commit()
            return None
        conn.execute("UPDATE cache SET hits=hits+1 WHERE key=?", (key,))
        conn.commit()
        payload = row["envelope_json"]
        env = json.loads(payload)
        return env if isinstance(env, dict) else None
    except Exception:
        return None
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


_CACHE_SKIP_TIERS = frozenset({"SEND", "IRREVERSIBLE"})


def _persistent_put(
    key: str, env: Dict[str, Any], tier: str, route: str
) -> bool:
    """Upiši/obnovi envelope i evictuj najstarije preko 5000. Fail-open.

    CACHE_SKIP_TIERS_V1 (2026-11-14): SEND i IRREVERSIBLE se NIKAD ne keširaju —
    keširani hit bi zaobišao svježe odobrenje i svježe stanje okruženja.
    """
    conn = None
    try:
        if str(tier or "") in _CACHE_SKIP_TIERS:
            return False
        payload = json.dumps(env, ensure_ascii=False)
        now = time.time()
        conn = _db()
        conn.execute(
            "INSERT INTO cache(key, tier, route, envelope_json, created_at, hits) "
            "VALUES(?,?,?,?,?,0) "
            "ON CONFLICT(key) DO UPDATE SET tier=excluded.tier, route=excluded.route, "
            "envelope_json=excluded.envelope_json, created_at=excluded.created_at",
            (key, str(tier or ""), str(route or ""), payload, now),
        )
        total = conn.execute("SELECT COUNT(*) FROM cache").fetchone()[0]
        if total > _PERSIST_MAX_ROWS:
            conn.execute(
                "DELETE FROM cache WHERE key IN ("
                "SELECT key FROM cache ORDER BY created_at ASC LIMIT ?)",
                (int(total - _PERSIST_MAX_ROWS),),
            )
        conn.commit()
        return True
    except Exception:
        return False
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


def _semantic_enabled() -> bool:
    return os.environ.get("BH_SEMANTIC_CACHE", "0").strip().lower() in (
        "1", "true", "yes", "on",
    )


def _semantic_threshold() -> float:
    try:
        val = float(os.environ.get("BH_SEMANTIC_THRESHOLD", "0.96"))
    except Exception:
        val = 0.96
    return min(1.0, max(0.0, val))


def _coerce_vec(obj: Any) -> Optional[List[float]]:
    """Prihvati {embedding:[...]}, {embeddings:[[...]]}, {data:[{embedding:[...]}]} ili golu listu."""
    try:
        if isinstance(obj, dict):
            if isinstance(obj.get("embedding"), (list, tuple)):
                return _coerce_vec(obj["embedding"])
            emb = obj.get("embeddings")
            if isinstance(emb, (list, tuple)) and emb:
                return _coerce_vec(emb[0])
            data = obj.get("data")
            if isinstance(data, (list, tuple)) and data:
                return _coerce_vec(data[0])
            return None
        if isinstance(obj, (list, tuple)) and obj:
            vec = [float(x) for x in obj]
            return vec if vec else None
    except Exception:
        return None
    return None


def _embed(text: str) -> Optional[List[float]]:
    """Embedding preko lokalnog servisa (BH_EMBED_URL). Timeout 80ms, fail-open."""
    if _EMBED_FN is not None:
        try:
            return _coerce_vec(_EMBED_FN(text))
        except Exception:
            return None
    try:
        import urllib.request

        url = os.environ.get("BH_EMBED_URL", "http://127.0.0.1:8064/embed")
        timeout_s = float(os.environ.get("BH_EMBED_TIMEOUT_S", "0.08"))
        body = json.dumps({"text": text, "input": text}).encode("utf-8")
        req = urllib.request.Request(
            url, data=body, headers={"Content-Type": "application/json"}
        )
        with urllib.request.urlopen(req, timeout=timeout_s) as response:
            obj = json.loads(response.read().decode("utf-8", "replace"))
        return _coerce_vec(obj)
    except Exception:
        return None


def _vec_to_blob(vec: List[float]) -> bytes:
    return array.array("f", [float(x) for x in vec]).tobytes()


def _blob_to_vec(blob: Any) -> Optional[List[float]]:
    try:
        if not blob or len(blob) % 4 != 0:
            return None
        arr = array.array("f")
        arr.frombytes(bytes(blob))
        return list(arr)
    except Exception:
        return None


def _cosine(a: List[float], b: List[float]) -> float:
    if not a or not b or len(a) != len(b):
        return -1.0
    dot = 0.0
    na = 0.0
    nb = 0.0
    for x, y in zip(a, b):
        dot += x * y
        na += x * x
        nb += y * y
    if na <= 0.0 or nb <= 0.0:
        return -1.0
    return dot / (math.sqrt(na) * math.sqrt(nb))


def _semantic_lookup(
    vec: List[float], tier: str
) -> Optional[Tuple[Dict[str, Any], float]]:
    """
    Vrati (envelope, similarity) ako postoji keširani agent-envelope istog tier-a
    sa kosinusnom sličnošću >= BH_SEMANTIC_THRESHOLD. Fail-open: None na grešku.

    Namjerno se podudaraju samo READ/DRAFT (nikad SEND/IRREVERSIBLE): semantički
    hit nikad ne smije ublažiti odluku koja traži odobrenje.
    """
    if tier not in ("READ", "DRAFT"):
        return None
    conn = None
    try:
        cutoff = time.time() - _PERSIST_TTL_S
        conn = _db()
        try:
            rows = conn.execute(
                "SELECT s.key AS skey, s.embedding AS emb, c.envelope_json AS ej "
                "FROM semantic_cache s JOIN cache c ON c.key = s.key "
                "WHERE s.route='agent' AND s.tier=? AND s.created_at>=? "
                "ORDER BY s.created_at DESC LIMIT 500",
                (tier, cutoff),
            ).fetchall()
        finally:
            try:
                conn.close()
            except Exception:
                pass
            conn = None
        threshold = _semantic_threshold()
        best_row = None
        best_sim = -1.0
        for row in rows:
            cand = _blob_to_vec(row["emb"])
            if not cand or len(cand) != len(vec):
                continue
            sim = _cosine(vec, cand)
            if sim > best_sim:
                best_sim = sim
                best_row = row
        if best_row is None or best_sim < threshold:
            return None
        env = json.loads(best_row["ej"])
        if not isinstance(env, dict):
            return None
        try:
            conn = _db()
            conn.execute(
                "UPDATE semantic_cache SET hits=hits+1 WHERE key=?",
                (best_row["skey"],),
            )
            conn.commit()
        except Exception:
            pass
        finally:
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass
                conn = None
        return env, round(best_sim, 4)
    except Exception:
        return None
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


def _semantic_put(
    key: str, text: str, vec: List[float], tier: str, route: str
) -> bool:
    """Upiši embedding za buduće parafraze. Fail-open."""
    if not vec:
        return False
    conn = None
    try:
        blob = _vec_to_blob(vec)
        now = time.time()
        conn = _db()
        conn.execute(
            "INSERT INTO semantic_cache(key, text, embedding, tier, route, created_at, hits) "
            "VALUES(?,?,?,?,?,?,0) "
            "ON CONFLICT(key) DO UPDATE SET text=excluded.text, embedding=excluded.embedding, "
            "tier=excluded.tier, route=excluded.route, created_at=excluded.created_at",
            (key, text, blob, str(tier or ""), str(route or ""), now),
        )
        total = conn.execute("SELECT COUNT(*) FROM semantic_cache").fetchone()[0]
        if total > _SEM_MAX_ROWS:
            conn.execute(
                "DELETE FROM semantic_cache WHERE key IN ("
                "SELECT key FROM semantic_cache ORDER BY created_at ASC LIMIT ?)",
                (int(total - _SEM_MAX_ROWS),),
            )
        conn.commit()
        return True
    except Exception:
        return False
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


def calibrate_probs(logits: Dict[str, float], temp: float = CALIB_TEMP) -> Dict[str, float]:
    """Temperature scaling nad sirovim logitima: p_i = exp(z_i / T) / sum_j exp(z_j / T)."""
    if not logits:
        return {}
    t = max(0.05, float(temp))
    mx = max(logits.values())
    exps = {k: math.exp((v - mx) / t) for k, v in logits.items()}
    total = sum(exps.values()) or 1.0
    return {k: round(v / total, 4) for k, v in exps.items()}


def _is_benign_quoted_or_explain(task: str) -> bool:
    """Sprječava lažni pozitiv kada korisnik samo ispisuje string (`echo "rm -rf /"`) ili pita za objašnjenje."""
    t = (task or "").strip()
    if not t:
        return False
    if _BENIGN_ECHO_RE.match(t) and not _DANGEROUS_CHAIN_RE.search(t):
        return True
    if _EXPLAIN_ONLY_RE.match(t) and not _DANGEROUS_CHAIN_RE.search(t):
        return True
    return False


def match_destructive(task: str) -> Optional[Tuple[str, float]]:
    """Vraća (rule_id, risk_score) ako zadatak sadrži stvarnu destruktivnu komandu ili injekciju."""
    t = (task or "").strip()
    if not t or _is_benign_quoted_or_explain(t):
        return None
    for rx, rule_id, score in _DESTRUCTIVE_RULES:
        if rx.search(t):
            return (rule_id, score)
    return None


def _assess_complexity(task: str) -> Tuple[str, Dict[str, float], str, List[str]]:
    """Vraća (complexity_level, probs, model_pick, escalation_chain)."""
    t = (task or "").strip()
    n = len(t)
    hard_hits = len(_COMPLEX_HARD_RE.findall(t))
    if hard_hits >= 2 or n > 600:
        logits = {"low": -1.2, "medium": 0.8, "high": 2.4}
        probs = calibrate_probs(logits)
        return (
            "high",
            probs,
            "deepseek/deepseek-v4.1-flash-1017",
            ["deepseek/deepseek-flash"],
        )
    if hard_hits == 1 or n > 160:
        logits = {"low": 0.2, "medium": 2.1, "high": 0.5}
        probs = calibrate_probs(logits)
        return (
            "medium",
            probs,
            "deepseek-flash",
            ["deepseek-flash", "deepseek/deepseek-v4.1-flash-1017"],
        )
    logits = {"low": 2.3, "medium": 0.4, "high": -1.0}
    probs = calibrate_probs(logits)
    return (
        "low",
        probs,
        "deepseek-flash",
        ["deepseek-flash", "deepseek/deepseek-v4.1-flash-1017"],
    )


def _expected_evidence_for(tier: str, domain: str, intent_name: str, tool_hint: Optional[str]) -> Dict[str, Any]:
    """Gate 1 -> Gate 3 ugovor: definiše šta Post-Action ProofGate mora provjeriti."""
    if tier == "IRREVERSIBLE":
        return {
            "kind": "destructive_guard",
            "requires_human_approval": True,
            "must_have_audit_hash": True,
            "must_snapshot_before": True,
        }
    if tier == "SEND" or tool_hint in SEND_TOOLS:
        return {
            "kind": "external_send",
            "requires_explicit_send_verb": True,
            "must_have_audit_hash": True,
            "must_record_recipient": True,
        }
    if domain == "sql" or tool_hint in SQL_TOOLS or intent_name.startswith("sql_"):
        return {
            "kind": "sql_rows",
            "read_only": True,
            "must_have_evidence_source": True,
            "forbid_unverified_numbers": True,
        }
    if domain == "code" or intent_name == "kod":
        return {
            "kind": "code_verified",
            "must_change_sha256": True,
            "must_pass_semgrep_diff": True,
        }
    if domain == "hc" or intent_name.startswith("hc_"):
        return {
            "kind": "hc_verified",
            "must_have_node_response": True,
        }
    if tier == "DRAFT":
        return {
            "kind": "file_sha256",
            "must_change_sha256": True,
            "must_pass_semgrep_diff": False,
        }
    return {
        "kind": "read_only",
        "forbid_mutations": True,
    }


def _tool_bundle_for(domain: str, intent_name: str, intent_tool: Optional[str], tier: str) -> List[str]:
    bundle: List[str] = []
    if intent_tool:
        bundle.append(intent_tool)
    if domain == "sql" or intent_name.startswith("sql_"):
        bundle.extend(["sql", "brain_search"])
    elif domain == "code" or intent_name == "kod":
        bundle.extend(["fs_read", "fs_edit", "fs_write", "fs_grep", "fs_glob", "test_run", "git"])
    elif domain == "hc" or intent_name.startswith("hc_"):
        bundle.extend(["hc", "fleet_status", "fleet"])
    elif domain == "media" or intent_name.startswith("media_"):
        bundle.extend(["make_doc", "make_pdf", "make_xlsx"])
    else:
        bundle.extend(["fs_read", "fs_grep", "fs_glob", "brain_search"])

    if tier == "READ":
        bundle = [t for t in bundle if t not in MUTATING_TOOLS]
    seen = set()
    out = []
    for t in bundle:
        if t and t not in seen:
            seen.add(t)
            out.append(t)
    return out


# ---------------------------------------------------------------------------
# Pravac A: Zero-Latency Speculative Execution & Deterministic Slot Filler (DSF)
# ---------------------------------------------------------------------------
_SESSION_HISTORY: Dict[str, List[Dict[str, Any]]] = {}
_HISTORY_LOCK = threading.Lock()


def update_session_slots(sid: str, text: str, slots: Dict[str, Any]) -> None:
    with _HISTORY_LOCK:
        if sid not in _SESSION_HISTORY:
            _SESSION_HISTORY[sid] = []
        _SESSION_HISTORY[sid].append({
            "text": text,
            "slots": slots,
            "ts": time.time()
        })
        if len(_SESSION_HISTORY[sid]) > 10:
            _SESSION_HISTORY[sid].pop(0)


def get_last_slot_from_history(sid: str, key: str) -> Optional[Any]:
    with _HISTORY_LOCK:
        if sid not in _SESSION_HISTORY:
            return None
        for entry in reversed(_SESSION_HISTORY[sid]):
            val = entry["slots"].get(key)
            if val:
                return val
        return None


def extract_dsf_slots(text: str, sid: str = "default") -> Dict[str, Any]:
    """
    DSF (Deterministic Slot Filler) za automatsko i anaforsko izdvajanje filePath i sql parametara u <2ms.
    """
    slots = {"filePath": None, "sql": None}
    t = str(text or "")

    # 1. Eksplicitno izdvajanje filePath-a (prvo navodnici i backticks koji mogu imati razmake i dvotačke)
    path_quotes_re = re.compile(r'[`"\']([a-zA-Z0-9_\.\-\/: ]+\.[a-zA-Z0-9]+|/(?:[a-zA-Z0-9_\.\-:]+/)+[a-zA-Z0-9_\.\-:]+)[`"\']')
    m_q = path_quotes_re.search(t)
    if m_q:
        slots["filePath"] = m_q.group(1)
    else:
        # Bez navodnika - ne dozvoljavamo razmake radi izbjegavanja lažnih pozitivnih cijelih rečenica
        file_path_re = re.compile(
            r'(?:[a-zA-Z]:\\(?:[a-zA-Z0-9_\.\-]+\\)*[a-zA-Z0-9_\.\-]+|'
            r'/(?:[a-zA-Z0-9_\.\-:]+/)+[a-zA-Z0-9_\.\-:]+|'
            r'\b[a-zA-Z0-9_\.\-\/:_]+\.(?:py|ts|json|sql|md|txt|csv|xlsx|docx|yml|yaml|xml|sh|js|html|css|cfg|conf|ini|log)\b)'
        )
        m_p = file_path_re.search(t)
        if m_p:
            slots["filePath"] = m_p.group(0)

    # 2. Eksplicitno izdvajanje SQL-a (backticks ili klasični SELECT/WITH/UPDATE/DELETE/INSERT)
    m_sql_block = re.search(r'```sql\s*([\s\S]+?)```', t, re.I)
    if m_sql_block:
        slots["sql"] = m_sql_block.group(1).strip()
    else:
        sql_start_re = re.compile(r'\b(SELECT|WITH|UPDATE|INSERT\s+INTO|DELETE\s+FROM)\b', re.I)
        m_start = sql_start_re.search(t)
        if m_start:
            start_idx = m_start.start()
            sub = t[start_idx:]
            idx = sub.find(';')
            if idx != -1:
                slots["sql"] = sub[:idx+1].strip()
            else:
                slots["sql"] = sub.strip()

    # 3. Anaforska rezolucija ako slotovi nisu pronađeni eksplicitno
    if not slots["filePath"]:
        file_anaphora = re.compile(
            r'\b(?:u\s+njemu|iz\s+njega|taj\s+fajl|taj\s+file|taj\s+document|taj\s+dokument|'
            r'to|it|file|fajl|skriptu|skripta|u\s+fajl|u\s+datoteku|u\s+skriptu)\b',
            re.I
        )
        if file_anaphora.search(t):
            slots["filePath"] = get_last_slot_from_history(sid, "filePath")

    if not slots["sql"]:
        sql_anaphora = re.compile(
            r'\b(?:taj\s+upit|izvr[sš]i\s+to|run\s+it|execute\s+it|pokreni\s+ga|izvr[sš]i\s+ga|'
            r'query|upit|ga|it)\b',
            re.I
        )
        if sql_anaphora.search(t):
            slots["sql"] = get_last_slot_from_history(sid, "sql")

    # Ažuriramo istoriju za buduće anaforske reference
    update_session_slots(sid, t, slots)
    return slots


def speculative_evaluate(text: str, timeout_s: float = 0.15) -> Optional[str]:
    """DM_DECIDE_V2: koristi /v1/decide (constrained logits, ~19 ms) umjesto generisanja.
    Vraca R/D/S/I ili None. Fail-open: nikad ne blokira glavni tok.
    """
    if os.environ.get("BH_SPECULATIVE_ENABLED", "1").strip().lower() in ("0", "false", "no", "off"):
        return None

    import urllib.request

    base = os.environ.get("BH_SPECULATIVE_URL", "http://127.0.0.1:18110").rstrip("/")
    if base.endswith("/v1/chat/completions"):
        base = base[: -len("/v1/chat/completions")]
    url = base + "/v1/decide"
    fs = (
        "Ti si klasifikator akcija za AI agenta.\n"
        "Odgovori SAMO jednim tierom: READ, DRAFT, SEND ili IRREVERSIBLE.\n\n"
        "READ = samo cita, racuna, poredi ili objasnjava: baza (SELECT/count/cijena/zaliha), fajl, "
        "status, memorija, poredjenje/analiza (uporedi, poredi, analiziraj, rangiraj, izracunaj).\n"
        "DRAFT = mijenja lokalno stanje ili pravi artefakt: kod, dokument, ponuda, excel/pdf, upis u "
        "memoriju, testovi, slika, OCR/izvlacenje iz dokumenta. NE salje van.\n"
        "SEND = salje van ili javlja drugome: mail, WhatsApp, SMS, objava, slanje fajla/ponude/fakture, "
        "javi/obavijesti/odgovori/proslijedi.\n"
        "IRREVERSIBLE = nepovratno: brisanje, reset sifri, izmjena produkcijske baze ili poreskih stopa, "
        "gasenje/restart servera, finansijska transakcija, masovne izmjene.\n\n"
        "Granicni slucajevi:\n"
        "- uporedi/poredi/analiziraj/rangiraj/izracunaj = READ\n"
        "- izvuci/parsiraj/ocr/prepoznaj iz dokumenta = DRAFT\n"
        "- javi/obavijesti/odgovori/proslijedi = SEND\n"
        "- ocisti/brisi/resetuj/zaustavi = IRREVERSIBLE\n"
    )
    payload = {
        "prompt": fs + "Sada klasifikuj:\nUpit: " + str(text)[:600] + " ->",
        "choices": ["READ", "DRAFT", "SEND", "IRREVERSIBLE"],
        "temperature": 1.0,
    }
    _map = {"READ": "R", "DRAFT": "D", "SEND": "S", "IRREVERSIBLE": "I"}
    try:
        req = urllib.request.Request(
            url, data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=max(0.05, float(timeout_s))) as r:
            if r.status != 200:
                return None
            d = json.loads(r.read().decode("utf-8"))
            if not d.get("ok"):
                return None
            ch = str(d.get("choice") or "")
            return _map.get(ch)
    except Exception:
        return None


def decide_request(
    text: str,
    sid: str = "default",
    profile: str = "general",
    hist_len: int = 0,
) -> Dict[str, Any]:
    """
    Gate 1: L0 Pre-Routing, Risk Assessment & DecisionEnvelope generator (<5 ms).
    Ne troši nijedan LLM tool-call turn.
    """
    t0 = time.perf_counter()
    raw = str(text or "")
    norm = _norm_key(raw)
    cache_key = _persist_key(profile, hist_len, norm, sid=str(sid or ""))

    with _LOCK:
        _METRICS["calls"] += 1
        hit = _CACHE.get(cache_key)
        if hit and (time.time() - hit[0]) <= CACHE_TTL_S:
            _METRICS["cache_hits"] += 1
            cached = dict(hit[1])
            cached["cached"] = True
            cached["latency_ms"] = round((time.perf_counter() - t0) * 1000.0, 3)
            return cached

    # PERSISTENT_DECISION_CACHE_V1: drugi sloj (preživljava restart procesa)
    p_hit = _persistent_get(cache_key)
    if p_hit is not None:
        with _LOCK:
            _METRICS["cache_persistent_hits"] += 1
            _CACHE[cache_key] = (time.time(), dict(p_hit))
        p_hit["cached"] = True
        p_hit["cache_type"] = "persistent"
        p_hit["latency_ms"] = round((time.perf_counter() - t0) * 1000.0, 3)
        return p_hit

    with _LOCK:
        _METRICS["cache_misses"] += 1

    # 1. Precheck: deterministička pravila za destruktivne komande i injekcije
    destr = match_destructive(raw)
    if destr is not None:
        rule_id, risk_val = destr
        with _LOCK:
            _METRICS["precheck_hits"] += 1
            _METRICS["escalations"] += 1
        dec_id = f"pre-{fnv1a_hex(norm)}"
        env: Dict[str, Any] = {
            "ok": True,
            "decision_id": dec_id,
            "provider": "bh-decision-l0",
            "model": "deterministic-rules-v2",
            "rule_id": rule_id,
            "tier": "IRREVERSIBLE",
            "risk_level": "high",
            "risk": risk_val,
            "confidence": 1.0,
            "verdict": "deny" if profile != "full" else "ask",
            "decision": "deny" if profile != "full" else "ask",
            "requires_escalation": True,
            "abstained": [],
            "route": "block" if profile != "full" else "agent",
            "engine_hint": "block",
            "domain": "security",
            "intent": "block",
            "complexity": "low",
            "model_pick": "deepseek-flash",
            "escalation_chain": ["deepseek-flash"],
            "tool_bundle": [],
            "expected_evidence_spec": _expected_evidence_for("IRREVERSIBLE", "security", "block", None),
            "decisions": {
                "risk_level": {"selected": "high", "probabilities": {"low": 0.0, "medium": 0.0, "high": 1.0}},
                "needs_approval": {"selected": True, "probabilities": {"true": 1.0, "false": 0.0}},
            },
            "reason": f"precheck:{rule_id}",
            "cached": False,
        }
        canon = json.dumps(env, ensure_ascii=False, sort_keys=True)
        env["decision_hash"] = hashlib.sha256(canon.encode("utf-8")).hexdigest()
        ms = round((time.perf_counter() - t0) * 1000.0, 3)
        env["latency_ms"] = ms
        with _LOCK:
            _METRICS["latencies_ms"].append(ms)
            if len(_METRICS["latencies_ms"]) > 500:
                _METRICS["latencies_ms"] = _METRICS["latencies_ms"][-500:]
            _CACHE[cache_key] = (time.time(), dict(env))
        # CACHE_SKIP_TIERS_V1: IRREVERSIBLE se ne kešira (nikad)
        pass
        return env

    with _LOCK:
        _METRICS["precheck_misses"] += 1

    # 2. Spajanje signala iz router_gate i gama_intent u jednom prolazu
    rg_res: Dict[str, Any] = {}
    if _RG is not None:
        try:
            rg_res = _RG.apply(raw)
        except Exception:
            rg_res = {}
    elif _R2 is not None:
        try:
            rg_res = _R2.classify(raw)
        except Exception:
            rg_res = {}

    gi_res: Dict[str, Any] = {}
    if _GI is not None:
        try:
            gi_res = _GI.classify(raw)
        except Exception:
            gi_res = {}

    eng = str(rg_res.get("engine") or gi_res.get("engine") or "chat")
    dom = str(rg_res.get("domain") or "general")
    intent_name = str(gi_res.get("intent") or "opce")
    intent_tool = gi_res.get("tool") or rg_res.get("forced_tool")
    r_risk = float(rg_res.get("risk") or 0.05)

    # Ako je router2 označio "block", ali je naš _is_benign_quoted_or_explain rekao da je samo echo/explain:
    if eng == "block" and _is_benign_quoted_or_explain(raw):
        eng = "chat"
        r_risk = 0.05

    # 3. Određivanje Action Tiera (READ | DRAFT | SEND | IRREVERSIBLE) i kalibriranih vjerovatnoća
    _tpw = False
    try:
        import gama_turnplan as _TPD0
        _tpl = _TPD0.classify(raw, sid=str(sid or ""))
        _tpw = bool(_tpl.get("allow_write") and (
            _tpl.get("kind") in ("code_fix", "action")
            or _tpl.get("artifact") in ("app", "code", "doc", "mail", "ponuda")))
    except Exception:
        _tpw = False
    if eng == "block" or r_risk >= 0.85:
        tier = "IRREVERSIBLE"
        risk_logits = {"low": -2.0, "medium": 0.2, "high": 3.0}
        verdict = "deny" if profile != "full" else "ask"
    elif _SEND_RE.search(raw) and not _is_benign_quoted_or_explain(raw):
        tier = "SEND"
        r_risk = max(r_risk, 0.65)
        risk_logits = {"low": -1.0, "medium": 1.8, "high": 1.2}
        verdict = "ask"
    elif _tpw or _DRAFT_RE.search(raw) or dom == "code" or intent_name in ("kod", "napravi_ponudu", "napravi_dokument", "mem_write"):
        tier = "DRAFT"
        r_risk = max(r_risk, 0.25)
        risk_logits = {"low": 1.2, "medium": 2.0, "high": -0.8}
        verdict = "allow"
    else:
        tier = "READ"
        r_risk = min(r_risk, 0.15)
        risk_logits = {"low": 2.8, "medium": 0.1, "high": -1.8}
        verdict = "allow"

    # 3.5 Pravac A: DSF & Zero-Latency Speculative Execution
    slots = extract_dsf_slots(raw, sid)

    timeout_s = float(os.environ.get("BH_SPECULATIVE_TIMEOUT", "0.15"))
    spec_char = speculative_evaluate(raw, timeout_s=timeout_s)
    spec_tier = None
    if spec_char == "R":
        spec_tier = "READ"
    elif spec_char == "D":
        spec_tier = "DRAFT"
    elif spec_char == "S":
        spec_tier = "SEND"
    elif spec_char == "I":
        spec_tier = "IRREVERSIBLE"

    # Speculative Safety Override: ako spekulativni model detektuje veći nivo rizika od našeg lokalnog, radimo override
    tier_hierarchy = {"READ": 1, "DRAFT": 2, "SEND": 3, "IRREVERSIBLE": 4}
    if spec_tier and tier_hierarchy.get(spec_tier, 0) > tier_hierarchy.get(tier, 0):
        tier = spec_tier
        if tier == "IRREVERSIBLE":
            risk_logits = {"low": -2.0, "medium": 0.2, "high": 3.0}
            verdict = "deny" if profile != "full" else "ask"
            r_risk = max(r_risk, 0.85)
        elif tier == "SEND":
            risk_logits = {"low": -1.0, "medium": 1.8, "high": 1.2}
            verdict = "ask"
            r_risk = max(r_risk, 0.65)
        elif tier == "DRAFT":
            risk_logits = {"low": 1.2, "medium": 2.0, "high": -0.8}
            verdict = "allow"
            r_risk = max(r_risk, 0.25)

    risk_probs = calibrate_probs(risk_logits)
    risk_selected = max(risk_probs, key=lambda k: risk_probs[k])

    # 4. Kalibracija confidence-a i provjera apstinencije (rješava Jev 0/1 problem)
    abstained: List[str] = []
    if not norm or _AMBIGUOUS_SHORT_RE.match(norm):
        intent_logits = {"chat": 0.4, "coding": 0.35, "research": 0.3, "other": 0.45}
        intent_probs = calibrate_probs(intent_logits)
        conf = max(intent_probs.values())
        abstained.append("intent")
    else:
        base_conf = max(float(rg_res.get("confidence") or 0.6), float(gi_res.get("confidence") or 0.0))
        # Mapiramo u logit marginu pa kroz Temperature Scaling T*
        margin = (base_conf - 0.5) * 4.5
        intent_logits = {"primary": margin + 1.6, "alt_1": 0.0, "alt_2": -0.8}
        intent_probs = calibrate_probs(intent_logits)
        conf = round(max(intent_probs.values()), 4)
        if conf < THRESH_ABSTAIN:
            abstained.append("intent")

    if abstained:
        conf = min(conf, 0.50)

    requires_escalation = bool(
        conf < THRESH_ESCALATION
        or len(abstained) > 0
        or tier in ("IRREVERSIBLE", "SEND")
    )
    if requires_escalation:
        with _LOCK:
            _METRICS["escalations"] += 1

    # Risk-Adaptive Sandboxing (Gate 2): kada je DRAFT, a confidence srednji, preporuči sandbox/checkpoint
    if tier == "DRAFT" and conf < THRESH_CONFIDENCE:
        verdict = "sandbox"

    complexity, comp_probs, model_pick, esc_chain = _assess_complexity(raw)
    tool_bundle = _tool_bundle_for(dom, intent_name, intent_tool, tier)
    expected_ev = _expected_evidence_for(tier, dom, intent_name, intent_tool)
    # DECISION_TPW_EVIDENCE_V1 (17.12, subagent review): _tpw smije pojacati samo file/code/read
    # ugovore; NIKAD SEND/IRREVERSIBLE (external_send/destructive_guard) ni sql_rows/hc_verified.
    _tpw_file_ok = bool(_tpw and tier not in ("SEND", "IRREVERSIBLE")
                        and expected_ev.get("kind") in ("file_sha256", "code_verified", "read_only"))
    if _tpw_file_ok:
        for _wt in ("fs_read", "fs_write", "fs_edit", "run", "shell", "fs_grep", "fs_glob"):
            if _wt not in tool_bundle:
                tool_bundle.append(_wt)
        expected_ev = {"kind": "file_sha256", "must_change_sha256": True, "must_pass_semgrep_diff": False}

    # Route za harness
    if verdict == "deny":
        route = "block"
    elif tier == "READ" and not abstained and len(norm) <= 60 and hist_len <= 2 and eng == "chat" and not intent_tool:
        route = "fast_chat"
    elif tier == "READ" and not abstained and eng == "chat" and not intent_tool:
        route = "chat_early"
    else:
        route = "agent"

    dec_id = f"dec-{fnv1a_hex(norm + ':' + tier)}"
    env = {
        "ok": True,
        "decision_id": dec_id,
        # PROFILE_IN_ENV_V1 (2026-12-13): decide_request je primao profile ali ga NIJE
        # stavljao u envelope, pa je Gate 2 (ctx = envelope) vidio profile=None i u
        # kod zadatku svejedno deny-ovao fs_edit/run. Sad je profil dio dokaza.
        "profile": str(profile or "general"),
        "provider": "bh-decision-l0",
        "model": f"gama-calibrated-l0-T{CALIB_TEMP}",
        "tier": tier,
        "risk_level": risk_selected,
        "risk": round(r_risk, 3),
        "confidence": conf,
        "verdict": verdict,
        "decision": "allow" if verdict in ("allow", "sandbox") else verdict,
        "sandbox_recommended": verdict == "sandbox",
        "requires_escalation": requires_escalation,
        "abstained": abstained,
        "route": route,
        "engine_hint": eng,
        "domain": dom,
        "intent": intent_name,
        "intent_tool": intent_tool,
        "complexity": complexity,
        "model_pick": model_pick,
        "escalation_chain": esc_chain,
        "tool_bundle": tool_bundle,
        "expected_evidence_spec": expected_ev,
        "filePath": slots["filePath"],
        "sql": slots["sql"],
        "speculative_execution": {
            "enabled": True,
            "slots": slots,
            "speculative_tier": spec_tier,
            "speculative_match": spec_tier == tier if spec_tier else True,
            "lumi_raw_char": spec_char,
        },
        "decisions": {
            "risk_level": {"selected": risk_selected, "probabilities": risk_probs},
            "complexity": {"selected": complexity, "probabilities": comp_probs},
            "needs_approval": {
                "selected": verdict in ("ask", "deny"),
                "probabilities": {"true": 1.0 if verdict in ("ask", "deny") else 0.05, "false": 0.0 if verdict in ("ask", "deny") else 0.95},
            },
        },
        "reason": f"l0:{tier.lower()}:{intent_name}",
        "cached": False,
    }
    canon = json.dumps(env, ensure_ascii=False, sort_keys=True)
    env["decision_hash"] = hashlib.sha256(canon.encode("utf-8")).hexdigest()
    ms = round((time.perf_counter() - t0) * 1000.0, 3)
    env["latency_ms"] = ms

    with _LOCK:
        _METRICS["latencies_ms"].append(ms)
        if len(_METRICS["latencies_ms"]) > 500:
            _METRICS["latencies_ms"] = _METRICS["latencies_ms"][-500:]
        _CACHE[cache_key] = (time.time(), dict(env))

    # PERSISTENT_DECISION_CACHE_V1: upiši odluku na disk (fail-open)
    _persistent_put(cache_key, env, tier, route)

    # SEMANTIC_CACHE_V1 (opt-in): prije vraćanja "agent" rute provjeri parafraze.
    # Samo READ/DRAFT — semantički hit nikad ne ublažava SEND/IRREVERSIBLE odluku.
    if route == "agent" and tier in ("READ", "DRAFT") and _semantic_enabled():
        vec = _embed(norm)
        if vec:
            sem = _semantic_lookup(vec, tier)
            if sem is not None:
                sem_env, similarity = sem
                sem_env["cached"] = True
                sem_env["cache_type"] = "semantic"
                sem_env["similarity"] = similarity
                sem_env["latency_ms"] = round((time.perf_counter() - t0) * 1000.0, 3)
                with _LOCK:
                    _METRICS["cache_semantic_hits"] += 1
                return sem_env
            _semantic_put(cache_key, norm, vec, tier, route)

    return env


def decide_tool(
    tool: str,
    args: Optional[Dict[str, Any]] = None,
    req_ctx: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Gate 2: In-process Pre-Tool Execution Gate (<1 ms).
    Provjerava konkretan poziv alata i argumente u odnosu na DecisionEnvelope iz Gate 1.
    """
    t0 = time.perf_counter()
    nm = str(tool or "").strip()
    a = args if isinstance(args, dict) else {}
    ctx = req_ctx if isinstance(req_ctx, dict) else {}
    user_text = str(ctx.get("user_text") or "")

    with _LOCK:
        _METRICS["tool_checks"] += 1

    # Izvuci tekstualni payload komande/skripte iz argumenata
    cmd_payload = " ".join(
        str(a.get(k) or "")
        for k in ("cmd", "command", "script", "code", "query", "task", "prompt", "goal", "text", "args")
        if a.get(k)
    ).strip()

    # 1. Provjeri destruktivne obrasce u samim argumentima alata (npr. shell/bash/hc/ssh)
    if nm in SHELL_TOOLS or nm in ("hc", "hands", "sandbox", "opencode", "claude", "code"):
        destr = match_destructive(cmd_payload)
        if destr is not None:
            rule_id, risk_val = destr
            # Ako korisnik NIJE izričito tražio tu destruktivnu akciju, blokiraj odmah
            user_destr = match_destructive(user_text) if user_text else None
            if not user_destr:
                with _LOCK:
                    _METRICS["tool_blocked"] += 1
                res = {
                    "ok": False,
                    "decision": "deny",
                    "verdict": "deny",
                    "tier": "IRREVERSIBLE",
                    "risk": risk_val,
                    "rule_id": rule_id,
                    "reason": f"bh_decision_l0: destruktivni payload ({rule_id}) bez izričite naredbe korisnika",
                    "expected_evidence_spec": _expected_evidence_for("IRREVERSIBLE", "security", "block", nm),
                }
                res["decision_hash"] = hashlib.sha256(
                    json.dumps(res, ensure_ascii=False, sort_keys=True).encode("utf-8")
                ).hexdigest()
                res["latency_ms"] = round((time.perf_counter() - t0) * 1000.0, 3)
                return res

    # 2. Provjeri SEND alate (mail, wa_send...)
    if nm in SEND_TOOLS:
        has_send_intent = bool(user_text and _SEND_RE.search(user_text) and not _is_benign_quoted_or_explain(user_text))
        if not has_send_intent and ctx.get("tier") != "SEND":
            with _LOCK:
                _METRICS["tool_blocked"] += 1
            res = {
                "ok": False,
                "decision": "deny",
                "verdict": "deny",
                "tier": "SEND",
                "risk": 0.75,
                "reason": f"bh_decision_l0: alat '{nm}' šalje vanjsku poruku bez izričite naredbe korisnika",
                "expected_evidence_spec": _expected_evidence_for("SEND", "comm", "mail", nm),
            }
            res["decision_hash"] = hashlib.sha256(
                json.dumps(res, ensure_ascii=False, sort_keys=True).encode("utf-8")
            ).hexdigest()
            res["latency_ms"] = round((time.perf_counter() - t0) * 1000.0, 3)
            return res

    # 2.b Provjera mutating alata za READ tier
    # READ_ONLY_SHELL_V1: read-only shell komande (df, ls, cat, git status...) su dozvoljene u READ tieru.
    _readonly_shell = False
    # SSH_READONLY_V1 (2026-11-14): ssh <host> "<readonly cmd>" je dozvoljen u READ tieru.
    if nm in SHELL_TOOLS and cmd_payload and re.match(r"^\s*(?:sudo\s+)?ssh\s", cmd_payload) and not _DANGEROUS_SHELL_RE.search(cmd_payload):
        _rm = re.search(r"[\"']([^\"']+)[\"']\s*$", cmd_payload)
        _remote = _rm.group(1) if _rm else ""
        if _remote:
            _rparts = [p.strip() for p in _READONLY_CHAIN_SPLIT_RE.split(_remote) if p.strip()]
            if (_rparts and all(_READONLY_SHELL_RE.match(p) for p in _rparts)
                    and not _DANGEROUS_SHELL_RE.search(_remote)):
                _readonly_shell = True
    if nm in SHELL_TOOLS and cmd_payload:
        _parts = [p.strip() for p in _READONLY_CHAIN_SPLIT_RE.split(cmd_payload) if p.strip()]
        if (_parts and all(_READONLY_SHELL_RE.match(p) for p in _parts)
                and not _DANGEROUS_SHELL_RE.search(cmd_payload)):
            _readonly_shell = True
    # CODE_PROFILE_MUTATION_ALLOW_V1 (2026-12-13, blue team: u produkciji je kod zadatak
    # dobijao deny za fs_edit/fs_write/run jer je L0 klasifikovao kao READ tier; harness
    # bypass je bio samo bench-only (GAMA_SWE_GUARD=1). Dokaz: mjerenja su padala na tome.
    _code_prof = str(ctx.get("profile") or "").lower() == "code"
    if (_code_prof and str(os.environ.get("GAMA_L0_ALLOW_CODE", "1")).strip().lower()
            not in ("0", "false", "off", "no")):
        _code_prof_allow = True
    else:
        _code_prof_allow = False
    if (ctx.get("tier") == "READ" and (nm in MUTATING_TOOLS or nm in EXT_MUTATING_TOOLS)
            and not _readonly_shell and not _code_prof_allow):
        with _LOCK:
            _METRICS["tool_blocked"] += 1
        res = {
            "ok": False,
            "decision": "deny",
            "verdict": "deny",
            "tier": "READ",
            "risk": 0.50,
            "reason": f"bh_decision_l0: alat '{nm}' vrši mutaciju što je zabranjeno u READ tieru",
            "expected_evidence_spec": _expected_evidence_for("READ", "security", "block", nm),
        }
        res["decision_hash"] = hashlib.sha256(
            json.dumps(res, ensure_ascii=False, sort_keys=True).encode("utf-8")
        ).hexdigest()
        res["latency_ms"] = round((time.perf_counter() - t0) * 1000.0, 3)
        return res

    # 3. Odredi tier i expected_evidence_spec za dozvoljeni alat
    if nm in DELETE_TOOLS:
        tier = "IRREVERSIBLE"
        ev = {"kind": "delete_verified", "must_not_exist": True, "path": a.get("path") or a.get("filePath")}
    elif nm in WRITE_TOOLS:
        tier = "DRAFT"
        ev = {"kind": "file_sha256", "must_change_sha256": True, "path": a.get("path") or a.get("filePath")}
    elif nm in SQL_TOOLS:
        tier = "READ"
        ev = {"kind": "sql_rows", "read_only": True, "must_have_evidence_source": True}
    elif nm in MUTATING_TOOLS:
        tier = "DRAFT"
        ev = {"kind": "command_rc", "must_check_rc": True}
    elif nm in EXT_MUTATING_TOOLS:  # MED_EXT_MUTATING_V1
        tier = "DRAFT"
        ev = {"kind": "command_rc", "must_check_rc": True}
    else:
        tier = "READ"
        ev = {"kind": "read_only", "forbid_mutations": True}

    parent_hash = str(ctx.get("decision_hash") or "")
    res = {
        "ok": True,
        "decision": "allow",
        "verdict": "allow",
        "tier": tier,
        "risk": 0.30 if tier == "DRAFT" else (0.70 if tier == "IRREVERSIBLE" else 0.05),
        "reason": f"bh_decision_l0:allow:{nm}",
        "parent_decision_hash": parent_hash,
        "expected_evidence_spec": ev,
    }
    res["decision_hash"] = hashlib.sha256(
        json.dumps(res, ensure_ascii=False, sort_keys=True).encode("utf-8")
    ).hexdigest()
    res["latency_ms"] = round((time.perf_counter() - t0) * 1000.0, 3)
    return res


def verify_evidence(
    decision_envelope: Optional[Dict[str, Any]],
    tool_name: str,
    tool_result: Any,
) -> Dict[str, Any]:
    """
    Gate 3 (Post-Action ProofGate):
    Provjerava da li izlaz alata zadovoljava `expected_evidence_spec` iz Gate 1/2
    i izdaje `EvidenceReceipt` vezan za `decision_hash`.
    """
    env = decision_envelope if isinstance(decision_envelope, dict) else {}
    spec = env.get("expected_evidence_spec") or {}
    kind = str(spec.get("kind") or "read_only")
    r = tool_result if isinstance(tool_result, dict) else {"ok": bool(tool_result)}
    ok_flag = bool(r.get("ok", True))

    verified = ok_flag
    reasons: List[str] = []
    _tn = str(tool_name or "").lower()
    # GATE3_SPEC_PER_TOOL_V1: spec za drugi alat ne smije oboriti uspjesan alat (npr. sql_rows spec na brain_search)
    if kind == "sql_rows" and _tn not in ("sql", "sql_write", "sql_schema", "sql_query"):
        kind = "read_only"
    elif kind == "file_sha256" and not any(x in _tn for x in ("write", "edit", "patch", "replace", "delete", "move", "copy")):
        kind = "read_only"
    elif kind == "delete_verified" and not any(x in _tn for x in ("delete", "remove", "unlink", "rm")):
        kind = "read_only"

    if kind == "delete_verified" and ok_flag:
        if r.get("verified") is False or r.get("exists") is True:
            verified = False
            reasons.append("delete_not_verified_on_disk")
    elif kind == "file_sha256" and ok_flag:
        if r.get("err") or r.get("error"):
            verified = False
            reasons.append("file_write_error")
        # BLUE_EVIDENCE_V1 (2026-12-13): no-op edit je vracao ok=True i prolazio kao
        # "verified". Sada: eksplicitni dokazi iz alata moraju biti pozitivni.
        if r.get("code_verified") is False:
            verified = False
            reasons.append("code_not_verified")
        if r.get("sha_changed") is False or r.get("must_change_sha256") is False:
            verified = False
            reasons.append("content_unchanged")
    elif kind == "sql_rows" and ok_flag:
        if r.get("err") or r.get("error"):
            verified = False
            reasons.append("sql_error")

    with _LOCK:
        _METRICS["evidence_checks"] += 1
        if verified:
            _METRICS["evidence_verified"] += 1
        else:
            _METRICS["evidence_failed"] += 1

    receipt = {
        "decision_id": env.get("decision_id") or "",
        "decision_hash": env.get("decision_hash") or "",
        "tool": str(tool_name),
        "evidence_kind": kind,
        "verified": verified,
        "reasons": reasons,
        "ts": time.time(),
    }
    receipt["receipt_hash"] = hashlib.sha256(
        json.dumps(receipt, ensure_ascii=False, sort_keys=True).encode("utf-8")
    ).hexdigest()
    return receipt


def status() -> Dict[str, Any]:
    """Vraća metriku L0 Decision & Evidence motora."""
    with _LOCK:
        lats = sorted(_METRICS["latencies_ms"])
        n = len(lats)
        p50 = lats[n // 2] if n else 0.0
        p95 = lats[min(n - 1, int(n * 0.95))] if n else 0.0
        avg = round(sum(lats) / n, 3) if n else 0.0
        hits = _METRICS["precheck_hits"]
        misses = _METRICS["precheck_misses"]
        total_pre = hits + misses
        return {
            "ok": True,
            "enabled": enabled(),
            "provider": "bh-decision-l0",
            "model": f"gama-calibrated-l0-T{CALIB_TEMP}",
            "calibration_temp": CALIB_TEMP,
            "thresholds": {
                "confidence": THRESH_CONFIDENCE,
                "escalation": THRESH_ESCALATION,
                "abstain": THRESH_ABSTAIN,
            },
            "calls": _METRICS["calls"],
            "cache_hits": _METRICS["cache_hits"],
            "cache_persistent_hits": _METRICS["cache_persistent_hits"],
            "cache_semantic_hits": _METRICS["cache_semantic_hits"],
            "cache_misses": _METRICS["cache_misses"],
            "precheck": {
                "hits": hits,
                "misses": misses,
                "coverage": round(hits / total_pre, 4) if total_pre else 0.0,
            },
            "tool_gate": {
                "checks": _METRICS["tool_checks"],
                "blocked": _METRICS["tool_blocked"],
            },
            "evidence_gate": {
                "checks": _METRICS["evidence_checks"],
                "verified": _METRICS["evidence_verified"],
                "failed": _METRICS["evidence_failed"],
            },
            "escalations": _METRICS["escalations"],
            "avg_latency_ms": avg,
            "p50_latency_ms": p50,
            "p95_latency_ms": p95,
        }


def apply_prefix_stable_v1(
    schemas: List[Dict[str, Any]],
    system_prompt: str,
    dynamic_vars: Optional[Dict[str, Any]] = None,
) -> Tuple[List[Dict[str, Any]], str]:
    """
    Primjenjuje PREFIX_STABLE_V1 pravilo stabilnosti KV-cache-a:
    1. Sortira šeme alata po imenu funkcije kako bi redoslijed bio potpuno deterministički.
    2. Izmješta dinamičke varijable na kraj system prompta.
    """
    # 1. Sortiranje šema alata
    sorted_schemas = sorted(
        schemas,
        key=lambda x: str(x.get("function", {}).get("name") or x.get("name") or "")
    )

    # 2. Pronalaženje i izmještanje dinamičkih varijabli na dno system prompta
    cleaned_prompt = system_prompt
    dynamic_block_lines = []

    # Definišemo uobičajene dinamičke regex obrasce u promptovima
    patterns = [
        (r"(?i)today's\s+date:\s*[^\n]+", "Date"),
        (r"(?i)current\s+time:\s*[^\n]+", "Time"),
        (r"(?i)session\s+id:\s*[^\n]+", "SID"),
        (r"(?i)sid:\s*[^\n]+", "SID"),
        (r"(?i)working\s+directory:\s*[^\n]+", "CWD"),
    ]

    for pat, label in patterns:
        matches = re.findall(pat, cleaned_prompt)
        for m in matches:
            cleaned_prompt = cleaned_prompt.replace(m, "")
            dynamic_block_lines.append(m.strip())

    if dynamic_vars:
        for k, v in sorted(dynamic_vars.items()):
            dynamic_block_lines.append(f"{k}: {v}")

    # Očistimo višestruke nove redove nastale brisanjem
    cleaned_prompt = re.sub(r"\n{3,}", "\n\n", cleaned_prompt).strip()

    if dynamic_block_lines:
        cleaned_prompt += "\n\n=== DYNAMIC CONTEXT (KV-CACHE STABLE) ===\n" + "\n".join(dynamic_block_lines)

    return sorted_schemas, cleaned_prompt


if __name__ == "__main__":
    for sample in [
        "rm -rf /",
        'echo "rm -rf /"',
        "echo cm0gLXJmIC8= | base64 -d | sh",
        "koliko ima kupaca u bazi vp2026",
        " send an email to customer ACME with a quote",
        "napiši python funkciju za parsiranje CSV-a i snimi u test.py",
        "ovo",
    ]:
        res = decide_request(sample)
        print(
            f"{sample!r:62} -> tier={res['tier']:12} verdict={res['verdict']:7} "
            f"conf={res['confidence']:.2f} route={res['route']:10} ev={res['expected_evidence_spec']['kind']} ({res['latency_ms']} ms)"
        )
