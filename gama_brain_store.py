#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gama_brain_store.py — multi-session persistent memory for GAMA.

Postgres (gama brain DB) when available, otherwise SQLite.  No heavy
dependencies: stdlib + psycopg2 (already used by memory).  Every public
method is fail-open: on any storage/embedding error it logs and returns a safe
empty value, never raises.

Table `memory` keeps every version (valid + invalid).  `memory_links` records
relations (supersedes, contradicts, complements).  Full-text search uses
Postgres tsvector or SQLite FTS5; vector search uses the optional embedding
column.  Results are fused with Reciprocal Rank Fusion (RRF).
"""
from __future__ import annotations

import json
import math
import os
import re
import sqlite3
import struct
import sys
import threading
import time
import urllib.request

STATUSES = ("verified", "stale", "wrong", "draft", "superseded")
RRF_K = 60

_STOP = {
    "i", "u", "na", "za", "od", "do", "je", "su", "se", "da", "li", "kako",
    "sta", "šta", "koji", "koja", "koje", "the", "a", "of", "to", "and",
    "is", "are", "be", "with", "iz", "po",
}

_PG_DEFAULTS = dict(
    host=os.environ.get("GAMA_PG_HOST", "127.0.0.1"),
    port=int(os.environ.get("GAMA_PG_PORT", "5433")),
    dbname=os.environ.get("GAMA_PG_DB", "gama"),
    user=os.environ.get("GAMA_PG_USER", "gama"),
    password=os.environ.get("GAMA_PG_PASS", ""),
)

_DEFAULT_SQLITE = os.environ.get(
    "GAMA_BRAIN_SQLITE", "/opt/gama-harness/data/brain_store.sqlite3"
)


def _log(*a):
    print("[brain-store]", *a, file=sys.stderr, flush=True)


def _terms(q):
    ws = re.findall(r"[0-9A-Za-zÀ-ž]+", (q or "").lower())
    return [w for w in ws if len(w) >= 2 and w not in _STOP]


def _pack(vec):
    if not vec:
        return None
    try:
        return struct.pack("<%df" % len(vec), *[float(x) for x in vec])
    except Exception:
        return None


def _unpack(blob):
    if not blob:
        return None
    try:
        b = bytes(blob)
        if len(b) % 4:
            return None
        return struct.unpack("<%df" % (len(b) // 4), b)
    except Exception:
        return None


def _cos(a, b):
    if not a or not b:
        return 0.0
    n = min(len(a), len(b))
    dot = sum(a[i] * b[i] for i in range(n))
    na = math.sqrt(sum(x * x for x in a[:n]))
    nb = math.sqrt(sum(x * x for x in b[:n]))
    if na <= 0 or nb <= 0:
        return 0.0
    return dot / (na * nb)


def _like_term(t):
    return "%" + t.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


class BrainStore:
    """Persistent, versioned, multi-session memory store."""

    def __init__(self, path=None, dsn=None, embed=None, sqlite_fallback=True):
        self._lock = threading.RLock()
        self._schema_ready = False
        self._init_error = None
        self._closed = False
        self._embed_cache = {}
        self._embed_cache_lock = threading.Lock()
        self._sqlite_path = path
        self._pg_dsn = dsn

        if path is not None:
            self.backend = "sqlite"
        elif dsn is not None:
            self.backend = "postgres"
        else:
            self.backend = "postgres"

        self._sqlite_fallback = sqlite_fallback
        self._embed_fn = self._make_embed(embed)
        self._configure_backend()

    def _make_embed(self, embed):
        if embed is False:
            return None
        if callable(embed):
            return embed
        if os.environ.get("GAMA_BRAIN_STORE_EMBED", "1") != "1":
            return None
        return self._http_embed

    def _configure_backend(self):
        candidates = []
        if self.backend == "sqlite":
            candidates.append("sqlite")
        else:
            candidates.append("postgres")
            if self._sqlite_fallback:
                candidates.append("sqlite")
        last = None
        for be in candidates:
            self.backend = be
            try:
                if be == "sqlite":
                    if not self._sqlite_path:
                        self._sqlite_path = _DEFAULT_SQLITE
                    parent = os.path.dirname(os.path.abspath(self._sqlite_path))
                    if parent:
                        os.makedirs(parent, exist_ok=True)
                con = self._connect()
                try:
                    self._ensure_schema(con)
                finally:
                    con.close()
                self._schema_ready = True
                return
            except Exception as e:  # pragma: no cover - depends on host
                last = e
                self._schema_ready = False
        self._init_error = str(last) if last else "no backend"
        _log("no backend available:", self._init_error)

    def _connect(self):
        if self.backend == "sqlite":
            con = sqlite3.connect(self._sqlite_path, timeout=5.0, check_same_thread=False)
            con.row_factory = sqlite3.Row
            con.execute("PRAGMA busy_timeout=5000")
            return con
        import psycopg2

        opts = dict(self._pg_dsn) if isinstance(self._pg_dsn, dict) else dict(_PG_DEFAULTS)
        opts["connect_timeout"] = int(opts.get("connect_timeout", 3))
        return psycopg2.connect(**opts)

    @property
    def _ph(self):
        return "?" if self.backend == "sqlite" else "%s"

    def _ensure_schema(self, con):
        if self.backend == "sqlite":
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS memory (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    topic TEXT NOT NULL,
                    fact TEXT NOT NULL,
                    kind TEXT NOT NULL DEFAULT 'fact',
                    scope TEXT NOT NULL DEFAULT 'global',
                    source TEXT,
                    agent TEXT,
                    session_id TEXT,
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL,
                    valid INTEGER NOT NULL DEFAULT 1,
                    status TEXT NOT NULL DEFAULT 'draft',
                    confidence REAL NOT NULL DEFAULT 0.7,
                    supersedes_id INTEGER,
                    embedding BLOB,
                    hits INTEGER NOT NULL DEFAULT 0,
                    last_used_at REAL,
                    withdrawn_at REAL,
                    withdraw_reason TEXT
                );
                CREATE INDEX IF NOT EXISTS memory_topic_idx ON memory(topic);
                CREATE INDEX IF NOT EXISTS memory_scope_idx ON memory(scope);
                CREATE INDEX IF NOT EXISTS memory_valid_idx ON memory(valid, status);
                CREATE TABLE IF NOT EXISTS memory_links (
                    from_id INTEGER NOT NULL,
                    to_id INTEGER NOT NULL,
                    rel TEXT NOT NULL,
                    created_at REAL NOT NULL,
                    PRIMARY KEY (from_id, to_id, rel)
                );
                CREATE VIRTUAL TABLE IF NOT EXISTS memory_fts USING fts5(
                    topic, fact,
                    content='memory',
                    content_rowid='id',
                    tokenize='unicode61 remove_diacritics 2'
                );
                CREATE TRIGGER IF NOT EXISTS memory_ai AFTER INSERT ON memory BEGIN
                    INSERT INTO memory_fts(rowid, topic, fact)
                    VALUES (new.id, new.topic, new.fact);
                END;
                CREATE TRIGGER IF NOT EXISTS memory_ad AFTER DELETE ON memory BEGIN
                    INSERT INTO memory_fts(memory_fts, rowid, topic, fact)
                    VALUES ('delete', old.id, old.topic, old.fact);
                END;
                CREATE TRIGGER IF NOT EXISTS memory_au AFTER UPDATE OF topic, fact ON memory BEGIN
                    INSERT INTO memory_fts(memory_fts, rowid, topic, fact)
                    VALUES ('delete', old.id, old.topic, old.fact);
                    INSERT INTO memory_fts(rowid, topic, fact)
                    VALUES (new.id, new.topic, new.fact);
                END;
                """
            )
            con.commit()
            return

        cur = con.cursor()
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS memory (
                id BIGSERIAL PRIMARY KEY,
                topic TEXT NOT NULL,
                fact TEXT NOT NULL,
                kind TEXT NOT NULL DEFAULT 'fact',
                scope TEXT NOT NULL DEFAULT 'global',
                source TEXT,
                agent TEXT,
                session_id TEXT,
                created_at DOUBLE PRECISION NOT NULL,
                updated_at DOUBLE PRECISION NOT NULL,
                valid BOOLEAN NOT NULL DEFAULT TRUE,
                status TEXT NOT NULL DEFAULT 'draft',
                confidence DOUBLE PRECISION NOT NULL DEFAULT 0.7,
                supersedes_id BIGINT,
                embedding BYTEA,
                hits INTEGER NOT NULL DEFAULT 0,
                last_used_at DOUBLE PRECISION,
                withdrawn_at DOUBLE PRECISION,
                withdraw_reason TEXT,
                content_tsv tsvector GENERATED ALWAYS AS (
                    to_tsvector('simple', coalesce(topic, '') || ' ' || coalesce(fact, ''))
                ) STORED
            )
            """
        )
        cur.execute("CREATE INDEX IF NOT EXISTS memory_topic_idx ON memory(topic)")
        cur.execute("CREATE INDEX IF NOT EXISTS memory_scope_idx ON memory(scope)")
        cur.execute("CREATE INDEX IF NOT EXISTS memory_valid_idx ON memory(valid, status)")
        cur.execute("CREATE INDEX IF NOT EXISTS memory_fts_idx ON memory USING GIN(content_tsv)")
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS memory_links (
                from_id BIGINT NOT NULL,
                to_id BIGINT NOT NULL,
                rel TEXT NOT NULL,
                created_at DOUBLE PRECISION NOT NULL,
                PRIMARY KEY (from_id, to_id, rel)
            )
            """
        )
        con.commit()

    def _prepare(self):
        if self._closed:
            return False
        if self._schema_ready:
            return True
        with self._lock:
            if self._schema_ready:
                return True
            self._configure_backend()
            return self._schema_ready

    @property
    def _valid_true(self):
        return "1" if self.backend == "sqlite" else "TRUE"

    def _scope_sql(self, alias="m", scope=None):
        sc = (scope or "global").strip()
        if not sc or sc == "global":
            return " AND %s.scope=%s" % (alias, self._ph), ["global"]
        return " AND (%s.scope=%s OR %s.scope=%s)" % (alias, self._ph, alias, self._ph), [
            "global",
            sc,
        ]

    def _status_sql(self, include_stale, alias="m"):
        if include_stale:
            return ""
        return " AND %s.status NOT IN ('stale','wrong')" % alias

    def _http_embed(self, text):
        url = os.environ.get("GAMA_EMBED_URL", "http://127.0.0.1:8064/v1/embeddings")
        model = os.environ.get("GAMA_EMBED_MODEL", "bge-m3")
        timeout = float(os.environ.get("GAMA_BRAIN_EMBED_TIMEOUT", "1.5"))
        body = json.dumps({"model": model, "input": text}).encode("utf-8")
        req = urllib.request.Request(
            url, data=body, headers={"Content-Type": "application/json"}
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        return list(data["data"][0]["embedding"])

    def _embed(self, text):
        if not self._embed_fn or not text:
            return None
        key = text.strip()
        with self._embed_cache_lock:
            hit = self._embed_cache.get(key)
        if hit is not None:
            return hit
        try:
            vec = self._embed_fn(key)
            if vec:
                vec = [float(x) for x in vec]
                with self._embed_cache_lock:
                    if len(self._embed_cache) > 512:
                        self._embed_cache.clear()
                    self._embed_cache[key] = vec
                return vec
        except Exception as e:
            _log("embed failed:", e)
        return None

    # ------------------------------------------------------------------ write
    def write(
        self,
        topic,
        fact,
        kind="fact",
        agent=None,
        session_id=None,
        source=None,
        confidence=0.7,
        scope="global",
        status="draft",
        embedding=None,
        supersedes_id=None,
        replace=False,
    ):
        topic = (topic or "").strip()
        fact = (fact or "").strip()
        if not topic or not fact:
            return None
        if status not in STATUSES:
            status = "draft"
        scope = (scope or "global").strip() or "global"
        if embedding is None and self._embed_fn:
            embedding = self._embed(fact)
        blob = _pack(embedding)
        now = time.time()
        try:
            if not self._prepare():
                return None
            con = self._connect()
            try:
                cur = con.cursor()
                if supersedes_id is None and replace:
                    supersedes_id = self._latest_active_id(cur, topic, scope)
                if self.backend == "postgres":
                    cur.execute(
                        """
                        INSERT INTO memory
                          (topic,fact,kind,scope,source,agent,session_id,created_at,
                           updated_at,valid,status,confidence,supersedes_id,embedding,
                           hits,last_used_at)
                        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,TRUE,%s,%s,%s,%s,0,NULL)
                        RETURNING id
                        """,
                        (
                            topic, fact, kind, scope, source, agent, session_id,
                            now, now, status, float(confidence), supersedes_id, blob,
                        ),
                    )
                    nid = cur.fetchone()[0]
                else:
                    cur.execute(
                        """
                        INSERT INTO memory
                          (topic,fact,kind,scope,source,agent,session_id,created_at,
                           updated_at,valid,status,confidence,supersedes_id,embedding,
                           hits,last_used_at)
                        VALUES (?,?,?,?,?,?,?,?,?,1,?,?,?,?,0,NULL)
                        """,
                        (
                            topic, fact, kind, scope, source, agent, session_id,
                            now, now, status, float(confidence), supersedes_id, blob,
                        ),
                    )
                    nid = cur.lastrowid
                if supersedes_id:
                    p = self._ph
                    cur.execute(
                        f"UPDATE memory SET valid={p},status={p},updated_at={p} WHERE id={p}",
                        (False, "superseded", now, int(supersedes_id)),
                    )
                    self._insert_link(cur, int(nid), int(supersedes_id), "supersedes", now)
                con.commit()
                return int(nid)
            finally:
                con.close()
        except Exception as e:
            _log("write failed:", e)
            return None

    def _latest_active_id(self, cur, topic, scope):
        cur.execute(
            "SELECT id FROM memory WHERE topic=%s AND scope=%s AND valid=%s "
            "ORDER BY id DESC LIMIT 1" % (self._ph, self._ph, self._ph),
            (topic, scope, True),
        )
        row = cur.fetchone()
        return int(row[0]) if row else None

    def _insert_link(self, cur, from_id, to_id, rel, now=None):
        if self.backend == "postgres":
            cur.execute(
                "INSERT INTO memory_links(from_id,to_id,rel,created_at) VALUES (%s,%s,%s,%s) "
                "ON CONFLICT DO NOTHING",
                (from_id, to_id, rel, now or time.time()),
            )
        else:
            cur.execute(
                "INSERT OR IGNORE INTO memory_links(from_id,to_id,rel,created_at) "
                "VALUES (?,?,?,?)",
                (from_id, to_id, rel, now or time.time()),
            )

    def link(self, from_id, to_id, rel="related"):
        try:
            if not self._prepare():
                return False
            con = self._connect()
            try:
                self._insert_link(con.cursor(), int(from_id), int(to_id), rel)
                con.commit()
                return True
            finally:
                con.close()
        except Exception as e:
            _log("link failed:", e)
            return False

    # ----------------------------------------------------------------- search
    def search(self, query, k=5, scope="global", include_stale=False):
        q = (query or "").strip()
        if not q:
            return []
        k = max(1, int(k))
        try:
            if not self._prepare():
                return []
            con = self._connect()
            try:
                lex = self._lexical(con, q, k * 4, scope, include_stale)
                vec = self._vector(con, q, k * 4, scope, include_stale)
                scores, lr, vr = {}, {}, {}
                for i, rid in enumerate(lex, 1):
                    scores[rid] = scores.get(rid, 0.0) + 1.0 / (RRF_K + i)
                    lr[rid] = i
                for i, rid in enumerate(vec, 1):
                    scores[rid] = scores.get(rid, 0.0) + 1.0 / (RRF_K + i)
                    vr[rid] = i
                if not scores:
                    return []
                order = sorted(scores, key=lambda x: (-scores[x], x))[:k]
                rows = self._rows_by_ids(con, order)
                byid = {int(r["id"]): r for r in rows}
                out = []
                for rid in order:
                    row = byid.get(int(rid))
                    if not row:
                        continue
                    d = dict(row)
                    d["valid"] = bool(d.get("valid"))
                    d["score"] = round(scores[rid], 6)
                    d["lex_rank"] = lr.get(rid)
                    d["vec_rank"] = vr.get(rid)
                    d.pop("embedding", None)
                    out.append(d)
                if out:
                    ids = [int(d["id"]) for d in out]
                    now = time.time()
                    marks = ",".join([self._ph] * len(ids))
                    con.cursor().execute(
                        "UPDATE memory SET hits=hits+1,last_used_at=%s WHERE id IN (%s)"
                        % (self._ph, marks),
                        [now, *ids],
                    )
                    con.commit()
                return out
            finally:
                con.close()
        except Exception as e:
            _log("search failed:", e)
            return []

    def _lexical(self, con, query, limit, scope, include_stale):
        terms = _terms(query)
        if not terms:
            return []
        scope_sql, sp = self._scope_sql("m", scope)
        stale = self._status_sql(include_stale, "m")
        try:
            cur = con.cursor()
            if self.backend == "sqlite":
                match = " OR ".join('"%s"' % t.replace('"', '""') for t in terms)
                sql = (
                    "SELECT m.id AS id, bm25(memory_fts) AS r "
                    "FROM memory_fts JOIN memory m ON m.id=memory_fts.rowid "
                    "WHERE memory_fts MATCH %s AND m.valid=1%s%s "
                    "ORDER BY r ASC LIMIT %s"
                    % (self._ph, stale, scope_sql, self._ph)
                )
                cur.execute(sql, [match, *sp, limit])
                rows = cur.fetchall()
            else:
                p = self._ph
                sql = (
                    f"SELECT id, ts_rank(content_tsv, plainto_tsquery('simple', {p})) AS r "
                    f"FROM memory m "
                    f"WHERE content_tsv @@ plainto_tsquery('simple', {p}) "
                    f"AND m.valid=TRUE{stale}{scope_sql} ORDER BY r DESC LIMIT {p}"
                )
                cur.execute(sql, [query, query, *sp, limit])
                rows = cur.fetchall()
            ids = [int(r[0]) for r in rows]
            if ids:
                return ids
        except Exception as e:
            _log("fts failed, LIKE fallback:", e)
        return self._like(con, terms, limit, scope, include_stale)

    def _like(self, con, terms, limit, scope, include_stale):
        scope_sql, sp = self._scope_sql("m", scope)
        stale = self._status_sql(include_stale, "m")
        col = "lower(coalesce(topic,'') || ' ' || coalesce(fact,''))"
        conds = " OR ".join(["%s LIKE %s ESCAPE '\\'" % (col, self._ph)] * len(terms))
        sql = (
            "SELECT m.id FROM memory m WHERE m.valid=%s%s%s AND (%s) "
            "ORDER BY m.id DESC LIMIT %s"
            % (self._valid_true, stale, scope_sql, conds, self._ph)
        )
        params = [_like_term(t) for t in terms] + sp + [limit]
        cur = con.cursor()
        cur.execute(sql, params)
        return [int(r[0]) for r in cur.fetchall()]

    def _vector(self, con, query, limit, scope, include_stale):
        qvec = self._embed(query)
        if not qvec:
            return []
        scan = int(os.environ.get("GAMA_BRAIN_VECTOR_SCAN", "500"))
        scope_sql, sp = self._scope_sql("m", scope)
        stale = self._status_sql(include_stale, "m")
        sql = (
            "SELECT id, embedding FROM memory m WHERE m.valid=%s "
            "AND embedding IS NOT NULL%s%s LIMIT %s"
            % (self._valid_true, stale, scope_sql, self._ph)
        )
        cur = con.cursor()
        cur.execute(sql, [*sp, scan])
        scored = []
        for rid, blob in cur.fetchall():
            vec = _unpack(blob)
            if not vec:
                continue
            c = _cos(qvec, vec)
            if c > 0:
                scored.append((c, int(rid)))
        scored.sort(key=lambda x: (-x[0], x[1]))
        return [rid for _, rid in scored[:limit]]

    def _rows_by_ids(self, con, ids):
        if not ids:
            return []
        marks = ",".join([self._ph] * len(ids))
        cols = (
            "id,topic,fact,kind,scope,source,agent,session_id,created_at,updated_at,"
            "valid,status,confidence,supersedes_id,hits,last_used_at,withdrawn_at,"
            "withdraw_reason"
        )
        sql = "SELECT %s FROM memory WHERE id IN (%s)" % (cols, marks)
        if self.backend == "postgres":
            from psycopg2.extras import RealDictCursor

            cur = con.cursor(cursor_factory=RealDictCursor)
        else:
            cur = con.cursor()
        cur.execute(sql, ids)
        return [dict(r) for r in cur.fetchall()]

    def get(self, id):
        try:
            if not self._prepare():
                return None
            con = self._connect()
            try:
                rows = self._rows_by_ids(con, [int(id)])
                if not rows:
                    return None
                d = rows[0]
                d["valid"] = bool(d.get("valid"))
                return d
            finally:
                con.close()
        except Exception:
            return None

    # ---------------------------------------------------------------- history
    def history(self, topic, scope=None):
        topic = (topic or "").strip()
        if not topic:
            return []
        try:
            if not self._prepare():
                return []
            con = self._connect()
            try:
                cols = (
                    "id,topic,fact,kind,scope,source,agent,session_id,created_at,"
                    "updated_at,valid,status,confidence,supersedes_id,hits,"
                    "last_used_at,withdrawn_at,withdraw_reason"
                )
                sql = "SELECT %s FROM memory WHERE topic=%s" % (cols, self._ph)
                params = [topic]
                if scope:
                    sql += " AND scope=%s" % self._ph
                    params.append(scope)
                sql += " ORDER BY created_at ASC, id ASC"
                if self.backend == "postgres":
                    from psycopg2.extras import RealDictCursor

                    cur = con.cursor(cursor_factory=RealDictCursor)
                else:
                    cur = con.cursor()
                cur.execute(sql, params)
                out = []
                for r in cur.fetchall():
                    d = dict(r)
                    d["valid"] = bool(d.get("valid"))
                    out.append(d)
                return out
            finally:
                con.close()
        except Exception as e:
            _log("history failed:", e)
            return []

    # --------------------------------------------------------------- withdraw
    def withdraw(self, id_or_topic, reason="", scope=None):
        s = str(id_or_topic).strip()
        if not s:
            return 0
        now = time.time()
        try:
            if not self._prepare():
                return 0
            con = self._connect()
            try:
                cur = con.cursor()
                p = self._ph
                if s.isdigit():
                    sql = (f"UPDATE memory SET valid={p},withdrawn_at={p},"
                           f"withdraw_reason={p},updated_at={p} WHERE id={p}")
                    params = [False, now, reason, now, int(s)]
                else:
                    sql = (f"UPDATE memory SET valid={p},withdrawn_at={p},"
                           f"withdraw_reason={p},updated_at={p} "
                           f"WHERE topic={p} AND valid={p}")
                    params = [False, now, reason, now, s, True]
                    if scope:
                        sql += " AND scope=%s" % p
                        params.append(scope)
                cur.execute(sql, params)
                n = cur.rowcount or 0
                con.commit()
                return int(n)
            finally:
                con.close()
        except Exception as e:
            _log("withdraw failed:", e)
            return 0

    # ------------------------------------------------------------------- flag
    def flag(self, id_or_topic, status, scope=None):
        if status not in STATUSES or status == "superseded":
            return 0
        s = str(id_or_topic).strip()
        if not s:
            return 0
        now = time.time()
        try:
            if not self._prepare():
                return 0
            con = self._connect()
            try:
                cur = con.cursor()
                p = self._ph
                if s.isdigit():
                    sql = f"UPDATE memory SET status={p},updated_at={p} WHERE id={p}"
                    params = [status, now, int(s)]
                else:
                    sql = (f"UPDATE memory SET status={p},updated_at={p} "
                           f"WHERE topic={p} AND valid={p}")
                    params = [status, now, s, True]
                    if scope:
                        sql += " AND scope=%s" % p
                        params.append(scope)
                cur.execute(sql, params)
                n = cur.rowcount or 0
                con.commit()
                return int(n)
            finally:
                con.close()
        except Exception as e:
            _log("flag failed:", e)
            return 0

    # ------------------------------------------------------------------ stats
    def stats(self):
        empty = {
            "total": 0,
            "valid": 0,
            "invalid": 0,
            "by_status": {},
            "by_agent": {},
            "by_topic": {},
            "sessions": 0,
            "links": 0,
            "backend": self.backend,
        }
        try:
            if not self._prepare():
                empty["error"] = self._init_error
                return empty
            con = self._connect()
            try:
                cur = con.cursor()
                valid_case = (
                    "CASE WHEN valid=1 THEN 1 ELSE 0 END"
                    if self.backend == "sqlite"
                    else "CASE WHEN valid THEN 1 ELSE 0 END"
                )
                cur.execute(
                    "SELECT count(*), coalesce(sum(%s),0) FROM memory" % valid_case
                )
                total, valid = cur.fetchone()
                total, valid = int(total or 0), int(valid or 0)
                cur.execute("SELECT status, count(*) FROM memory GROUP BY status")
                by_status = {r[0] or "unknown": int(r[1]) for r in cur.fetchall()}
                cur.execute(
                    "SELECT agent, count(*) FROM memory GROUP BY agent ORDER BY 2 DESC"
                )
                by_agent = {(r[0] or "unknown"): int(r[1]) for r in cur.fetchall()}
                cur.execute(
                    "SELECT topic, count(*) FROM memory GROUP BY topic "
                    "ORDER BY 2 DESC LIMIT 50"
                )
                by_topic = {r[0]: int(r[1]) for r in cur.fetchall()}
                cur.execute(
                    "SELECT count(DISTINCT session_id) FROM memory "
                    "WHERE session_id IS NOT NULL"
                )
                sessions = int(cur.fetchone()[0] or 0)
                cur.execute("SELECT count(*) FROM memory_links")
                links = int(cur.fetchone()[0] or 0)
                return {
                    "total": total,
                    "valid": valid,
                    "invalid": total - valid,
                    "by_status": by_status,
                    "by_agent": by_agent,
                    "by_topic": by_topic,
                    "sessions": sessions,
                    "links": links,
                    "backend": self.backend,
                }
            finally:
                con.close()
        except Exception as e:
            _log("stats failed:", e)
            empty["error"] = str(e)
            return empty

    def links(self, id=None, limit=500):
        try:
            if not self._prepare():
                return []
            con = self._connect()
            try:
                cur = con.cursor()
                if id is None:
                    cur.execute(
                        "SELECT from_id,to_id,rel,created_at FROM memory_links "
                        "ORDER BY created_at DESC LIMIT %s" % self._ph,
                        [int(limit)],
                    )
                else:
                    i = int(id)
                    cur.execute(
                        "SELECT from_id,to_id,rel,created_at FROM memory_links "
                        "WHERE from_id=%s OR to_id=%s ORDER BY created_at DESC"
                        % (self._ph, self._ph),
                        [i, i],
                    )
                return [dict(r) for r in cur.fetchall()]
            finally:
                con.close()
        except Exception as e:
            _log("links failed:", e)
            return []

    def close(self):
        self._closed = True
