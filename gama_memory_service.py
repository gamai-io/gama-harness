# -*- coding: utf-8 -*-
"""gama_memory_service.py — MEMORY_SERVICE_V1 (P4 dubokog audita DEEP3/DEEP_SYNTHESIS).

Jedna tabela (SQLite) za sve cinjenice i task_state:
  memories(id, type, scope, scope_id, key, value, source_ref, valid, ts, ttl,
           supersedes, pii, meta)

- Write: `write(...)`; isti (type, scope, scope_id, key) -> stari valid=0, novi supersedes=stari id.
- Recall: tokenizacija sa foldanjem dijakritike, stop-rijeci, relevantnost (svi nosivi tokeni moraju
  matchati; generic tokeni nose manju tezinu), scope gate (global + svoj sid), dedup/supersede,
  TTL, PII gate (PII zapisi se ne vracaju za opste/creative upite).
- Task state: `task_save/task_load/task_clear` za "nastavi" (goal, plan, last_tool, files_tests).
- Legacy import: `bootstrap_from_files()` uvozi `_global_facts.json` i `_sid_facts.json` u tabelu.
"""
import hashlib
import json
import os
import re
import sqlite3
import threading
import time

DB_PATH = os.environ.get("GAMA_MEMORY_DB", "/opt/gama-harness/_memory_service.sqlite")
# F6.4: _LOCK guards only in-memory bookkeeping (_BOOT/_INIT_DONE). Never hold it
# across SQLite connect/I/O: concurrent callers use short-lived connections with a
# bounded timeout/busy_timeout and fail open (write->0, recall->[]) if the DB is busy.
_LOCK = threading.Lock()
_BOOT = {"done": False}
_INIT_DONE = set()
_DB_TIMEOUT = 0.3
_DB_BUSY_MS = 300

_STOP = set((
    "koji koja koje kakav kakva kakvo kako zasto zasto gdje gde kada kad sta the and je li se u na za "
    "i od do po sa su da ne mi ti on ona to taj ta te tamo ovdje reci kazi molim please zove zovu "
    "kakve kakvog kakvom bio bila bilo nije nisu sam si smo ste ima li imamo koliko kolika koliki "
    "koji koja koje mi moj moja moje tvoj ti vas vasa nase nasa "
    # RECALL_FILLERS_V1: pitanja tipa "sta je zadnje uradjeno vezano za X" - filler rijeci ne smiju rusiti recall
    "vezano povezano zadnje zadnji zadnjih nedavno trenutno ukratko detaljno pitanje odgovor odgovori "
    "radi rade radilo uradjeno uradeno sve sto tim timu vezi oko hvala znaci dakle sad sada poslije prije "
    "danas juce sutra ono ovdje tamo".split()
))
_GEN = set((
    "kod sifra sifru sifre broj ime grad adresa adresu telefon email mejl projekat projekt kupac "
    "klijent firma faktura cijena budzet test boja vrijednost podatak info kontakt".split()
))
_PII_RE = re.compile(
    r"(?i)([A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}|\+?\d[\d\s/-]{7,}\d|"
    r"\b(?:jmbg|iban|račun|racun|adresa|telefon|tel|email|mejl|kupac|klijent|kontakt)\b)")
_FOLD = str.maketrans({"č": "c", "ć": "c", "š": "s", "ž": "z", "đ": "d",
                       "Č": "c", "Ć": "c", "Š": "s", "Ž": "z", "Đ": "d"})


def _fold(t):
    try:
        return str(t or "").translate(_FOLD).lower().replace("dj", "d")
    except Exception:
        return str(t or "").lower()


def _conn():
    try:
        os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    except Exception:
        pass
    c = sqlite3.connect(DB_PATH, timeout=_DB_TIMEOUT)
    try:
        c.execute("PRAGMA busy_timeout=%d" % _DB_BUSY_MS)
        c.execute("PRAGMA synchronous=NORMAL")
    except Exception:
        pass
    c.row_factory = sqlite3.Row
    return c


def _init():
    p = os.path.abspath(DB_PATH)
    with _LOCK:
        if p in _INIT_DONE and os.path.exists(DB_PATH):
            return
    c = _conn()
    try:
        try:
            c.execute("PRAGMA journal_mode=WAL")
        except Exception:
            pass
        c.execute("""CREATE TABLE IF NOT EXISTS memories(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            type TEXT NOT NULL DEFAULT 'fact',
            scope TEXT NOT NULL DEFAULT 'global',
            scope_id TEXT NOT NULL DEFAULT '',
            key TEXT NOT NULL DEFAULT '',
            value TEXT NOT NULL DEFAULT '',
            source_ref TEXT NOT NULL DEFAULT '',
            valid INTEGER NOT NULL DEFAULT 1,
            ts REAL NOT NULL DEFAULT 0,
            ttl REAL NOT NULL DEFAULT 0,
            supersedes INTEGER NOT NULL DEFAULT 0,
            pii INTEGER NOT NULL DEFAULT 0,
            meta TEXT NOT NULL DEFAULT '')""")
        c.execute("CREATE INDEX IF NOT EXISTS ix_mem_lookup ON memories(type,scope,scope_id,key,valid)")
        c.commit()
        with _LOCK:
            _INIT_DONE.add(p)
    finally:
        c.close()


def _tokens(q):
    t = _fold(q)
    raw = re.findall(r"[a-z0-9][a-z0-9\-_.]{1,}", t)
    out = []
    for w in raw:
        w = w.strip("._-")
        if not w or w in _STOP:
            continue
        if len(w) < 3 and not any(ch.isdigit() for ch in w):
            continue
        out.append(w)
    # dedup, sacuvaj red
    return list(dict.fromkeys(out))


def _token_weight(w):
    if any(c.isdigit() for c in w):
        return 4.0
    if w in _GEN:
        return 1.0
    return 3.0 if len(w) >= 5 else 2.0


def derive_key(text):
    """Kljuc za supersede: iz subject dijela 'X je Y' -> k:<tokeni>; inace hash vrijednosti."""
    try:
        t = _fold(text)
        subj = re.split(r"\s+(?:je|su|se\s+zove|zove\s+se|=)\s+", t, maxsplit=1)[0]
        toks = [w for w in re.findall(r"[a-z0-9\-]{3,}", subj) if w not in _STOP]
        if toks:
            return "k:" + "-".join(dict.fromkeys(toks))[:70]
        return "v:" + hashlib.sha1(t.encode("utf-8", "replace")).hexdigest()[:16]
    except Exception:
        return "v:x"


def pii_like(text):
    try:
        return bool(_PII_RE.search(str(text or "")))
    except Exception:
        return False


def _expire(c, scope="", scope_id=""):
    now = time.time()
    try:
        c.execute("UPDATE memories SET valid=0 WHERE valid=1 AND ttl>0 AND ts+ttl<?", (now,))
        c.commit()
    except Exception:
        pass


def write(typ, scope, scope_id, key, value, source_ref="", ttl=0.0, pii=None, supersedes=None, meta=None):
    try:
        _init()
        _init_ok = True
    except Exception:
        pass
    try:
        typ = str(typ or "fact")
        scope = str(scope or "global")
        scope_id = str(scope_id or "")
        value = str(value or "").strip()[:2000]
        if not value:
            return 0
        key = str(key or derive_key(value))[:120]
        if pii is None:
            # MEM_PII_V1: PII se flaguje bez obzira na scope/type (global fact sa emailom/telefonom je i dalje PII)
            pii = 1 if pii_like(value) else 0
        now = time.time()
        c = _conn()
        try:
            _expire(c)
            prev = c.execute(
                "SELECT id FROM memories WHERE type=? AND scope=? AND scope_id=? AND key=? AND valid=1 ORDER BY id DESC",
                (typ, scope, scope_id, key)).fetchall()
            sup = int(supersedes or (prev[0]["id"] if prev else 0))
            if prev:
                ids = [r["id"] for r in prev]
                c.execute("UPDATE memories SET valid=0 WHERE id IN (%s)" % ",".join("?" * len(ids)), ids)
            cur = c.execute(
                "INSERT INTO memories(type,scope,scope_id,key,value,source_ref,valid,ts,ttl,supersedes,pii,meta)"
                " VALUES(?,?,?,?,?,?,1,?,?,?,?,?)",
                (typ, scope, scope_id, key, value, str(source_ref or "")[:200], now,
                 float(ttl or 0), sup, int(pii or 0),
                 json.dumps(meta or {}, ensure_ascii=False)[:1000]))
            c.commit()
            return int(cur.lastrowid or 0)
        finally:
            c.close()
    except Exception:
        return 0


def _row_dict(r, score=0.0):
    try:
        return {"id": r["id"], "type": r["type"], "scope": r["scope"], "scope_id": r["scope_id"],
                "key": r["key"], "value": r["value"], "source_ref": r["source_ref"],
                "ts": r["ts"], "ttl": r["ttl"], "supersedes": r["supersedes"],
                "pii": bool(r["pii"]), "score": round(float(score), 3)}
    except Exception:
        return {}


def recall(query, sid="", k=5, allow_pii=False, include_legacy=True):
    """Vrati relevantne zapise (sortirano score desc, ts desc). Prazno = nema relevantnog."""
    try:
        _init()
        bootstrap_from_files() if include_legacy else None
        toks = _tokens(query)
        if not toks:
            return []
        total_w = sum(_token_weight(w) for w in toks)
        sid_s = str(sid or "")
        c = _conn()
        try:
            _expire(c)
            if sid_s:
                rows = c.execute(
                    "SELECT * FROM memories WHERE valid=1 AND type!='task_state' AND (scope='global' OR (scope='sid' AND scope_id=?))",
                    (sid_s,)).fetchall()
            else:
                rows = c.execute(
                    "SELECT * FROM memories WHERE valid=1 AND type!='task_state' AND scope='global'").fetchall()
        finally:
            c.close()
        scored = []
        for r in rows:
            if r["pii"] and not allow_pii:
                continue
            fl = _fold((r["key"] or "") + " " + (r["value"] or ""))
            matched_w = 0.0
            matched_n = 0
            for w in toks:
                hit = (w in fl) or (len(w) >= 5 and w[:5] in fl) or (len(w) >= 6 and w[:6] in fl)
                if hit:
                    matched_w += _token_weight(w)
                    matched_n += 1
            if matched_n == 0:
                continue
            ratio = matched_w / (total_w or 1.0)
            if ratio < 0.66 and not (matched_n >= 2 and matched_w >= 5.0 and ratio >= 0.6):
                continue
            if len(toks) >= 2 and matched_n < 2 and ratio < 0.8:
                continue
            sc = matched_w * 2.0 + ratio * 3.0
            if r["scope"] == "sid" and sid_s and r["scope_id"] == sid_s:
                sc += 0.5
            # dedup po key vec u bazi (samo valid=1), ali razlike scope: prednost novijem
            scored.append((sc, r))
        scored.sort(key=lambda x: (x[0], float(x[1]["ts"] or 0)), reverse=True)
        out = []
        seen_keys = set()
        for sc, r in scored:
            dk = (r["type"], r["key"])
            if dk in seen_keys:
                continue
            seen_keys.add(dk)
            out.append(_row_dict(r, sc))
            if len(out) >= int(k or 5):
                break
        return out
    except Exception:
        return []


def bootstrap_from_files():
    """Uvezi legacy _global_facts.json i _sid_facts.json u jednu tabelu (idempotentno, batch)."""
    try:
        if _BOOT["done"]:
            return
        _init()
        base = os.path.dirname(DB_PATH)
        gf = os.environ.get("GAMA_GLOBAL_FACTS_F", os.path.join(base, "_global_facts.json"))
        sf = os.environ.get("GAMA_SID_FACTS_F", os.path.join(base, "_sid_facts.json"))
        try:
            g = json.load(open(gf, encoding="utf-8")) if os.path.isfile(gf) else []
        except Exception:
            g = []
        try:
            sd = json.load(open(sf, encoding="utf-8")) if os.path.isfile(sf) else {}
        except Exception:
            sd = {}
        now = time.time()
        c = _conn()
        try:
            existing = set()
            for r in c.execute("SELECT scope,scope_id,value FROM memories").fetchall():
                existing.add((r["scope"], r["scope_id"], _fold(r["value"])))
            rows = []
            for f in (g or []):
                if not isinstance(f, str) or not f.strip():
                    continue
                v = f.strip()[:2000]
                k = ("global", "", _fold(v))
                if k in existing:
                    continue
                existing.add(k)
                rows.append(("fact", "global", "", derive_key(v), v, "legacy_global", now, 0.0, int(pii_like(v))))
            for sid, lst in (sd or {}).items():
                for f in (lst or []):
                    if not isinstance(f, str) or not f.strip():
                        continue
                    v = f.strip()[:2000]
                    k = ("sid", str(sid), _fold(v))
                    if k in existing:
                        continue
                    existing.add(k)
                    rows.append(("fact", "sid", str(sid), derive_key(v), v, "legacy_sid", now, 0.0, int(pii_like(v))))
            if rows:
                c.executemany(
                    "INSERT INTO memories(type,scope,scope_id,key,value,source_ref,valid,ts,ttl,supersedes,pii,meta)"
                    " VALUES(?,?,?,?,?,?,1,?,?,0,?,'{}')", rows)
                c.commit()
            with _LOCK:
                _BOOT["done"] = True
        finally:
            c.close()
    except Exception:
        pass


def forget(sid, key=""):
    try:
        _init()
        c = _conn()
        try:
            if key:
                c.execute("UPDATE memories SET valid=0 WHERE scope='sid' AND scope_id=? AND key=?", (str(sid), str(key)))
            else:
                c.execute("UPDATE memories SET valid=0 WHERE scope='sid' AND scope_id=?", (str(sid),))
            c.commit()
        finally:
            c.close()
    except Exception:
        pass


# ---------------- task_state (P4: "nastavi") ----------------

def task_save(sid, state, ttl=7 * 86400):
    try:
        if not sid:
            return 0
        st = dict(state or {})
        st["schema_version"] = 1
        st["type"] = "task_state"
        st["sid"] = str(sid)
        st["updated_at"] = time.time()
        if "created_at" not in st:
            st["created_at"] = st["updated_at"]
        st["expires_at"] = st["updated_at"] + float(ttl or 7 * 86400)
        return write("task_state", "sid", str(sid), "current",
                     json.dumps(st, ensure_ascii=False)[:8000],
                     source_ref=st.get("status", ""), ttl=float(ttl or 7 * 86400), pii=0,
                     meta={"goal": str(st.get("goal") or "")[:200]})
    except Exception:
        return 0


def task_load(sid):
    try:
        if not sid:
            return None
        _init()
        c = _conn()
        try:
            _expire(c)
            r = c.execute(
                "SELECT value FROM memories WHERE type='task_state' AND scope='sid' AND scope_id=? AND key='current' AND valid=1 ORDER BY id DESC LIMIT 1",
                (str(sid),)).fetchone()
        finally:
            c.close()
        if not r:
            return None
        st = json.loads(r["value"])
        if st.get("expires_at") and float(st["expires_at"]) < time.time():
            return None
        return st
    except Exception:
        return None


def task_clear(sid):
    try:
        if not sid:
            return
        _init()
        c = _conn()
        try:
            c.execute("UPDATE memories SET valid=0 WHERE type='task_state' AND scope='sid' AND scope_id=? AND key='current'",
                      (str(sid),))
            c.commit()
        finally:
            c.close()
    except Exception:
        pass
