#!/usr/bin/env python3
"""Episode memory for GAMA harness sessions (SQLite + FTS5, stdlib only).

Stores per-session conversation turns (``sid``, ``role``, ``text``, tags, meta)
and offers keyword search, recent turns, retention pruning and stats. FTS5 is
used when available; on builds without FTS5 the module silently falls back to
``LIKE`` search. Set ``GAMA_EPISODES_FTS=0`` to force the LIKE path.

Database path defaults to ``/opt/gama-harness/episodes.db`` and can be
overridden with ``GAMA_EPISODES_DB``. WAL journaling is enabled and a single
connection per path is shared behind a re-entrant lock, so calls from multiple
threads are safe.
"""
from __future__ import annotations

import argparse
import contextlib
import json
import os
import re
import sqlite3
import sys
import threading
import time

DB_PATH = "/opt/gama-harness/episodes.db"

MAX_SID = 128
MAX_ROLE = 32
MAX_TEXT = 1_000_000
MAX_TAGS = 64
MAX_TAGS_TEXT = 500
MAX_META = 8_000
MAX_QUERY = 512
TEXT_CAP = 500
LIMIT_DEFAULT = 5
LIMIT_MAX = 1_000
RECENT_DEFAULT = 20
LIKE_SCAN_MAX = 500

WORD_RE = re.compile(r"\w+", re.UNICODE)
_LOCK = threading.RLock()
_CONNS: dict[str, sqlite3.Connection] = {}

_SCHEMA = """
CREATE TABLE IF NOT EXISTS episodes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    sid TEXT NOT NULL,
    role TEXT NOT NULL,
    text TEXT NOT NULL,
    tags TEXT NOT NULL DEFAULT '',
    meta TEXT NOT NULL DEFAULT '',
    ts REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_episodes_sid_ts ON episodes(sid, ts);
CREATE INDEX IF NOT EXISTS idx_episodes_ts ON episodes(ts);
"""

_FTS_SCHEMA = """
CREATE VIRTUAL TABLE IF NOT EXISTS episodes_fts USING fts5(
    text, tags, content='episodes', content_rowid='id'
);
CREATE TRIGGER IF NOT EXISTS episodes_ai AFTER INSERT ON episodes BEGIN
    INSERT INTO episodes_fts(rowid, text, tags)
    VALUES (new.id, new.text, new.tags);
END;
CREATE TRIGGER IF NOT EXISTS episodes_ad AFTER DELETE ON episodes BEGIN
    INSERT INTO episodes_fts(episodes_fts, rowid, text, tags)
    VALUES ('delete', old.id, old.text, old.tags);
END;
CREATE TRIGGER IF NOT EXISTS episodes_au AFTER UPDATE ON episodes BEGIN
    INSERT INTO episodes_fts(episodes_fts, rowid, text, tags)
    VALUES ('delete', old.id, old.text, old.tags);
    INSERT INTO episodes_fts(rowid, text, tags)
    VALUES (new.id, new.text, new.tags);
END;
"""


class EpisodesError(Exception):
    """Invalid input for the episode store."""


def db_path() -> str:
    """Return the database path, honouring ``GAMA_EPISODES_DB`` at call time."""
    return os.environ.get("GAMA_EPISODES_DB") or DB_PATH


def _fts_wanted() -> bool:
    return os.environ.get("GAMA_EPISODES_FTS", "1").lower() not in (
        "0", "false", "no", "off",
    )


def _connect(path: str) -> sqlite3.Connection:
    parent = os.path.dirname(os.path.abspath(path))
    if parent:
        os.makedirs(parent, exist_ok=True)
    conn = sqlite3.connect(path, timeout=30, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.execute("PRAGMA busy_timeout=5000")
    conn.executescript(_SCHEMA)
    if _fts_wanted():
        with contextlib.suppress(sqlite3.OperationalError):
            conn.executescript(_FTS_SCHEMA)
    conn.commit()
    return conn


def get_conn(path: str | None = None) -> sqlite3.Connection:
    """Return a shared connection for ``path`` (cached, thread-safe)."""
    target = path or db_path()
    with _LOCK:
        conn = _CONNS.get(target)
        if conn is None:
            conn = _connect(target)
            _CONNS[target] = conn
        return conn


def close_all() -> None:
    """Close every cached connection (used by tests and shutdown)."""
    with _LOCK:
        for conn in _CONNS.values():
            with contextlib.suppress(sqlite3.Error):
                conn.close()
        _CONNS.clear()


def _has_fts(conn: sqlite3.Connection) -> bool:
    row = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='episodes_fts'"
    ).fetchone()
    return row is not None


def _clean_sid(sid: object) -> str:
    if not isinstance(sid, str) or not sid.strip():
        raise EpisodesError("sid must be a non-empty string")
    sid = sid.strip()
    if len(sid) > MAX_SID:
        raise EpisodesError(f"sid too long (max {MAX_SID})")
    return sid


def _clean_role(role: object) -> str:
    if not isinstance(role, str) or not role.strip():
        raise EpisodesError("role must be a non-empty string")
    role = role.strip().lower()
    if len(role) > MAX_ROLE:
        raise EpisodesError(f"role too long (max {MAX_ROLE})")
    return role


def _clean_tags(tags: object) -> str:
    if tags is None:
        return ""
    if isinstance(tags, str):
        items = [t.strip() for t in re.split(r"[,\s]+", tags) if t.strip()]
    elif isinstance(tags, (list, tuple, set)):
        items = [str(t).strip() for t in tags if str(t).strip()]
    else:
        raise EpisodesError("tags must be a string or a list")
    items = [t[:MAX_TAGS] for t in items]
    return " ".join(items)[:MAX_TAGS_TEXT]


def _clean_meta(meta: object) -> str:
    if meta is None:
        return ""
    if isinstance(meta, str):
        out = meta
    elif isinstance(meta, (dict, list)):
        out = json.dumps(meta, ensure_ascii=False, sort_keys=True)
    else:
        out = str(meta)
    return out[:MAX_META]


def _cap(text: str) -> str:
    return text if len(text) <= TEXT_CAP else text[:TEXT_CAP]


def _clamp_k(k: object, default: int) -> int:
    try:
        k = int(k)
    except (TypeError, ValueError):
        k = default
    return max(1, min(k, LIMIT_MAX))


def add(sid: str, role: str, text: str, tags=None, meta=None,
        ts: float | None = None) -> dict:
    """Append one episode turn and return ``{"ok": true, "id": N}``."""
    sid = _clean_sid(sid)
    role = _clean_role(role)
    if not isinstance(text, str) or not text.strip():
        raise EpisodesError("text must be a non-empty string")
    if len(text) > MAX_TEXT:
        raise EpisodesError(f"text too long (max {MAX_TEXT})")
    when = time.time() if ts is None else float(ts)
    tags_text = _clean_tags(tags)
    meta_text = _clean_meta(meta)
    conn = get_conn()
    with _LOCK:
        cur = conn.execute(
            "INSERT INTO episodes(sid, role, text, tags, meta, ts) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (sid, role, text, tags_text, meta_text, when),
        )
        conn.commit()
        return {"ok": True, "id": int(cur.lastrowid), "fts": _has_fts(conn)}


def _tokens(q: object) -> list[str]:
    if not isinstance(q, str) or not q.strip():
        return []
    return WORD_RE.findall(q[:MAX_QUERY].lower())


def _like_pattern(token: str) -> str:
    escaped = token.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def _row(row: sqlite3.Row, score: float) -> dict:
    return {
        "id": int(row["id"]),
        "sid": row["sid"],
        "role": row["role"],
        "text": _cap(row["text"]),
        "ts": float(row["ts"]),
        "score": score,
    }


def search(q: str, k: int = LIMIT_DEFAULT, sid: str | None = None) -> list[dict]:
    """Keyword search over episodes; newest/highest-ranked first."""
    tokens = _tokens(q)
    if not tokens:
        return []
    limit = _clamp_k(k, LIMIT_DEFAULT)
    sid_f = _clean_sid(sid) if sid is not None else None
    conn = get_conn()
    with _LOCK:
        if _has_fts(conn):
            match = " ".join('"' + t.replace('"', '""') + '"' for t in tokens)
            sql = (
                "SELECT e.id, e.sid, e.role, e.text, e.ts, bm25(episodes_fts) AS rank "
                "FROM episodes_fts JOIN episodes e ON e.id = episodes_fts.rowid "
                "WHERE episodes_fts MATCH ?"
            )
            params: list[object] = [match]
            if sid_f is not None:
                sql += " AND e.sid = ?"
                params.append(sid_f)
            sql += " ORDER BY rank ASC, e.ts DESC LIMIT ?"
            params.append(limit)
            rows = conn.execute(sql, params).fetchall()
            return [_row(r, -float(r["rank"])) for r in rows]

        clauses = []
        params = []
        for tok in tokens:
            clauses.append(
                "(lower(e.text) LIKE ? ESCAPE '\\' OR lower(e.tags) LIKE ? ESCAPE '\\')"
            )
            pat = _like_pattern(tok)
            params.extend([pat, pat])
        sql = "SELECT e.id, e.sid, e.role, e.text, e.tags, e.ts FROM episodes e WHERE "
        sql += " AND ".join(clauses)
        if sid_f is not None:
            sql += " AND e.sid = ?"
            params.append(sid_f)
        sql += " ORDER BY e.ts DESC LIMIT ?"
        params.append(LIKE_SCAN_MAX)
        rows = conn.execute(sql, params).fetchall()
        scored = []
        for r in rows:
            hay = (r["text"] + " " + r["tags"]).lower()
            score = float(sum(hay.count(t) for t in tokens))
            scored.append((score, r))
        scored.sort(key=lambda item: (item[0], item[1]["ts"]), reverse=True)
        return [_row(r, score) for score, r in scored[:limit]]


def recent(sid: str, k: int = RECENT_DEFAULT) -> list[dict]:
    """Return the last ``k`` turns for a session, newest first."""
    sid = _clean_sid(sid)
    limit = _clamp_k(k, RECENT_DEFAULT)
    conn = get_conn()
    with _LOCK:
        rows = conn.execute(
            "SELECT id, sid, role, text, ts FROM episodes "
            "WHERE sid = ? ORDER BY ts DESC, id DESC LIMIT ?",
            (sid, limit),
        ).fetchall()
        return [
            {
                "id": int(r["id"]),
                "sid": r["sid"],
                "role": r["role"],
                "text": _cap(r["text"]),
                "ts": float(r["ts"]),
            }
            for r in rows
        ]


def prune(keep_days: float = 90) -> dict:
    """Delete episodes older than ``keep_days``; returns the deleted count."""
    try:
        days = float(keep_days)
    except (TypeError, ValueError):
        raise EpisodesError("keep_days must be a number") from None
    if days < 0:
        raise EpisodesError("keep_days must be >= 0")
    cutoff = time.time() - days * 86_400.0
    conn = get_conn()
    with _LOCK:
        cur = conn.execute("DELETE FROM episodes WHERE ts < ?", (cutoff,))
        conn.commit()
        return {"ok": True, "deleted": int(cur.rowcount or 0), "cutoff": cutoff}


def stats() -> dict:
    """Return counters and file info for the episode store."""
    conn = get_conn()
    path = db_path()
    with _LOCK:
        total = int(conn.execute("SELECT COUNT(*) FROM episodes").fetchone()[0])
        sessions = int(
            conn.execute("SELECT COUNT(DISTINCT sid) FROM episodes").fetchone()[0]
        )
        row = conn.execute("SELECT MIN(ts), MAX(ts) FROM episodes").fetchone()
        oldest, newest = (row[0], row[1]) if row else (None, None)
        try:
            size = os.path.getsize(path)
        except OSError:
            size = 0
        return {
            "ok": True,
            "db": path,
            "episodes": total,
            "sessions": sessions,
            "fts": _has_fts(conn),
            "oldest": None if oldest is None else float(oldest),
            "newest": None if newest is None else float(newest),
            "size_bytes": size,
        }


def _print_plain(cmd: str, result) -> None:
    if cmd == "add":
        print(result["id"])
    elif cmd == "search":
        for r in result:
            print(f"{r['score']:.3f}\t{r['sid']}\t{r['role']}\t{r['text']}")
    elif cmd == "recent":
        for r in result:
            print(f"{r['ts']:.3f}\t{r['sid']}\t{r['role']}\t{r['text']}")
    elif cmd == "stats":
        for key in ("db", "episodes", "sessions", "fts",
                    "oldest", "newest", "size_bytes"):
            print(f"{key}\t{result[key]}")
    elif cmd == "prune":
        print(result["deleted"])


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        prog="gama_episodes.py",
        description="Episode memory store (SQLite, FTS5 with LIKE fallback).",
    )
    parser.add_argument("--json", action="store_true", dest="json_top")
    sub = parser.add_subparsers(dest="cmd", required=True)

    def flag(p):
        p.add_argument("--json", action="store_true", dest="json_flag")
        return p

    p = flag(sub.add_parser("add", help="append a turn"))
    p.add_argument("--sid", required=True)
    p.add_argument("--role", required=True)
    p.add_argument("--text", required=True)
    p.add_argument("--tags", default=None, help="comma or space separated")
    p.add_argument("--meta", default=None, help="JSON object or plain string")

    p = flag(sub.add_parser("search", help="keyword search"))
    p.add_argument("q")
    p.add_argument("--k", type=int, default=LIMIT_DEFAULT)
    p.add_argument("--sid", default=None)

    p = flag(sub.add_parser("recent", help="recent turns for a session"))
    p.add_argument("--sid", required=True)
    p.add_argument("--k", type=int, default=RECENT_DEFAULT)

    flag(sub.add_parser("stats", help="store statistics"))

    p = flag(sub.add_parser("prune", help="drop old episodes"))
    p.add_argument("--keep-days", type=float, default=90)

    args = parser.parse_args(argv)
    as_json = bool(getattr(args, "json_top", False)
                   or getattr(args, "json_flag", False))

    try:
        if args.cmd == "add":
            result = add(args.sid, args.role, args.text,
                         tags=args.tags, meta=args.meta)
        elif args.cmd == "search":
            result = search(args.q, k=args.k, sid=args.sid)
        elif args.cmd == "recent":
            result = recent(args.sid, k=args.k)
        elif args.cmd == "stats":
            result = stats()
        else:
            result = prune(keep_days=args.keep_days)
    except EpisodesError as exc:
        if as_json:
            print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))
        else:
            print(f"error: {exc}", file=sys.stderr)
        return 2

    if as_json:
        print(json.dumps(result, ensure_ascii=False))
    else:
        _print_plain(args.cmd, result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
