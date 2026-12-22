#!/usr/bin/env python3
"""Import GAMA shared-memory markdown facts into the memory ledger.

The bridge walks a memory tree (default ``~/.agents/memory``) read-only,
parses a conservative subset of markdown bullet lines and writes episodes and
claims to a target ``gama_memory_ledger`` database. The source tree is never
modified; the target database is the only write location.

Idempotency: a deterministic episode id is derived from the source path and the
source file SHA-256, and a ``bridge_sources`` bookkeeping table records the
(SHA-256, status, counts) tuple per file. Re-running on unchanged input adds no
episodes and no claims.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import pathlib
import re
import sqlite3
import sys
import time

import gama_memory_ledger as ledger

BRIDGE_VERSION = "memory_bridge_v1"
EXTRACTOR = "memory_bridge"
EXTRACTOR_VERSION = "1"
PREDICATE = "states"
DEFAULT_TENANT = "default"
DEFAULT_CONFIDENCE = 0.9

DEFAULT_SOURCE = str(pathlib.Path.home() / ".agents" / "memory")
DEFAULT_DB = (
    os.environ.get("GAMA_MEMORY_BRIDGE_DB")
    or os.environ.get("GAMA_MEMORY_DB")
    or "/opt/gama-harness/_memory_bridge.db"
)

MAX_FILE_BYTES = 2_000_000
MAX_CLAIM_CHARS = ledger.MAX_SPO
MAX_CLAIMS_PER_FILE = 2_000
MAX_EPISODE_RAW = ledger.MAX_RAW - 1
MAX_URI = ledger.MAX_URI
MAX_TOPIC = ledger.MAX_SPO
HASH_CHUNK = 1_048_576

BULLET_RE = re.compile(r"^(\s*)[-*+]\s+(.*)$")
TASK_RE = re.compile(r"^\[[ xX]\]\s+")
PRIVATE_KEY_RE = re.compile(
    r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----", re.IGNORECASE
)

# High-precision secret detectors. They target credentials, not words such as
# "token" or "private key" used in prose.
SECRET_PATTERNS = (
    re.compile(r"\bsk-[A-Za-z0-9]{16,}\b"),
    re.compile(r"\boc_sk_[A-Za-z0-9]{8,}\b"),
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b"),
    re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b"),
    re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"\bAIza[0-9A-Za-z_\-]{35}\b"),
    re.compile(
        r"\beyJ[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}"
        r"\.[A-Za-z0-9_\-]{8,}\b"
    ),
    re.compile(
        r"(?i)\b(?:api[_-]?key|secret|token|password|passwd|pwd)"
        r"\s*[:=]\s*\S+"
    ),
    re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._\-]{16,}\b"),
)

BRIDGE_SCHEMA = """
CREATE TABLE IF NOT EXISTS bridge_sources (
    source_path TEXT PRIMARY KEY,
    source_sha256 TEXT NOT NULL,
    episode_id TEXT,
    status TEXT NOT NULL,
    claims INTEGER NOT NULL DEFAULT 0,
    skipped INTEGER NOT NULL DEFAULT 0,
    topic TEXT,
    kind TEXT,
    imported_at REAL NOT NULL,
    meta TEXT
);
CREATE INDEX IF NOT EXISTS bridge_sources_sha ON bridge_sources(source_sha256);
CREATE INDEX IF NOT EXISTS bridge_sources_status ON bridge_sources(status);
"""


class BridgeError(Exception):
    """Base error for the memory bridge."""


def _print(obj):
    print(json.dumps(obj, ensure_ascii=False, indent=2, default=str))


def _sha256_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while True:
            chunk = handle.read(HASH_CHUNK)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def _looks_secret(text):
    return any(pattern.search(text) for pattern in SECRET_PATTERNS)


def _kind(rel_path):
    first = rel_path.split("/", 1)[0]
    if first in ("gama", "transakcije"):
        return first
    return "other"


def _episode_id(rel_path, sha):
    payload = f"{rel_path}\0{sha}".encode()
    return "mem-" + hashlib.sha256(payload).hexdigest()[:32]


def _parse_markdown(text, topic):
    """Return accepted claims, per-file counters and the accepted raw text."""
    claims = []
    stats = {
        "bullets": 0,
        "secret": 0,
        "too_long": 0,
        "task": 0,
        "capped": 0,
        "empty": 0,
    }
    raw_parts = []
    raw_len = 0
    for lineno, line in enumerate(text.splitlines(), 1):
        match = BULLET_RE.match(line)
        if match is None:
            continue
        stats["bullets"] += 1
        body = match.group(2)
        leading = len(body) - len(body.lstrip())
        claim_text = body.strip()
        if not claim_text:
            stats["empty"] += 1
            continue
        if TASK_RE.match(claim_text):
            stats["task"] += 1
            continue
        if _looks_secret(claim_text):
            stats["secret"] += 1
            continue
        if len(claim_text) > MAX_CLAIM_CHARS:
            stats["too_long"] += 1
            continue
        if len(claims) >= MAX_CLAIMS_PER_FILE:
            stats["capped"] += 1
            continue
        if raw_len + len(claim_text) + 1 > MAX_EPISODE_RAW:
            stats["capped"] += 1
            continue
        start = match.start(2) + leading
        end = start + len(claim_text)
        claims.append(
            {
                "subject": topic,
                "predicate": PREDICATE,
                "object": claim_text,
                "span": f"line:{lineno} chars:{start}-{end}",
            }
        )
        raw_parts.append(claim_text)
        raw_len += len(claim_text) + 1
    return {"claims": claims, "stats": stats, "raw": "\n".join(raw_parts)}


def _iter_files(root):
    root_real = root.resolve()
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        dirnames[:] = sorted(
            name
            for name in dirnames
            if not (pathlib.Path(dirpath) / name).is_symlink()
        )
        for name in sorted(filenames):
            path = pathlib.Path(dirpath) / name
            if path.suffix.lower() != ".md":
                continue
            if path.is_symlink():
                continue
            try:
                path.resolve().relative_to(root_real)
            except ValueError:
                continue
            yield path


def _guard_db_outside_source(source, db):
    src = pathlib.Path(source).resolve()
    target = pathlib.Path(db).resolve()
    try:
        target.relative_to(src)
    except ValueError:
        return
    raise BridgeError(
        "refusing to write the bridge DB inside the read-only source tree"
    )


def _open_write_bridge(db):
    path = pathlib.Path(db)
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(path), timeout=30)
    con.isolation_level = None
    con.executescript(BRIDGE_SCHEMA)
    return con


def _open_read_bridge(db):
    path = pathlib.Path(db)
    if not path.exists():
        return None
    try:
        con = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=5)
        con.row_factory = sqlite3.Row
        return con
    except sqlite3.Error:
        return None


def _lookup_existing(con, rel_path, sha, episode_id):
    if con is None:
        return False
    try:
        row = con.execute(
            "SELECT source_sha256 FROM bridge_sources WHERE source_path=?",
            (rel_path,),
        ).fetchone()
    except sqlite3.Error:
        row = None
    if row is not None:
        return row[0] == sha
    try:
        row = con.execute(
            "SELECT 1 FROM episodes WHERE id=?", (episode_id,)
        ).fetchone()
    except sqlite3.Error:
        return False
    return row is not None


def _record_source(con, rel_path, sha, episode_id, status, claims, skipped,
                   topic, kind, meta):
    if con is None:
        return
    con.execute(
        """INSERT INTO bridge_sources(
               source_path, source_sha256, episode_id, status, claims,
               skipped, topic, kind, imported_at, meta)
           VALUES(?,?,?,?,?,?,?,?,?,?)
           ON CONFLICT(source_path) DO UPDATE SET
               source_sha256=excluded.source_sha256,
               episode_id=excluded.episode_id,
               status=excluded.status,
               claims=excluded.claims,
               skipped=excluded.skipped,
               topic=excluded.topic,
               kind=excluded.kind,
               imported_at=excluded.imported_at,
               meta=excluded.meta""",
        (
            rel_path,
            sha,
            episode_id,
            status,
            claims,
            skipped,
            topic,
            kind,
            time.time(),
            json.dumps(meta, ensure_ascii=False, separators=(",", ":")),
        ),
    )


def _episode_meta(rel_path, sha, topic, kind, size, parsed):
    stats = parsed["stats"]
    return {
        "bridge": BRIDGE_VERSION,
        "source_path": rel_path,
        "source_sha256": sha,
        "topic": topic,
        "kind": kind,
        "bytes": size,
        "bullets": stats["bullets"],
        "claims": len(parsed["claims"]),
        "skipped": {key: value for key, value in stats.items()
                    if key != "bullets"},
    }


def _import_file(path, root, tenant, dry_run, con, summary):
    rel_path = path.relative_to(root).as_posix()
    topic = path.stem
    kind = _kind(rel_path)
    summary["files_seen"] += 1

    try:
        stat = path.stat()
    except OSError:
        summary["files_skipped_error"] += 1
        _record_source(con, rel_path, "", None, "skipped_error", 0, 0,
                       topic, kind, {"bridge": BRIDGE_VERSION,
                                     "reason": "stat_failed"})
        return

    if stat.st_size > MAX_FILE_BYTES:
        sha = _sha256_file(path)
        summary["files_skipped_large"] += 1
        _record_source(con, rel_path, sha, None, "skipped_large", 0, 0,
                       topic, kind, {"bridge": BRIDGE_VERSION,
                                     "reason": "file_too_large",
                                     "bytes": stat.st_size})
        return

    try:
        data = path.read_bytes()
    except OSError:
        summary["files_skipped_error"] += 1
        _record_source(con, rel_path, "", None, "skipped_error", 0, 0,
                       topic, kind, {"bridge": BRIDGE_VERSION,
                                     "reason": "read_failed"})
        return

    sha = hashlib.sha256(data).hexdigest()
    size = len(data)
    episode_id = _episode_id(rel_path, sha)
    if _lookup_existing(con, rel_path, sha, episode_id):
        summary["files_duplicate"] += 1
        return

    if len(topic) > MAX_TOPIC:
        summary["files_skipped_error"] += 1
        _record_source(con, rel_path, sha, None, "skipped_error", 0, 0,
                       topic[:MAX_TOPIC], kind,
                       {"bridge": BRIDGE_VERSION,
                        "reason": "topic_too_long", "sha256": sha})
        return

    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        text = data.decode("utf-8", errors="replace")

    if PRIVATE_KEY_RE.search(text):
        summary["files_skipped_secret"] += 1
        _record_source(con, rel_path, sha, None, "skipped_secret", 0, 0,
                       topic, kind,
                       {"bridge": BRIDGE_VERSION,
                        "reason": "private_key_block",
                        "sha256": sha, "bytes": size})
        return

    parsed = _parse_markdown(text, topic)
    stats = parsed["stats"]
    claims = parsed["claims"]
    skipped = (
        stats["secret"]
        + stats["too_long"]
        + stats["task"]
        + stats["capped"]
    )
    summary["claims_skipped_secret"] += stats["secret"]
    summary["claims_skipped_too_long"] += stats["too_long"]
    summary["claims_skipped_task"] += stats["task"]
    summary["claims_skipped_cap"] += stats["capped"]

    if not claims:
        summary["files_empty"] += 1
        _record_source(con, rel_path, sha, None, "empty", 0, skipped,
                       topic, kind, {"bridge": BRIDGE_VERSION,
                                     "reason": "no_claims",
                                     "sha256": sha, "bytes": size,
                                     "bullets": stats["bullets"]})
        return

    meta = _episode_meta(rel_path, sha, topic, kind, size, parsed)

    if dry_run:
        summary["files_imported"] += 1
        summary["episodes_added"] += 1
        summary["claims_added"] += len(claims)
        return

    uri = "memory:" + rel_path
    if len(uri) > MAX_URI:
        uri = "memory:sha256:" + sha
    try:
        ledger.add_episode(
            parsed["raw"],
            uri=uri,
            actor=EXTRACTOR,
            ts=stat.st_mtime,
            tenant=tenant,
            meta=meta,
            episode_id=episode_id,
        )
        summary["episodes_added"] += 1
    except ledger.ValidationError as exc:
        if "already exists" not in str(exc):
            raise

    added = 0
    duplicates = 0
    for claim in claims:
        out = ledger.add_claim(
            claim["subject"],
            claim["predicate"],
            claim["object"],
            episode_id=episode_id,
            span=claim["span"],
            confidence=DEFAULT_CONFIDENCE,
            extractor=EXTRACTOR,
            extractor_version=EXTRACTOR_VERSION,
            tenant=tenant,
            acl="memory",
            actor=EXTRACTOR,
        )
        if out.get("duplicate"):
            duplicates += 1
        else:
            added += 1

    summary["claims_added"] += added
    summary["claims_duplicate"] += duplicates
    summary["files_imported"] += 1
    _record_source(con, rel_path, sha, episode_id, "imported", len(claims),
                   skipped, topic, kind, meta)


def _empty_summary(dry_run, source, db, tenant):
    return {
        "ok": True,
        "dry_run": dry_run,
        "source": str(source),
        "db": str(db),
        "tenant": tenant,
        "bridge_version": BRIDGE_VERSION,
        "files_seen": 0,
        "files_imported": 0,
        "files_duplicate": 0,
        "files_empty": 0,
        "files_skipped_secret": 0,
        "files_skipped_large": 0,
        "files_skipped_error": 0,
        "episodes_added": 0,
        "claims_added": 0,
        "claims_duplicate": 0,
        "claims_skipped_secret": 0,
        "claims_skipped_too_long": 0,
        "claims_skipped_task": 0,
        "claims_skipped_cap": 0,
        "elapsed_ms": 0.0,
    }


def import_source(source=DEFAULT_SOURCE, db=DEFAULT_DB, *, dry_run=False,
                  tenant=DEFAULT_TENANT):
    """Import a markdown memory tree into the target ledger DB.

    In dry-run mode nothing is written and the DB is not created. The
    ``files_imported``/``episodes_added``/``claims_added`` counters then hold
    the number of items that would be written.
    """
    started = time.time()
    root = pathlib.Path(source).expanduser().resolve()
    db_path = pathlib.Path(db).expanduser().resolve()
    _guard_db_outside_source(root, db_path)
    if not root.is_dir():
        raise BridgeError(f"source is not a directory: {root}")

    summary = _empty_summary(dry_run, root, db_path, tenant)
    con = _open_read_bridge(db_path) if dry_run else _open_write_bridge(db_path)
    if not dry_run:
        ledger.DB_PATH = str(db_path)
    try:
        for path in _iter_files(root):
            _import_file(path, root, tenant, dry_run, con, summary)
    finally:
        if con is not None:
            con.close()

    summary["elapsed_ms"] = round((time.time() - started) * 1000.0, 3)
    return summary


def _count(con, table, where=None):
    sql = f"SELECT COUNT(*) AS n FROM {table}"
    if where:
        sql += " WHERE " + where
    try:
        row = con.execute(sql).fetchone()
    except sqlite3.OperationalError:
        return 0
    return int(row["n"]) if row is not None else 0


def _rows(con, sql):
    try:
        return con.execute(sql).fetchall()
    except sqlite3.OperationalError:
        return []


def stats(db=DEFAULT_DB):
    """Return bridge/ledger counters for the target DB (read-only queries)."""
    path = pathlib.Path(db).expanduser().resolve()
    out = {
        "ok": True,
        "db": str(path),
        "exists": path.exists(),
        "bridge_version": BRIDGE_VERSION,
        "episodes": 0,
        "claims": 0,
        "claims_active": 0,
        "sources": 0,
        "sources_by_status": {},
        "sources_by_kind": {},
        "claims_by_topic": [],
        "last_imported_at": None,
    }
    if not path.exists():
        return out

    con = sqlite3.connect(str(path), timeout=10)
    con.row_factory = sqlite3.Row
    try:
        out["episodes"] = _count(con, "episodes")
        out["claims"] = _count(con, "claims")
        out["claims_active"] = _count(con, "claims", "status='active'")
        out["sources"] = _count(con, "bridge_sources")
        for row in _rows(
            con,
            "SELECT status, COUNT(*) AS n FROM bridge_sources"
            " GROUP BY status ORDER BY status",
        ):
            out["sources_by_status"][row["status"]] = row["n"]
        for row in _rows(
            con,
            "SELECT kind, COUNT(*) AS n FROM bridge_sources"
            " GROUP BY kind ORDER BY kind",
        ):
            out["sources_by_kind"][row["kind"] or "unknown"] = row["n"]
        out["claims_by_topic"] = [
            {"subject": row["subject"], "claims": row["n"]}
            for row in _rows(
                con,
                "SELECT subject, COUNT(*) AS n FROM claims"
                " GROUP BY subject ORDER BY n DESC, subject LIMIT 20",
            )
        ]
        row = _rows(con, "SELECT MAX(imported_at) AS ts FROM bridge_sources")
        out["last_imported_at"] = row[0]["ts"] if row else None
    finally:
        con.close()
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="gama_memory_bridge.py",
        description="Import GAMA memory markdown into the memory ledger.",
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("import", help="import a markdown memory tree")
    p.add_argument("--source", default=DEFAULT_SOURCE)
    p.add_argument("--db", default=DEFAULT_DB)
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--tenant", default=DEFAULT_TENANT)

    p = sub.add_parser("stats", help="show bridge and ledger counters")
    p.add_argument("--db", default=DEFAULT_DB)

    args = parser.parse_args(argv)
    try:
        if args.cmd == "import":
            result = import_source(
                args.source,
                args.db,
                dry_run=args.dry_run,
                tenant=args.tenant,
            )
        else:
            result = stats(args.db)
        _print(result)
    except (BridgeError, ledger.LedgerError, OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
