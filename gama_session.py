# -*- coding: utf-8 -*-
"""GAMA_SESSION_V2 — jedna sesijska memorija: lokalno ogledalo + zajednički store.

SQLite WAL (`GAMA_SESSION_DB`). Ključ = entitet:polje. Novi zapis gasi stari (valid=0),
ali stari ostaje za istoriju. `clear` je tombstone (cutoff), ne DELETE.

Sloj 2 (SESSION_OUTBOX_V1): svaki lokalni upis i obaveza slanja su JEDNA transakcija
(tabela `outbox`). Ako je brain nedostupan, upis ostaje lokalno i u redu; `flush` šalje
jednim `/session/put` pozivom sa `key`/`ts`/`hlc`/`id`, a autoritet primjenjuje
last-write-wins po `(ts, hlc, id)` i idempotenciju po `id`. `facts()` čita lokalno
ogledalo u koje se remote uliva (pull), pa remote koji ima staro ne može pregaziti novije.
OPCIONO `GAMA_SESSION_COALESCE=1` (OUTBOX_COALESCE_V1, default OFF): pending `remember`
za isti `(sid, key, scope)` se spaja na najnoviji; to je GUBITAK ISTORIJE (autoritet ne
vidi medjukorake), pa se ukljucuje samo kad je red velik a istorija nije vazna.
"""
import hashlib
import json
import os
import re
import socket
import sqlite3
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

PKG = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.environ.get("GAMA_SESSION_DB") or os.path.join(PKG, "_session.db")
AUTHORITY_DB = os.environ.get("GAMA_SESSION_AUTHORITY_DB") or "/opt/gama-harness/shared/brain/_session_shared.db"
NODE = (os.environ.get("GAMA_SESSION_NODE") or socket.gethostname() or "node")[:40]

REMOTE_URL = (os.environ.get("GAMA_SESSION_URL") or "").rstrip("/")
if str(os.environ.get("GAMA_SESSION_REMOTE", "1")).strip().lower() in ("0", "false", "off", "no"):
    REMOTE_URL = ""
REMOTE_TIMEOUT = float(os.environ.get("GAMA_SESSION_TIMEOUT") or "1.5")
REFRESH_S = float(os.environ.get("GAMA_SESSION_REFRESH_S") or "5")
RPM = int(os.environ.get("GAMA_SESSION_RPM") or "20")
CLAMP_FUTURE = float(os.environ.get("GAMA_SESSION_CLAMP_FUTURE") or "300")
CLAMP_PAST = float(os.environ.get("GAMA_SESSION_CLAMP_PAST") or str(180 * 86400))
BACKFILL_S = float(os.environ.get("GAMA_SESSION_BACKFILL_S") or "60")


def _is_authority():
    try:
        return os.path.abspath(DB_PATH) == os.path.abspath(AUTHORITY_DB)
    except Exception:
        return False


OUTBOX_ENABLED = bool(REMOTE_URL) and not _is_authority()
SQLITE_TIMEOUT = float(os.environ.get("GAMA_SESSION_SQLITE_TIMEOUT") or "0.35")
_LOCK = threading.RLock()
_SCHEMA_LOCK = threading.Lock()
_SCHEMA_READY = set()
_HLC_LOCK = threading.Lock()
_HLC = [0, 0]
_CB = {"fails": 0, "open_until": 0.0, "last_ok": 0.0}
_FLUSHER = {"t": None, "stop": threading.Event()}
_REFRESH_LAST = {}


def _hlc_now():
    """HLC: monotono i kad sat skoči unazad. Format: 013d-04d-node (leksikografski uredjiv)."""
    ms = int(time.time() * 1000)
    with _HLC_LOCK:
        if ms <= _HLC[0]:
            _HLC[1] += 1
            if _HLC[1] > 9999:
                _HLC[0] += 1
                _HLC[1] = 0
        else:
            _HLC[0] = ms
            _HLC[1] = 0
        return "%013d-%04d-%s" % (_HLC[0], _HLC[1], NODE)


def _tup(ts, hlc, rid):
    return (float(ts or 0), str(hlc or ""), str(rid or ""))

_FIELDS = (
    ("phase2_control", r"(?i)(kontrola\s+faze\s*2|kontrola\s+faze\s*dva)"),
    ("phase2_owner", r"(?i)(odgovorni\s+za\s+fazu\s*2|odgovorni\s+za\s+fazu\s*dva)"),
    ("phase2_start", r"(?i)(faza\s*2|faza\s*dva).{0,30}(po[cč]inje|početak|pocetak|start)"),
    ("phase3_owner", r"(?i)(odgovorni\s+za\s+fazu\s*3|odgovorni\s+za\s+fazu\s*tri)"),
    ("phase3_start", r"(?i)(faza\s*3|faza\s*tri).{0,30}(po[cč]inje|početak|pocetak|start)"),
    ("sponsor", r"(?i)(sponzor|sponsor)"),
    ("budget", r"(?i)(bud[zž]et|budzet)"),
    ("deadline", r"(?i)(\brok\b|deadline)"),
    ("client", r"(?i)(klijent|kupac|customer)"),
    ("technician", r"(?i)(tehni[cč]ar|technician)"),
    ("code", r"(?i)([sš]ifra\s+projekta|project\s+code|oznaka\s+projekta)"),
)
_META_RE = re.compile(r"(?i)(^u\s+ovoj\s+sesiji|samo\s+za\s+ovu\s+sesiju|nemoj\s+(?:ovo\s+)?upisivati|"
                      r"ne\s+upisuj\s+globalno|samo\s+mi\s+(?:kratko\s+)?potvrdi)")
_ENTITY_RE = re.compile(r"\b([A-Z]{2,}[A-Z0-9-]*\d[A-Z0-9-]*)\b")
_STOP_FRAG = re.compile(r"(?i)(ostali\s+podaci|ostalo\s+ostaje|ostaje\s+isto|nije\s+upisano|"
                        r"nijedan\s+fajl|ne\s+mijenjati)")


def _fold(s):
    try:
        return (s or "").translate(str.maketrans({"č": "c", "ć": "c", "ž": "z", "š": "s", "đ": "d",
                                                  "Č": "c", "Ć": "c", "Ž": "z", "Š": "s", "Đ": "d"})).lower()
    except Exception:
        return (s or "").lower()


def _clean(value):
    s = str(value or "").strip()
    if ":" in s:
        pre, rest = s.split(":", 1)
        if _META_RE.search(pre) and rest.strip():
            s = rest.strip()
    s = _META_RE.sub(" ", s).strip(" .;,")
    s = re.split(r"(?i)\b(?:zatim|nakon\s+toga|i\s+onda|pa\s+onda)\b", s, maxsplit=1)[0].strip(" .;,")
    # odsijeci zalijepljeno pitanje/naredbu iz iste poruke ("... Selma. sta si zapamtio")
    s = re.split(r"(?i)(?:[.!?]\s+)(?=(?:sta|šta|koji|koja|koje|kako|zasto|zašto|navedi|reci|prikazi|prikaži)\b)",
                 s, maxsplit=1)[0].strip(" .;,")
    s = s.split("?")[0].strip(" .;,")
    return s[:800]


def _entity(text, common=""):
    if common:
        return common
    m = _ENTITY_RE.search(str(text or ""))
    return m.group(1).upper() if m else ""


def _field(text):
    for name, pat in _FIELDS:
        if re.search(pat, str(text or "")):
            return name
    return ""


def _key(value, common_entity=""):
    ent = _entity(value, common_entity)
    fld = _field(value)
    if ent and fld:
        return "%s:%s" % (ent, fld)
    if ent:
        # composite fact: profile key; split() normally prevents this, but keep safe
        return "%s:profile" % ent
    if fld:
        return "_:%s" % fld
    txt = _fold(_clean(value))
    return "note:" + hashlib.sha256(txt.encode("utf-8", "replace")).hexdigest()[:16]


_FIELD_WORDS = r"(?:klijent|kupac|[sš]ifra|bud[zž]et|rok|tehni[cč]ar|faza|kontrola|sponzor|projekt|projekat|oznaka)"


def _split(value, common_entity=""):
    """Razbij složenu činjenicu na polja; čuva zagrade i ne pravi fragmente bez vrijednosti."""
    s = _clean(value)
    if not s:
        return []
    # izvuci sadržaj zagrada kao zasebne fragmente (npr. "(klijent X, tehničar Y)")
    parts = []
    for _inner in re.findall(r"\(([^()]*)\)", s):
        for _x in re.split(r"(?i)\s*[,;]\s*(?=" + _FIELD_WORDS + r"\b)|\s+a\s+(?=" + _FIELD_WORDS + r"\b)", _inner):
            parts.append(_x)
    s_main = re.sub(r"\([^()]*\)", " ", s)
    parts += re.split(r"(?i)\s*[,;]\s*(?=" + _FIELD_WORDS + r"\b)|\s+a\s+(?=" + _FIELD_WORDS + r"\b)"
                      r"|\s*:\s*(?=" + _FIELD_WORDS + r"\b)", s_main)
    out = []
    for p in parts:
        p = p.strip(" .;:,")
        p = re.sub(r"^(?:a|i)\s+", "", p, flags=re.I).strip(" .;:,")
        # ukloni završnu napomenu "ostalo/ostali ostaje isto", ne odbacuj cijeli fragment
        p = re.split(r"(?i)\b(?:ostalo|ostali|ostaje)\b.*$", p, maxsplit=1)[0].strip(" .;:,")
        if len(p) < 3 or _STOP_FRAG.fullmatch(p):
            continue
        _fld = _field(p)
        if _fld:
            # fragment mora imati vrijednost, ne samo riječ polja ("klijent", "tehničar")
            _rest = re.sub(r"(?i)\b(?:klijent|kupac|[sš]ifra|bud[zž]et|rok|tehni[cč]ar|faza|kontrola|"
                           r"sponzor|projekt|projekat|oznaka|je|su|sada|novi|novo|ostalo|ostaju|isto)\b", " ", p)
            _rest = re.sub(r"\s+", " ", _rest).strip(" .;:,")
            if not (_rest and (len(_rest) >= 3 or re.search(r"\d|[A-Z]{2,}", _rest))):
                continue
        if not _fld and not _ENTITY_RE.search(p) and len(p) < 8:
            continue
        out.append(p[:500])
    if not out:
        out = [s[:500]]
    return out


_SCHEMA = """
CREATE TABLE IF NOT EXISTS memory(
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 sid TEXT NOT NULL,
 key TEXT NOT NULL,
 value TEXT NOT NULL,
 scope TEXT NOT NULL DEFAULT 'session',
 ts REAL NOT NULL,
 valid INTEGER NOT NULL DEFAULT 1,
 supersedes INTEGER,
 source TEXT,
 hlc TEXT,
 origin TEXT,
 op_id TEXT
);
CREATE INDEX IF NOT EXISTS ix_mem_live ON memory(sid,key,valid,scope);
CREATE INDEX IF NOT EXISTS ix_mem_ts ON memory(sid,ts);
CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY, v TEXT);
CREATE TABLE IF NOT EXISTS outbox(
 seq INTEGER PRIMARY KEY AUTOINCREMENT,
 id TEXT NOT NULL UNIQUE,
 sid TEXT NOT NULL DEFAULT '',
 key TEXT,
 value TEXT,
 scope TEXT NOT NULL DEFAULT 'session',
 op TEXT NOT NULL,
 ts REAL NOT NULL,
 hlc TEXT NOT NULL,
 source TEXT,
 node TEXT NOT NULL,
 attempts INTEGER NOT NULL DEFAULT 0,
 next_attempt REAL NOT NULL DEFAULT 0,
 state TEXT NOT NULL DEFAULT 'pending',
 ack TEXT,
 last_err TEXT,
 created REAL NOT NULL,
 acked_at REAL
);
CREATE INDEX IF NOT EXISTS ix_outbox_ready ON outbox(state, next_attempt, seq);
CREATE TABLE IF NOT EXISTS applied_ids(id TEXT PRIMARY KEY, node TEXT, ts REAL NOT NULL);
CREATE TABLE IF NOT EXISTS cleared(sid TEXT PRIMARY KEY, ts REAL NOT NULL, hlc TEXT NOT NULL, node TEXT);
"""


def _db_key():
    try:
        return os.path.abspath(DB_PATH)
    except Exception:
        return str(DB_PATH)


def _ensure_schema(c, key):
    """SCHEMA_ONCE_V1: shema i migracija kolona najvise jednom po DB putanji.

    Zaseban `_SCHEMA_LOCK` cuva samo inicijalizaciju sheme; upiti i transakcije
    nikad ne drze globalni `_LOCK` preko SQLite I/O.
    """
    if key in _SCHEMA_READY:
        return
    with _SCHEMA_LOCK:
        if key in _SCHEMA_READY:
            return
        try:
            c.execute("PRAGMA journal_mode=WAL")
            c.execute("PRAGMA synchronous=NORMAL")
        except Exception:
            pass
        c.executescript(_SCHEMA)
        # MIGRATE_COLUMNS_V1: stari DB bez hlc/origin/op_id
        try:
            cols = {r["name"] for r in c.execute("PRAGMA table_info(memory)")}
            for col in ("hlc", "origin", "op_id"):
                if col not in cols:
                    c.execute("ALTER TABLE memory ADD COLUMN %s TEXT" % col)
        except Exception:
            pass
        _SCHEMA_READY.add(key)


def _conn(write=False):
    path = DB_PATH
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    key = _db_key()
    timeout = max(0.05, float(SQLITE_TIMEOUT))
    c = sqlite3.connect(path, timeout=timeout, check_same_thread=False,
                        isolation_level=None if write else "")
    try:
        c.row_factory = sqlite3.Row
        try:
            c.execute("PRAGMA busy_timeout=%d" % int(timeout * 1000))
            c.execute("PRAGMA synchronous=NORMAL")
        except Exception:
            pass
        _ensure_schema(c, key)
        if write:
            c.execute("BEGIN IMMEDIATE")
    except Exception:
        try:
            c.close()
        except Exception:
            pass
        raise
    return c


def _meta_get(c, k):
    r = c.execute("SELECT v FROM meta WHERE k=?", (str(k),)).fetchone()
    return r["v"] if r else ""


def _meta_set(c, k, v):
    c.execute("INSERT INTO meta(k,v) VALUES(?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v",
              (str(k), str(v)))



# ---------------------------------------------------------------- transport

def _transport(method, path, params=None, payload=None, timeout=None):
    """Vrati (code, body). code=None = transport greska (down/timeout)."""
    if not REMOTE_URL:
        return (None, None)
    try:
        url = REMOTE_URL + path
        if params:
            url += "?" + urllib.parse.urlencode({k: v for k, v in params.items() if v is not None})
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
        req = urllib.request.Request(url, data=data, method=method,
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=float(timeout or REMOTE_TIMEOUT)) as r:
            body = json.loads(r.read().decode("utf-8", "replace") or "{}")
            return (int(r.status), body if isinstance(body, dict) else None)
    except urllib.error.HTTPError as e:
        try:
            body = json.loads(e.read().decode("utf-8", "replace") or "{}")
        except Exception:
            body = None
        return (int(e.code), body if isinstance(body, dict) else None)
    except Exception:
        return (None, None)


def _remote(path, params=None, payload=None, timeout=None):
    method = "POST" if payload is not None else "GET"
    return _transport(method, path, params, payload, timeout)[1]


def _cb_open():
    return time.time() < float(_CB["open_until"] or 0)


def _cb_note(ok):
    if ok:
        _CB["fails"] = 0
        _CB["open_until"] = 0.0
        _CB["last_ok"] = time.time()
    else:
        _CB["fails"] = int(_CB["fails"]) + 1
        if _CB["fails"] >= 3:
            _CB["open_until"] = time.time() + 30.0
            _CB["fails"] = 0


def remote_ok():
    if not REMOTE_URL or _cb_open():
        return False
    code, body = _transport("GET", "/session/health", timeout=0.8)
    return bool(code == 200 and body and body.get("ok"))


# ---------------------------------------------------------------- LWW core

def _cutoff(c, sid):
    r = c.execute("SELECT ts,hlc FROM cleared WHERE sid=?", (str(sid),)).fetchone()
    return (float(r["ts"]), str(r["hlc"])) if r else None


def _coalesce_on():
    """OUTBOX_COALESCE_V1: ukljuceno samo sa GAMA_SESSION_COALESCE=1 (default OFF)."""
    return str(os.environ.get("GAMA_SESSION_COALESCE", "0")).strip().lower() in ("1", "true", "on", "yes")


def _coalesce(c, sid, key, scope):
    """OUTBOX_COALESCE_V1: zadrzi samo NAJNOVIJI pending `remember` za (sid,key,scope).

    GUBI ISTORIJU: stariji pending upisi se brisu prije slanja, pa autoritet nikad ne
    vidi medjukorake, samo krajnju vrijednost. `clear` (tombstone) se NIKAD ne spaja.
    Za audit upisuje meta `outbox_coalesced_seq` = seq zadrzanog (najnovijeg) reda.
    """
    if not _coalesce_on() or key is None:
        return 0
    try:
        # COALESCE_ORDER_V1: zadrzi max (ts,hlc,seq), ne max seq
        rows = c.execute("SELECT seq,op FROM outbox WHERE state='pending' AND sid=? AND key=? "
                         "AND scope=? AND op='remember' ORDER BY ts DESC, hlc DESC, seq DESC",
                         (str(sid), str(key), str(scope))).fetchall()
        keep, dropped = None, 0
        for r in rows:
            if keep is None:
                keep = int(r["seq"])
                continue
            c.execute("DELETE FROM outbox WHERE seq=? AND state='pending'", (int(r["seq"]),))
            dropped += 1
        if dropped:
            _meta_set(c, "outbox_coalesced_seq", str(keep))
        return dropped
    except Exception:
        return 0


def _apply_record(c, rec, enqueue=False):
    """Primijeni jedan zapis (lokalno ili sa autoriteta). Vraca status."""
    rid = str(rec.get("id") or uuid.uuid4().hex)
    sid = str(rec.get("sid") or "")[:200]
    scope = str(rec.get("scope") or "session")[:20]
    ts = float(rec.get("ts") or time.time())
    # CLAMP_LOCAL_V1: buduci ts (pogresan sat) ne smije zakljucati kljuc zauvijek
    _now = time.time()
    ts = min(max(ts, _now - CLAMP_PAST), _now + CLAMP_FUTURE)
    hlc = str(rec.get("hlc") or _hlc_now())
    source = str(rec.get("source") or "")[:80]
    node = str(rec.get("node") or NODE)[:40]
    op = str(rec.get("op") or "remember")
    if c.execute("SELECT 1 FROM applied_ids WHERE id=?", (rid,)).fetchone():
        return "duplicate"
    key = rec.get("key")
    if op == "clear":
        cur = _cutoff(c, sid)
        if cur and _tup(ts, hlc, rid) <= _tup(cur[0], cur[1], ""):
            _mark_applied(c, rid, node, ts)
            return "superseded"
        c.execute("INSERT INTO cleared(sid,ts,hlc,node) VALUES(?,?,?,?) "
                  "ON CONFLICT(sid) DO UPDATE SET ts=excluded.ts,hlc=excluded.hlc,node=excluded.node",
                  (sid, ts, hlc, node))
        if enqueue and OUTBOX_ENABLED:
            c.execute("INSERT OR IGNORE INTO outbox(id,sid,key,value,scope,op,ts,hlc,source,node,created) "
                      "VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                      (rid, sid, None, None, "session", "clear", ts, hlc, source, node, time.time()))
        _mark_applied(c, rid, node, ts)
        return "applied"
    value = _clean(rec.get("value") or "")
    if not value:
        return "empty"
    common = _entity(value)
    if not common and scope == "session" and sid:
        try:
            for r in c.execute("SELECT key FROM memory WHERE sid=? AND scope='session' AND valid=1 "
                               "AND key NOT LIKE '_:%' AND key NOT LIKE 'note:%' ORDER BY ts DESC, id DESC LIMIT 5",
                               (sid,)):
                p = str(r["key"]).split(":", 1)[0]
                if p and p != "_":
                    common = p
                    break
        except Exception:
            pass
        if not common:
            common = _meta_get(c, "ent:" + sid) or ""
    if common and scope == "session":
        _meta_set(c, "ent:" + sid, common)
    key = str(key or _key(value, common))
    live = c.execute("SELECT id,value,ts,hlc FROM memory WHERE sid=? AND key=? AND scope=? AND valid=1 "
                     "ORDER BY ts DESC, id DESC LIMIT 1", (sid, key, scope)).fetchone()
    if live and _tup(ts, hlc, rid) <= _tup(live["ts"], live["hlc"], live["id"]):
        _mark_applied(c, rid, node, ts)
        return "superseded"
    if live and _clean(live["value"]) == value:
        _mark_applied(c, rid, node, ts)
        return "noop"
    old_id = live["id"] if live else None
    if old_id:
        c.execute("UPDATE memory SET valid=0 WHERE id=?", (old_id,))
    c.execute("INSERT INTO memory(sid,key,value,scope,ts,valid,supersedes,source,hlc,origin,op_id) "
              "VALUES(?,?,?,?,?,1,?,?,?,?,?)",
              (sid, key, value, scope, ts, old_id, source, hlc, node, rid))
    try:
        c.execute("DELETE FROM memory WHERE sid=? AND key=? AND scope=? AND valid=0 AND id NOT IN ("
                  "SELECT id FROM memory WHERE sid=? AND key=? AND scope=? AND valid=0 "
                  "ORDER BY ts DESC, id DESC LIMIT 5)", (sid, key, scope, sid, key, scope))
    except Exception:
        pass
    if enqueue and OUTBOX_ENABLED:
        c.execute("INSERT OR IGNORE INTO outbox(id,sid,key,value,scope,op,ts,hlc,source,node,created) "
                  "VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                  (rid, sid, key, value, scope, "remember", ts, hlc, source, node, time.time()))
        _coalesce(c, sid, key, scope)
    _mark_applied(c, rid, node, ts)
    return "applied"


def _mark_applied(c, rid, node, ts):
    try:
        c.execute("INSERT OR IGNORE INTO applied_ids(id,node,ts) VALUES(?,?,?)", (str(rid), str(node), float(ts)))
    except Exception:
        pass


def put_records(records, node="", mode="batch"):
    """AUTHORITY_V2: idempotentno + LWW po (ts,hlc,id). Nista starije ne ozivljava."""
    res = {"ok": True, "applied": [], "superseded": [], "duplicate": [], "clamped": [], "noop": []}
    now = time.time()
    if not isinstance(records, list):
        return {"ok": False, "err": "records mora biti lista"}
    try:
        c = _conn(write=True)
    except Exception as e:
        return {"ok": False, "err": str(e)[:160]}
    try:
        for r in sorted([x for x in records if isinstance(x, dict)],
                        key=lambda x: _tup(x.get("ts"), x.get("hlc"), x.get("id"))):
            ts = float(r.get("ts") or now)
            cts = min(max(ts, now - CLAMP_PAST), now + CLAMP_FUTURE)
            if abs(cts - ts) > 0.001:
                res["clamped"].append({"id": r.get("id"), "ts": cts})
                r = dict(r, ts=cts)
            st = _apply_record(c, r, enqueue=False)
            if st in res:
                res[st].append(r.get("id"))
            elif st == "empty":
                res["noop"].append(r.get("id"))
        c.commit()
    except Exception as e:
        try:
            c.rollback()
        except Exception:
            pass
        return {"ok": False, "err": str(e)[:160]}
    finally:
        c.close()
    res["head"] = head("")
    return res


def head(sid=""):
    try:
        c = _conn()
        try:
            r = c.execute("SELECT COUNT(*) n, MAX(hlc) m FROM memory WHERE sid=? AND scope='session'",
                          (str(sid or "")[:200],)).fetchone()
            top = c.execute("SELECT ts,hlc,id,COALESCE(op_id,'') AS op_id FROM memory "
                            "WHERE sid=? AND scope='session' "
                            "ORDER BY ts DESC, hlc DESC, COALESCE(op_id,'') DESC, id DESC LIMIT 1",
                            (str(sid or "")[:200],)).fetchone()
            cu = c.execute("SELECT hlc FROM cleared WHERE sid=?", (str(sid or "")[:200],)).fetchone()
            return {"ok": True, "sid": sid, "count": int(r["n"] or 0), "max_hlc": r["m"] or "",
                    "max_ts": float(top["ts"]) if top else 0.0,
                    "max_hlc_row": (top["hlc"] if top else "") or "",
                    # HEAD_ID_V1: id pobjednika po (ts, hlc, id) -> reconcile moze da odluci
                    # i kad su (ts, hlc) jednaki na dva cvora (bez ovoga: vjecno konzervativno).
                    "max_id": (str(top["op_id"] or top["id"]) if top else ""),
                    "cleared_hlc": (cu["hlc"] if cu else "")}
        finally:
            c.close()
    except Exception as e:
        return {"ok": False, "err": str(e)[:120]}


def live_records(sid="", include_global=True, history=False, original=False, include_cleared=False):
    """READ_V2: svi zapisi iz lokalnog ogledala (bez filtriranja po cutoff-u kad include_cleared)."""
    sid = str(sid or "")[:200]
    try:
        c = _conn()
        try:
            if original:
                q = ("SELECT * FROM memory WHERE sid=? AND scope='session' AND id IN "
                     "(SELECT MIN(id) FROM memory WHERE sid=? AND scope='session' GROUP BY key) ORDER BY ts, id")
                rows = c.execute(q, (sid, sid)).fetchall()
            elif history:
                q = ("SELECT * FROM memory WHERE (scope='session' AND sid=?) OR (?=1 AND scope='global') "
                     "ORDER BY ts, id")
                rows = c.execute(q, (sid, 1 if include_global else 0)).fetchall()
            else:
                q = ("SELECT * FROM memory WHERE valid=1 AND ((scope='session' AND sid=?) "
                     "OR (?=1 AND scope='global')) ORDER BY ts, id")
                rows = c.execute(q, (sid, 1 if include_global else 0)).fetchall()
            cu = _cutoff(c, sid)
            out = []
            for r in rows:
                if not include_cleared and cu and _tup(r["ts"], r["hlc"], r["id"]) <= _tup(cu[0], cu[1], ""):
                    continue
                out.append({"id": r["op_id"] or str(r["id"]), "key": r["key"], "value": r["value"],
                            "scope": r["scope"], "ts": r["ts"], "hlc": r["hlc"] or "",
                            "valid": int(r["valid"]), "origin": r["origin"] or "",
                            "sid": r["sid"]})
            return {"ok": True, "sid": sid, "records": out,
                    "cleared_hlc": (cu[1] if cu else "")}
        finally:
            c.close()
    except Exception as e:
        return {"ok": False, "err": str(e)[:120]}


# ---------------------------------------------------------------- public write

def remember(sid, value, scope="session", source="", enqueue=True, _retry=0):
    """Upiši činjenicu lokalno i (ako je omogućeno) u istu transakciju stavi obavezu slanja."""
    try:
        sid = str(sid or "")[:200]
        scope = str(scope or "session")[:20]
        raw = _clean(value)
        if not raw:
            return {"ok": False, "err": "prazna cinjenica"}
        sid_store = sid if scope == "session" else ""
        n = 0
        _committed = False
        c = _conn(write=True)
        try:
            for part in _split(raw, _entity(raw)):
                rec = {"id": uuid.uuid4().hex, "sid": sid_store, "value": part, "scope": scope,
                       "op": "remember", "ts": time.time(), "hlc": _hlc_now(),
                       "source": source, "node": NODE}
                st = _apply_record(c, rec, enqueue=bool(enqueue and OUTBOX_ENABLED))
                if st == "applied":
                    n += 1
            c.commit()
            _committed = True
        except Exception:
            try:
                c.rollback()
            except Exception:
                pass
            raise
        finally:
            c.close()
        _remote_ok_now = True
        if OUTBOX_ENABLED and n:
            _ensure_flusher()
            if not _cb_open():
                _fr = flush(sids={sid_store}, budget_ms=150) or {}
                _remote_ok_now = bool(_fr.get("ok") and _fr.get("pushed"))
        return {"ok": True, "count": n, "queued": n if OUTBOX_ENABLED else 0,
                "remote": bool(not OUTBOX_ENABLED or _remote_ok_now)}
    except Exception as e:
        _es = str(e).lower()
        # REMEMBER_BUSY_RETRY_V1 (Claude review): retry samo za sqlite3.OperationalError
        # "database is locked" i samo prije commita (nikad dupli upis poslije commita).
        if (not _committed and isinstance(e, sqlite3.OperationalError)
                and "locked" in _es and _retry < 1):
            try:
                time.sleep(0.05 * (_retry + 1))
            except Exception:
                pass
            return remember(sid, value, scope=scope, source=source, enqueue=enqueue, _retry=_retry + 1)
        if _committed:
            return {"ok": True, "count": n, "queued": n if OUTBOX_ENABLED else 0, "remote": False}
        return {"ok": False, "err": str(e)[:160]}


def clear(sid=""):
    """Tombstone cutoff: skriva sve starije zapise, ali ih ne brise (istorija ostaje)."""
    try:
        sid = str(sid or "")[:200]
        rec = {"id": uuid.uuid4().hex, "sid": sid, "scope": "session", "op": "clear",
               "ts": time.time(), "hlc": _hlc_now(), "node": NODE}
        c = _conn(write=True)
        try:
            _apply_record(c, rec, enqueue=bool(OUTBOX_ENABLED))
            c.commit()
        except Exception:
            try:
                c.rollback()
            except Exception:
                pass
            raise
        finally:
            c.close()
        if OUTBOX_ENABLED:
            _ensure_flusher()
        return True
    except Exception:
        return False


# ---------------------------------------------------------------- read path

def _view(sid, include_global=True, history=False, original=False):
    j = live_records(sid, include_global=include_global, history=history, original=original)
    if not j.get("ok"):
        return []
    vals, seen = [], set()
    for r in j.get("records") or []:
        v = _clean(r.get("value"))
        if v and v not in seen:
            seen.add(v)
            vals.append(v)
    return vals


def _refresh(sid, timeout=0.8):
    """PULL: ulij remote zapise u lokalno ogledalo (LWW; bez enqueue)."""
    j = _remote("/session/live", params={"sid": sid, "history": "1", "include_cleared": "1"},
                timeout=timeout)
    if not j or not j.get("ok"):
        _cb_note(False)
        return False
    _cb_note(True)
    recs = [r for r in (j.get("records") or []) if isinstance(r, dict)]
    if recs:
        try:
            c = _conn(write=True)
            try:
                for r in sorted(recs, key=lambda x: _tup(x.get("ts"), x.get("hlc"), x.get("id"))):
                    _apply_record(c, r, enqueue=False)
                c.commit()
            except Exception:
                try:
                    c.rollback()
                except Exception:
                    pass
                raise
            finally:
                c.close()
        except Exception:
            return False
    return True


def _refresh_if_due(sid):
    if not OUTBOX_ENABLED or _cb_open():
        return False
    now = time.time()
    last = float(_REFRESH_LAST.get(sid) or 0)
    if now - last < REFRESH_S:
        return False
    _REFRESH_LAST[sid] = now
    return _refresh(sid)


def _local_head(sid=""):
    """LOCAL_HEAD_V1: (ts, hlc, id) najnovijeg lokalnog reda za sid; (0,'','') ako nema.

    HEAD_ID_V1: `id` je `op_id` (id zapisa koji LWW poredi), pa je trojka uporediva
    sa `head(sid)["max_id"]` autoriteta.
    """
    try:
        c = _conn()
        try:
            r = c.execute("SELECT ts,hlc,id,COALESCE(op_id,'') AS op_id FROM memory "
                          "WHERE sid=? AND scope='session' "
                          "ORDER BY ts DESC, hlc DESC, COALESCE(op_id,'') DESC, id DESC LIMIT 1",
                          (str(sid or "")[:200],)).fetchone()
            return ((float(r["ts"]), str(r["hlc"] or ""), str(r["op_id"] or r["id"]))
                    if r else (0.0, "", ""))
        finally:
            c.close()
    except Exception:
        return (0.0, "", "")


def _local_max_hlc(sid=""):
    """LOCAL_MAX_HLC_V1: najveci `hlc` medju SVIM lokalnim redovima za sid ("" ako nema)."""
    try:
        c = _conn()
        try:
            r = c.execute("SELECT MAX(hlc) m FROM memory WHERE sid=?",
                          (str(sid or "")[:200],)).fetchone()
            return str((r["m"] if r else "") or "")
        finally:
            c.close()
    except Exception:
        return ""


def _remote_head(sid="", timeout=0.8):
    """REMOTE_HEAD_V1: count/max_hlc sa autoriteta; None kad se ne moze porediti.

    HEAD_ID_V1: `max_ts`, `max_hlc_row` i `max_id` se prosljedjuju kad ih autoritet
    salje (novi head); stariji autoritet ih ne salje -> reconcile koristi staro ponasanje.
    """
    j = _remote("/session/head", params={"sid": str(sid or "")[:200]}, timeout=timeout)
    if not isinstance(j, dict) or not j.get("ok") or "count" not in j:
        return None
    try:
        out = {"count": int(j.get("count") or 0), "max_hlc": str(j.get("max_hlc") or "")}
    except Exception:
        return None
    for k in ("max_ts", "max_hlc_row", "max_id"):
        if k in j:
            out[k] = j[k]
    return out


def _backfill_reserve(sid, pair):
    """BACKFILL_COOLDOWN_V1: meta `backfill:<sid>` = `<localmax>|<remotemax>`, 60 s pauza.

    Vrijeme se cuva odvojeno (`backfill_at:<sid>`) da vrijednost ostane tacno u
    propisanom formatu, a da ipak vazi i medju procesima.
    """
    sid = str(sid or "")[:200]
    now = time.time()
    # RESERVE_ATOMIC_V1: provjera i upis u ISTOJ transakciji (BEGIN IMMEDIATE),
    # inace dva threada istovremeno rezervisu i naprave dupli snapshot POST.
    try:
        c = _conn(write=True)
        try:
            last = _meta_get(c, "backfill_at:" + sid)
            if last and now - float(last) < BACKFILL_S:
                try:
                    c.rollback()
                except Exception:
                    pass
                return False
            _meta_set(c, "backfill:" + sid, str(pair))
            _meta_set(c, "backfill_at:" + sid, "%.3f" % now)
            c.commit()
        finally:
            c.close()
    except Exception:
        return False
    return True


def _reconcile(sid, fresh=False):
    """RECONCILE_ON_READ_V1: popravi zastarjeli NE-PRAZAN remote pri citanju.

    1) PULL prvo (`_refresh`, LWW, nikad ne enqueue-uje).
    2) Uporedi lokalni max `(ts,hlc,id)` / `_local_max_hlc` sa `head(sid)` autoriteta.
    3) Ako je lokalno novije (remote prazan ili remote max_hlc < lokalni max_hlc) ->
       jedan bulk `_snapshot_push(sids={sid})`, uz cooldown 60 s po sid-u.
    Nema petlje: pull ne pise u outbox, snapshot push ne cita `facts`.
    """
    if not OUTBOX_ENABLED or _cb_open():
        return False
    sid = str(sid or "")[:200]
    now = time.time()
    if not fresh and now - float(_REFRESH_LAST.get(sid) or 0) < REFRESH_S:
        return False
    _REFRESH_LAST[sid] = now
    if not _refresh(sid):
        return False
    local_ts, local_hlc, local_id = _local_head(sid)
    rh = _remote_head(sid)
    if rh is None or not local_hlc:
        return False
    # RECON_ORDER_V2: poredi ISTI kljuc kao autoritet (ts, hlc); hlc sam nije dovoljan.
    _rhlc = str(rh.get("max_hlc_row") or rh.get("max_hlc") or "")
    if rh.get("max_ts") is None:  # legacy/test head bez ts -> fallback na hlc
        if rh["count"] > 0 and _rhlc and _rhlc >= local_hlc:
            return False
    else:
        _rts = float(rh.get("max_ts") or 0.0)
        _rid = rh.get("max_id")
        # HEAD_ID_V1: puna trojka (ts, hlc, id) kad autoritet salje max_id; bez njega
        # (stariji autoritet) ostaje staro, konzervativno poredjenje (ts, hlc).
        if _rid and rh["count"] > 0:
            if (_rts, _rhlc, str(_rid)) >= (local_ts, local_hlc, str(local_id)):
                return False
        elif rh["count"] > 0 and (_rts, _rhlc) >= (local_ts, local_hlc):
            return False
    if not _backfill_reserve(sid, "%s|%s" % (local_hlc, _rhlc)):
        return False
    _snapshot_push(sids={sid})
    return True


def facts(sid="", include_global=True, history=False, original=False, fresh=False):
    """READ_V2 + RECONCILE_ON_READ_V1.

    `fresh=True` preskace REFRESH_S throttling i tjera pull. Bez REMOTE_URL /
    OUTBOX_ENABLED ostaje cisto lokalno citanje.
    """
    sid = str(sid or "")[:200]
    if OUTBOX_ENABLED:
        try:
            _reconcile(sid, fresh=bool(fresh))
        except Exception:
            pass
    return _view(sid, include_global=include_global, history=history, original=original)


# ---------------------------------------------------------------- flush / backfill

def _pending(limit=400, sids=None):
    try:
        c = _conn()
        try:
            q = "SELECT * FROM outbox WHERE state='pending' AND next_attempt<=?"
            p = [time.time()]
            if sids:
                q += " AND sid IN (%s)" % ",".join("?" * len(sids))
                p += list(sids)
            q += " ORDER BY seq LIMIT ?"
            p.append(int(limit))
            return [dict(r) for r in c.execute(q, p)]
        finally:
            c.close()
    except Exception:
        return []


def _mark(rows, ack_map=None, done=True, err="", backoff=None, attempts=None):
    ack_map = ack_map or {}
    try:
        c = _conn(write=True)
        try:
            for r in rows:
                rid = r["id"]
                ack = ack_map.get(rid)
                if done:
                    c.execute("UPDATE outbox SET state='done', ack=?, acked_at=? WHERE id=?",
                              (ack or "applied", time.time(), rid))
                else:
                    c.execute("UPDATE outbox SET attempts=?, next_attempt=?, last_err=? WHERE id=?",
                              (int(attempts if attempts is not None else (r.get("attempts") or 0) + 1),
                               float(backoff if backoff is not None else time.time() + 5), str(err)[:160], rid))
            c.commit()
        except Exception:
            try:
                c.rollback()
            except Exception:
                pass
            raise
        finally:
            c.close()
    except Exception:
        pass


def flush(budget_ms=1500, max_records=400, max_bytes=48 * 1024, sids=None):
    """Pošalji pending iz outbox-a; jedan POST /session/put za više sidova, idempotentno po id."""
    if not OUTBOX_ENABLED:
        return {"ok": False, "reason": "disabled", "pushed": 0}
    if _cb_open():
        return {"ok": False, "reason": "circuit_open", "pushed": 0}
    t0 = time.time()
    pushed = 0
    while time.time() - t0 < budget_ms / 1000.0:
        rows = _pending(max_records, sids=sids)
        if not rows:
            break
        chunk, size = [], 0
        for r in rows:
            rec = {"id": r["id"], "sid": r["sid"], "key": r["key"], "value": r["value"],
                   "scope": r["scope"], "op": r["op"], "ts": r["ts"], "hlc": r["hlc"],
                   "source": r["source"], "node": r["node"]}
            b = len(json.dumps(rec, ensure_ascii=False).encode("utf-8"))
            if chunk and size + b > max_bytes:
                break
            chunk.append(rec)
            size += b
        if not chunk:
            break
        code, body = _transport("POST", "/session/put",
                                payload={"node": NODE, "mode": "batch", "records": chunk},
                                timeout=max(REMOTE_TIMEOUT, 5.0))
        if code == 200 and body and body.get("ok"):
            _cb_note(True)
            ack = {}
            for st, ids in (("applied", body.get("applied")), ("superseded", body.get("superseded")),
                            ("duplicate", body.get("duplicate")), ("noop", body.get("noop"))):
                for rid in (ids or []):
                    ack[rid] = st
            # ACK_STRICT_V1: samo id-jevi koje je autoritet stvarno potvrdio su "done";
            # ostali (parcijalan odgovor) ostaju pending i salju se ponovo.
            _acked = [r for r in chunk if r["id"] in ack]
            _unacked = [r for r in chunk if r["id"] not in ack]
            if _acked:
                _mark(_acked, ack_map=ack, done=True)
            if _unacked:
                _mark(_unacked, done=False, backoff=time.time() + 2, err="no_ack")
            pushed += len(_acked)
            if _unacked:
                return {"ok": False, "reason": "partial_ack", "pushed": pushed}
            if body.get("superseded"):
                _refresh(str(chunk[0].get("sid") or ""), timeout=1.0)
        elif code == 429:
            _cb_note(True)  # rate limit nije kvar
            _mark(chunk, done=False, backoff=time.time() + 60, err="rate_limited")
            return {"ok": False, "reason": "rate_limited", "pushed": pushed}
        elif code == 413:
            max_bytes = max(4096, max_bytes // 2)
            continue
        else:
            _cb_note(False)
            _mark(chunk, done=False, backoff=time.time() + min(300, 2 ** min(9, (chunk[0].get("attempts") or 0) + 1)),
                  err=str(body or code or "transport")[:120])
            return {"ok": False, "reason": "transport", "pushed": pushed}
        if time.time() - t0 > budget_ms / 1000.0:
            break
    _prune_done()
    return {"ok": True, "pushed": pushed}


def _prune_done():
    """OUTBOX_PRUNE_V1: done redovi stariji od 24h i van zadnjih 1000 ne rastu u nedogled."""
    try:
        c = _conn(write=True)
        try:
            c.execute("DELETE FROM outbox WHERE state='done' AND acked_at < ? AND seq < "
                      "(SELECT COALESCE(MAX(seq),0)-1000 FROM outbox)", (time.time() - 86400,))
            c.commit()
        finally:
            c.close()
    except Exception:
        pass


def _local_rows(sids=None, include_cleared=True):
    try:
        c = _conn()
        try:
            q = "SELECT * FROM memory"
            p = []
            if sids:
                q += " WHERE sid IN (%s)" % ",".join("?" * len(sids))
                p = list(sids)
            q += " ORDER BY ts, id"
            rows = [dict(r) for r in c.execute(q, p)]
            out = []
            for r in rows:
                out.append({"id": r["op_id"] or ("legacy-%s" % r["id"]), "sid": r["sid"],
                            "key": r["key"], "value": r["value"], "scope": r["scope"],
                            "op": "remember", "ts": r["ts"], "hlc": r["hlc"] or "",
                            "source": r["source"] or "", "node": r["origin"] or NODE,
                            "valid": int(r["valid"])})
            return out
        finally:
            c.close()
    except Exception:
        return []


def _snapshot_push(sids=None, only_if_remote_empty=False):
    if not OUTBOX_ENABLED or _cb_open():
        return {"ok": False, "pushed": 0}
    if only_if_remote_empty and sids:
        j = _remote("/session/head", params={"sid": list(sids)[0]}, timeout=0.8)
        if j and int(j.get("count") or 0) > 0:
            return {"ok": True, "pushed": 0, "reason": "remote_not_empty"}
    rows = _local_rows(sids=sids)
    # TOMBSTONE_PUSH_V1: bez ovoga bi snapshot vratio obrisane sesije na autoritet.
    try:
        c = _conn()
        try:
            q = "SELECT * FROM cleared"
            p = []
            if sids:
                q += " WHERE sid IN (%s)" % ",".join("?" * len(sids))
                p = list(sids)
            tombs = [{"id": "tomb-%s-%s" % (r["sid"], r["hlc"]), "sid": r["sid"], "key": None,
                      "value": None, "scope": "session", "op": "clear", "ts": r["ts"],
                      "hlc": r["hlc"], "source": "tombstone", "node": NODE}
                     for r in c.execute(q, p)]
        finally:
            c.close()
        rows = tombs + rows
    except Exception:
        pass
    if not rows:
        return {"ok": True, "pushed": 0}
    # samo najnovije stanje po kljucu + do 3 istorijske verzije (da "prvobitno" ostane)
    rows = rows[-600:]
    n = 0
    for i in range(0, len(rows), 250):
        chunk = rows[i:i + 250]
        code, body = _transport("POST", "/session/put",
                                payload={"node": NODE, "mode": "snapshot", "records": chunk},
                                timeout=max(REMOTE_TIMEOUT, 6.0))
        if code == 200 and body and body.get("ok"):
            n += len(chunk)
            _cb_note(True)
        else:
            _cb_note(False)
            break
    return {"ok": True, "pushed": n}


def _ensure_flusher():
    if not OUTBOX_ENABLED or _FLUSHER["t"]:
        return
    t = threading.Thread(target=_flush_loop, name="gama-session-flusher", daemon=True)
    _FLUSHER["t"] = t
    t.start()


def _flush_loop():
    delay = 5.0
    while not _FLUSHER["stop"].is_set():
        try:
            pend = len(_pending(1)) > 0
            if pend or _cb_open():
                flush(budget_ms=1500)
                delay = 5.0
            else:
                delay = min(delay * 1.5, 30.0)
        except Exception:
            delay = 30.0
        _FLUSHER["stop"].wait(delay)


def outbox_status():
    try:
        c = _conn()
        try:
            p = c.execute("SELECT COUNT(*) n, MIN(created) t FROM outbox WHERE state='pending'").fetchone()
            d = c.execute("SELECT COUNT(*) n FROM outbox WHERE state='dead'").fetchone()
            return {"ok": True, "pending": int(p["n"] or 0),
                    "oldest_pending_age_s": (time.time() - float(p["t"])) if p["t"] else 0,
                    "dead": int(d["n"] or 0), "node": NODE,
                    "authority": _is_authority(), "remote": REMOTE_URL,
                    "circuit_open": _cb_open()}
        finally:
            c.close()
    except Exception as e:
        return {"ok": False, "err": str(e)[:120]}


def migrate_json(path, scope="session"):
    """Jednokratni import starog JSON-a; ne pravi outbox (snapshot se šalje odvojeno)."""
    try:
        if not path or not os.path.isfile(path):
            return 0
        once = "migrate_once:" + os.path.abspath(path)
        c = _conn()
        try:
            if _meta_get(c, once) == "1":
                return 0
        finally:
            c.close()
        data = json.load(open(path, encoding="utf-8", errors="replace"))
        n = 0
        if isinstance(data, dict):
            for sid, vals in data.items():
                if isinstance(vals, list):
                    for v in vals:
                        n += int(remember(str(sid), v, scope=scope, source="migrate")["count"] or 0)
        elif isinstance(data, list):
            for v in data:
                n += int(remember("", v, scope=scope, source="migrate")["count"] or 0)
        c = _conn(write=True)
        try:
            _meta_set(c, once, "1")
            c.commit()
        except Exception:
            try:
                c.rollback()
            except Exception:
                pass
            raise
        finally:
            c.close()
        return n
    except Exception:
        return 0


def _cli(argv):
    cmd = (argv[1] if len(argv) > 1 else "status").strip().lower()
    if cmd == "status":
        print(json.dumps(outbox_status(), ensure_ascii=False))
        return 0
    if cmd == "flush":
        print(json.dumps(flush(budget_ms=4000), ensure_ascii=False))
        return 0
    if cmd == "sync":
        print(json.dumps(_snapshot_push(), ensure_ascii=False))
        return 0
    if cmd == "outbox":
        rows = _pending(limit=20)
        print(json.dumps(rows, ensure_ascii=False, default=str))
        return 0
    print("upotreba: gama_session.py status|flush|sync|outbox")
    return 2


if __name__ == "__main__":
    import sys
    raise SystemExit(_cli(sys.argv))
