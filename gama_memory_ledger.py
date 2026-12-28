#!/usr/bin/env python3
"""Bi-temporal memory ledger for GAMA: episodes, claims, provenance and audit.

The ledger is append-only by construction: there is no delete API and SQLite
triggers abort DELETE on ``episodes``, ``claims`` and ``audit``. Invalidation
closes a claim's valid-time interval; forgetting writes a logical tombstone
while keeping the row for audit. Forgetting is not cryptographic erasure.
"""
from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import math
import os
import pathlib
import re
import sqlite3
import sys
import time
import uuid
from datetime import UTC, datetime

DB_PATH = os.path.expanduser(os.environ.get("GAMA_MEMORY_DB", "~/.gamacode/_memory_ledger.db"))

MAX_RAW = 2_000_000
MAX_META = 64_000
MAX_URI = 2048
MAX_EPISODE_ID = 128
MAX_SPO = 2048
MAX_SPAN = 512
MAX_EXTRACTOR = 128
MAX_EXTRACTOR_VERSION = 64
MAX_TENANT = 128
MAX_ACTOR = 128
MAX_ACL = 1024
MAX_PRINCIPAL = 128
MAX_REASON = 2048
MAX_QUERY = 512
MAX_QUERY_TERMS = 16
SEARCH_LIMIT_DEFAULT = 100
SEARCH_LIMIT_MAX = 1000
EXPORT_MAX_ROWS = 1_000_000

VALID_STATUS = ("active", "invalidated", "forgotten")


class LedgerError(Exception):
    """Base error for the memory ledger."""


class ProvenanceError(LedgerError):
    """Raised when a claim references a missing episode or span."""


class ValidationError(LedgerError):
    """Raised when an input violates a documented limit."""


def _canon(obj) -> str:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False,
                      separators=(",", ":"), default=str)


def _now() -> float:
    return time.time()


def _parse_ts(value):
    if value is None:
        return None
    if isinstance(value, bool):
        raise ValidationError(f"invalid timestamp: {value!r}")
    if isinstance(value, (int, float)):
        out = float(value)
        if not math.isfinite(out):
            raise ValidationError("timestamp must be finite")
        return out
    text = str(value).strip()
    if not text:
        return None
    try:
        out = float(text)
        if math.isfinite(out):
            return out
    except ValueError:
        pass
    raw = text[:-1] + "+00:00" if text.endswith("Z") else text
    try:
        dt = datetime.fromisoformat(raw)
    except ValueError as exc:
        raise ValidationError(f"invalid timestamp: {value!r}") from exc
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.timestamp()


def _text(value, name: str, limit: int) -> str:
    if value is None:
        raise ValidationError(f"{name} is required")
    out = str(value).strip()
    if not out:
        raise ValidationError(f"{name} is required")
    if len(out) > limit:
        raise ValidationError(f"{name} exceeds {limit} characters")
    return out


def _optional(value, name: str, limit: int):
    if value is None:
        return None
    out = str(value).strip()
    if not out:
        return None
    if len(out) > limit:
        raise ValidationError(f"{name} exceeds {limit} characters")
    return out


def _raw(value) -> str:
    if value is None:
        raise ValidationError("raw source is required")
    if isinstance(value, bytes):
        value = value.decode("utf-8")
    out = str(value)
    if not out:
        raise ValidationError("raw source is required")
    if len(out) > MAX_RAW:
        raise ValidationError(f"raw source exceeds {MAX_RAW} characters")
    return out


def _tenant(value) -> str:
    return _text(value if value is not None else "default", "tenant", MAX_TENANT)


def _actor(value) -> str:
    return _text(value if value is not None else "cli", "actor", MAX_ACTOR)


def _confidence(value) -> float:
    try:
        out = float(value)
    except (TypeError, ValueError) as exc:
        raise ValidationError("confidence must be a number") from exc
    if not math.isfinite(out) or out < 0.0 or out > 1.0:
        raise ValidationError("confidence must be between 0 and 1")
    return out


def _escape_like(text: str) -> str:
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _acl_tokens(acl) -> tuple[str, ...]:
    """Parse the stored ACL cell into a tuple of access tokens.

    Accepted forms: a JSON list (``["alice","bob"]``), a comma-separated
    string (``alice,bob``) or a single token (``*``).
    """
    if acl is None:
        return ()
    text = str(acl).strip()
    if not text:
        return ()
    if text.startswith("["):
        try:
            parsed = json.loads(text)
        except (ValueError, TypeError):
            parsed = None
        if isinstance(parsed, list):
            return tuple(str(item).strip() for item in parsed
                         if str(item).strip())
        if isinstance(parsed, str):
            text = parsed
    return tuple(token.strip() for token in text.split(",") if token.strip())


def _acl_allows(acl, principal) -> int:
    """SQLite UDF: 1 when ``principal`` may read a claim with this ACL.

    ``principal=None`` means no ACL enforcement (legacy behaviour). ``*`` grants
    every principal; the legacy token ``tenant`` grants every principal inside
    the tenant (the SQL layer already scopes the tenant).
    """
    if principal is None:
        return 1
    tokens = _acl_tokens(acl)
    if not tokens:
        return 0
    if "*" in tokens or "tenant" in tokens:
        return 1
    return 1 if principal in tokens else 0


REQUIRE_PRINCIPAL_ENV = "GAMA_MEMORY_REQUIRE_PRINCIPAL"
_TRUTHY = ("1", "true", "yes", "on")


def principal_required(override=None) -> bool:
    """Return True when read operations must carry a principal.

    ``override`` (the ``principal_required=`` argument) wins over the
    ``GAMA_MEMORY_REQUIRE_PRINCIPAL`` environment flag. The default is
    fail-open for backward compatibility: when the flag is unset and no
    override is given, reads without a principal are still allowed.
    """
    if override is not None:
        return bool(override)
    raw = os.environ.get(REQUIRE_PRINCIPAL_ENV, "")
    return str(raw).strip().lower() in _TRUTHY


def _require_principal(principal, required, operation):
    """Reject a read that omits ``principal`` while strict mode is enabled."""
    if principal_required(required) and principal is None:
        raise ValidationError(
            f"{operation} requires principal=<name> when "
            f"{REQUIRE_PRINCIPAL_ENV}=1 (strict principal enforcement)",
        )


def _scope_tenant(tenant, all_tenants, operation):
    """Resolve the tenant filter, requiring an explicit operator opt-in.

    ``tenant=<value>`` restricts the operation. ``tenant=None`` is only allowed
    together with ``all_tenants=True`` (operator cross-tenant read); silently
    returning every tenant would be a data-leak hazard.
    """
    if all_tenants:
        if tenant is not None:
            raise ValidationError(
                "tenant and all_tenants are mutually exclusive",
            )
        return None
    if tenant is None:
        raise ValidationError(
            f"{operation} requires tenant=<name>; pass all_tenants=True for an "
            "operator-wide read",
        )
    return _tenant(tenant)


def _mutation_scope(tenant, all_tenants, principal, operation):
    """Resolve the mandatory tenant scope for a mutating operation.

    Mutations always require an explicit ``tenant=<name>`` and never accept an
    operator-wide ``all_tenants`` flag: silently mutating another tenant's claim
    is a cross-tenant integrity hazard, not a convenience.
    """
    if all_tenants:
        raise ValidationError(
            f"{operation} does not support all_tenants; pass tenant=<name>",
        )
    if tenant is None:
        raise ValidationError(f"{operation} requires tenant=<name>")
    tenant = _tenant(tenant)
    principal = _optional(principal, "principal", MAX_PRINCIPAL)
    return tenant, principal


def _forgotten_tombstone(claim):
    """Return the minimal, content-free view of a forgotten claim.

    Subject, predicate, object, span, episode_id and extractor metadata are
    deliberately omitted so that an ``include_forgotten`` read cannot resurrect
    tombstoned content. Use ``include_forgotten_content=True`` for an explicit
    operator read.
    """
    return {
        "id": claim["id"],
        "tenant": claim["tenant"],
        "acl": claim["acl"],
        "status": claim["status"],
        "valid_from": claim["valid_from"],
        "valid_to": claim["valid_to"],
        "ingested_at": claim["ingested_at"],
        "tombstone": claim["tombstone"],
        "redacted": True,
    }


_SPAN_RE = re.compile(r"^\s*chars:(\d+)-(\d+)\s*$")


def _span_slice(raw, span):
    """Return ``raw[start:end]`` when ``span`` is a well-formed chars span."""
    if not isinstance(raw, str):
        return None
    match = _SPAN_RE.match(str(span or ""))
    if not match:
        return None
    start, end = int(match.group(1)), int(match.group(2))
    if start < 0 or end < start or end > len(raw):
        return None
    return raw[start:end]


def _episode_for_principal(episode, claim, principal):
    """Restrict episode raw to the claim span when an ACL principal is set.

    The raw source may contain sibling claims the principal may not read.
    Returning only the authorized span (or omitting raw when the span cannot be
    resolved) prevents that side-channel without changing unauthenticated reads.
    """
    if episode is None or principal is None:
        return episode
    out = dict(episode)
    sliced = _span_slice(out.get("raw"), claim.get("span"))
    if sliced is not None:
        out["raw"] = sliced
        out["raw_redacted"] = True
    else:
        out["raw"] = None
        out["raw_redacted"] = True
        out["raw_omitted"] = True
    return out


def _claim_hash(tenant, subject, predicate, obj, valid_from, episode_id, span):
    payload = {
        "tenant": tenant,
        "subject": subject,
        "predicate": predicate,
        "object": obj,
        "valid_from": valid_from,
        "episode_id": episode_id,
        "span": span,
    }
    return hashlib.sha256(_canon(payload).encode("utf-8")).hexdigest()


def _connect() -> sqlite3.Connection:
    path = pathlib.Path(DB_PATH)
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(path), timeout=30)
    con.row_factory = sqlite3.Row
    con.create_function("acl_allows", 2, _acl_allows, deterministic=True)
    con.execute("PRAGMA foreign_keys=ON")
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA synchronous=NORMAL")
    con.executescript("""
        CREATE TABLE IF NOT EXISTS episodes (
            id TEXT PRIMARY KEY,
            raw TEXT NOT NULL,
            uri TEXT,
            sha256 TEXT NOT NULL,
            actor TEXT NOT NULL,
            ts REAL NOT NULL,
            tenant TEXT NOT NULL,
            meta TEXT
        );
        CREATE INDEX IF NOT EXISTS episodes_tenant_ts ON episodes(tenant, ts);
        CREATE INDEX IF NOT EXISTS episodes_sha ON episodes(sha256);

        CREATE TABLE IF NOT EXISTS claims (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            subject TEXT NOT NULL,
            predicate TEXT NOT NULL,
            object TEXT NOT NULL,
            confidence REAL NOT NULL,
            valid_from REAL NOT NULL,
            valid_to REAL,
            ingested_at REAL NOT NULL,
            episode_id TEXT NOT NULL REFERENCES episodes(id),
            span TEXT NOT NULL,
            extractor TEXT,
            extractor_version TEXT,
            tenant TEXT NOT NULL,
            acl TEXT NOT NULL,
            status TEXT NOT NULL,
            claim_hash TEXT NOT NULL,
            tombstone TEXT
        );
        CREATE UNIQUE INDEX IF NOT EXISTS claims_hash ON claims(claim_hash);
        CREATE INDEX IF NOT EXISTS claims_tenant_status ON claims(tenant, status);
        CREATE INDEX IF NOT EXISTS claims_valid ON claims(valid_from, valid_to);
        CREATE INDEX IF NOT EXISTS claims_episode ON claims(episode_id);
        CREATE INDEX IF NOT EXISTS claims_spo ON claims(subject, predicate, object);

        CREATE TABLE IF NOT EXISTS audit (
            seq INTEGER PRIMARY KEY AUTOINCREMENT,
            ts REAL NOT NULL,
            actor TEXT NOT NULL,
            event TEXT NOT NULL,
            entity TEXT NOT NULL,
            entity_id TEXT,
            detail TEXT
        );
        CREATE INDEX IF NOT EXISTS audit_entity ON audit(entity, entity_id, seq);

        CREATE TRIGGER IF NOT EXISTS claims_no_delete
        BEFORE DELETE ON claims
        BEGIN
            SELECT RAISE(ABORT, 'claims are append-only; use forget()');
        END;
        CREATE TRIGGER IF NOT EXISTS episodes_no_delete
        BEFORE DELETE ON episodes
        BEGIN
            SELECT RAISE(ABORT, 'episodes are append-only');
        END;
        CREATE TRIGGER IF NOT EXISTS audit_no_delete
        BEFORE DELETE ON audit
        BEGIN
            SELECT RAISE(ABORT, 'audit is append-only');
        END;
    """)
    return con


@contextlib.contextmanager
def _db():
    con = _connect()
    try:
        yield con
        con.commit()
    except BaseException:
        con.rollback()
        raise
    finally:
        con.close()


def _audit(con, event, entity, entity_id, actor, detail=None):
    con.execute(
        "INSERT INTO audit(ts, actor, event, entity, entity_id, detail)"
        " VALUES(?,?,?,?,?,?)",
        (_now(), actor, event, entity,
         None if entity_id is None else str(entity_id),
         None if detail is None else _canon(detail)),
    )


def _episode_row(row):
    if row is None:
        return None
    out = dict(row)
    out["meta"] = json.loads(out["meta"]) if out.get("meta") else None
    return out


def _claim_row(row):
    if row is None:
        return None
    out = dict(row)
    out["tombstone"] = json.loads(out["tombstone"]) if out.get("tombstone") else None
    return out


def _get_episode(con, episode_id):
    return _episode_row(con.execute(
        "SELECT * FROM episodes WHERE id=?", (episode_id,)).fetchone())


def _get_claim(con, claim_id):
    return _claim_row(con.execute(
        "SELECT * FROM claims WHERE id=?", (claim_id,)).fetchone())


def add_episode(raw, *, uri=None, actor="cli", ts=None, tenant="default",
                meta=None, episode_id=None):
    source = _raw(raw)
    tenant = _tenant(tenant)
    actor = _actor(actor)
    uri = _optional(uri, "uri", MAX_URI)
    when = _now() if ts is None else _parse_ts(ts)
    eid = _text(episode_id, "episode_id", MAX_EPISODE_ID) if episode_id else \
        "ep-" + uuid.uuid4().hex[:24]
    meta_json = None
    if meta is not None:
        meta_json = meta if isinstance(meta, str) else _canon(meta)
        if len(meta_json) > MAX_META:
            raise ValidationError(f"meta exceeds {MAX_META} characters")
    digest = hashlib.sha256(source.encode("utf-8")).hexdigest()
    with _db() as con:
        try:
            con.execute(
                "INSERT INTO episodes(id, raw, uri, sha256, actor, ts, tenant, meta)"
                " VALUES(?,?,?,?,?,?,?,?)",
                (eid, source, uri, digest, actor, when, tenant, meta_json),
            )
        except sqlite3.IntegrityError as exc:
            raise ValidationError(f"episode_id already exists: {eid}") from exc
        _audit(con, "episode_add", "episode", eid, actor,
               {"sha256": digest, "uri": uri, "tenant": tenant, "ts": when})
        return _get_episode(con, eid)


def add_claim(subject, predicate, object, *, episode_id, span,
              confidence=1.0, valid_from=None, valid_to=None,
              extractor=None, extractor_version=None, tenant="default",
              acl=None, actor="cli"):
    subject = _text(subject, "subject", MAX_SPO)
    predicate = _text(predicate, "predicate", MAX_SPO)
    obj = _text(object, "object", MAX_SPO)
    episode_id = _text(episode_id, "episode_id", MAX_EPISODE_ID)
    span = _text(span, "span", MAX_SPAN)
    conf = _confidence(confidence)
    tenant = _tenant(tenant)
    actor = _actor(actor)
    extractor = _optional(extractor, "extractor", MAX_EXTRACTOR)
    extractor_version = _optional(extractor_version, "extractor_version",
                                  MAX_EXTRACTOR_VERSION)
    acl = _text(acl if acl is not None else "*", "acl", MAX_ACL)
    with _db() as con:
        episode = con.execute(
            "SELECT * FROM episodes WHERE id=?", (episode_id,)).fetchone()
        if episode is None:
            raise ProvenanceError(f"episode does not exist: {episode_id}")
        if episode["tenant"] != tenant:
            raise ProvenanceError("episode tenant does not match claim tenant")
        vf = float(episode["ts"]) if valid_from is None else _parse_ts(valid_from)
        vt = _parse_ts(valid_to)
        if vt is not None and vt < vf:
            raise ValidationError("valid_to must not be before valid_from")
        ingested = _now()
        digest = _claim_hash(tenant, subject, predicate, obj, vf, episode_id, span)
        existing = con.execute(
            "SELECT * FROM claims WHERE claim_hash=?", (digest,)).fetchone()
        if existing is not None:
            out = _claim_row(existing)
            out["duplicate"] = True
            return out
        try:
            cur = con.execute(
                "INSERT INTO claims(subject, predicate, object, confidence,"
                " valid_from, valid_to, ingested_at, episode_id, span, extractor,"
                " extractor_version, tenant, acl, status, claim_hash)"
                " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (subject, predicate, obj, conf, vf, vt, ingested, episode_id,
                 span, extractor, extractor_version, tenant, acl, "active",
                 digest),
            )
        except sqlite3.IntegrityError:
            existing = con.execute(
                "SELECT * FROM claims WHERE claim_hash=?", (digest,)).fetchone()
            if existing is None:
                raise
            out = _claim_row(existing)
            out["duplicate"] = True
            return out
        claim_id = cur.lastrowid
        _audit(con, "claim_add", "claim", claim_id, actor,
               {"episode_id": episode_id, "span": span, "claim_hash": digest,
                "tenant": tenant, "valid_from": vf, "valid_to": vt})
        out = _get_claim(con, claim_id)
        out["duplicate"] = False
        return out


def search(query=None, *, tenant=None, all_tenants=False, principal=None,
           principal_required=None, as_of=None, known_at=None, since=None,
           until=None, status=None, include_forgotten=False,
           include_forgotten_content=False, limit=SEARCH_LIMIT_DEFAULT,
           offset=0):
    if include_forgotten_content and not include_forgotten:
        raise ValidationError(
            "include_forgotten_content requires include_forgotten=True",
        )
    terms = []
    if query is not None:
        text = str(query).strip()
        if len(text) > MAX_QUERY:
            raise ValidationError(f"query exceeds {MAX_QUERY} characters")
        terms = text.split()[:MAX_QUERY_TERMS]
    tenant = _scope_tenant(tenant, all_tenants, "search")
    principal = _optional(principal, "principal", MAX_PRINCIPAL)
    _require_principal(principal, principal_required, "search")
    as_of_ts = _parse_ts(as_of)
    known_ts = _parse_ts(known_at)
    since_ts = _parse_ts(since)
    until_ts = _parse_ts(until)
    if status is not None and status != "*" and status not in VALID_STATUS:
        raise ValidationError(f"invalid status: {status}")
    try:
        lim = int(limit)
        off = int(offset)
    except (TypeError, ValueError) as exc:
        raise ValidationError("limit and offset must be integers") from exc
    if lim < 1:
        raise ValidationError("limit must be >= 1")
    lim = min(lim, SEARCH_LIMIT_MAX)
    if off < 0:
        raise ValidationError("offset must be >= 0")
    where = []
    params = []
    if tenant is not None:
        where.append("tenant=?")
        params.append(tenant)
    if principal is not None:
        where.append("acl_allows(acl, ?)=1")
        params.append(principal)
    for term in terms:
        pattern = "%" + _escape_like(term) + "%"
        where.append("(subject LIKE ? ESCAPE '\\' OR predicate LIKE ? ESCAPE '\\'"
                     " OR object LIKE ? ESCAPE '\\')")
        params.extend([pattern, pattern, pattern])
    if as_of_ts is not None:
        where.append("valid_from <= ?")
        params.append(as_of_ts)
        where.append("(valid_to IS NULL OR valid_to > ?)")
        params.append(as_of_ts)
    if known_ts is not None:
        where.append("ingested_at <= ?")
        params.append(known_ts)
    if since_ts is not None:
        where.append("valid_from >= ?")
        params.append(since_ts)
    if until_ts is not None:
        where.append("valid_from < ?")
        params.append(until_ts)
    if as_of_ts is None:
        if status is None:
            if include_forgotten:
                where.append("status IN ('active','forgotten')")
            else:
                where.append("status='active'")
        elif status != "*":
            where.append("status=?")
            params.append(status)
    elif status is not None and status != "*":
        where.append("status=?")
        params.append(status)
    if not include_forgotten:
        where.append("status<>'forgotten'")
    sql = "SELECT * FROM claims"
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY valid_from DESC, id DESC LIMIT ? OFFSET ?"
    params.extend([lim, off])
    with _db() as con:
        rows = con.execute(sql, params).fetchall()
        out = []
        for row in rows:
            claim = _claim_row(row)
            if claim["status"] == "forgotten" and not include_forgotten_content:
                claim = _forgotten_tombstone(claim)
            out.append(claim)
        return out


def invalidate(claim_id, *, tenant=None, all_tenants=False, principal=None,
               at=None, actor="cli", reason=None):
    tenant, principal = _mutation_scope(
        tenant, all_tenants, principal, "invalidate")
    when = _now() if at is None else _parse_ts(at)
    actor = _actor(actor)
    reason = _optional(reason, "reason", MAX_REASON)
    with _db() as con:
        row = con.execute("SELECT * FROM claims WHERE id=?", (claim_id,)).fetchone()
        if row is None:
            raise LedgerError(f"unknown claim: {claim_id!r}")
        if row["tenant"] != tenant:
            raise LedgerError(f"unknown claim in tenant: {claim_id!r}")
        if principal is not None and not _acl_allows(row["acl"], principal):
            raise LedgerError(f"unknown claim: {claim_id!r}")
        if row["status"] == "forgotten":
            raise LedgerError(f"claim {claim_id} is forgotten")
        if when < row["valid_from"]:
            raise ValidationError("invalidation time is before valid_from")
        con.execute("UPDATE claims SET valid_to=?, status='invalidated' WHERE id=?",
                    (when, claim_id))
        _audit(con, "invalidate", "claim", claim_id, actor,
               {"valid_to": when, "reason": reason, "tenant": tenant})
        return _get_claim(con, claim_id)


def forget(claim_id, *, tenant=None, all_tenants=False, principal=None,
           actor="cli", reason=None):
    tenant, principal = _mutation_scope(
        tenant, all_tenants, principal, "forget")
    actor = _actor(actor)
    reason = _optional(reason, "reason", MAX_REASON)
    with _db() as con:
        row = con.execute("SELECT * FROM claims WHERE id=?", (claim_id,)).fetchone()
        if row is None:
            raise LedgerError(f"unknown claim: {claim_id!r}")
        if row["tenant"] != tenant:
            raise LedgerError(f"unknown claim in tenant: {claim_id!r}")
        if principal is not None and not _acl_allows(row["acl"], principal):
            raise LedgerError(f"unknown claim: {claim_id!r}")
        if row["status"] == "forgotten":
            return _get_claim(con, claim_id)
        when = _now()
        marker = {
            "tombstone": True,
            "forgotten_at": when,
            "actor": actor,
            "reason": reason,
            "claim_hash": row["claim_hash"],
            "erasure": "logical",
            "crypto_erasure": False,
        }
        con.execute(
            "UPDATE claims SET status='forgotten', valid_to=COALESCE(valid_to,?),"
            " tombstone=? WHERE id=?",
            (when, _canon(marker), claim_id),
        )
        _audit(con, "forget", "claim", claim_id, actor, marker)
        return _get_claim(con, claim_id)


def history(claim_id, *, tenant=None, all_tenants=False, principal=None,
            principal_required=None, include_forgotten=False):
    tenant = _scope_tenant(tenant, all_tenants, "history")
    principal = _optional(principal, "principal", MAX_PRINCIPAL)
    _require_principal(principal, principal_required, "history")
    with _db() as con:
        row = con.execute("SELECT * FROM claims WHERE id=?", (claim_id,)).fetchone()
        if row is None:
            raise LedgerError(f"unknown claim: {claim_id!r}")
        claim = _claim_row(row)
        if tenant is not None and claim["tenant"] != tenant:
            raise LedgerError(f"unknown claim in tenant: {claim_id!r}")
        if principal is not None and not _acl_allows(claim["acl"], principal):
            raise LedgerError(f"unknown claim: {claim_id!r}")
        events = []
        for event in con.execute(
                "SELECT * FROM audit WHERE entity='claim' AND entity_id=?"
                " ORDER BY seq", (str(claim_id),)):
            item = dict(event)
            item["detail"] = json.loads(item["detail"]) if item["detail"] else None
            events.append(item)
        if claim["status"] == "forgotten" and not include_forgotten:
            return {
                "claim": {
                    "id": claim["id"],
                    "tenant": claim["tenant"],
                    "acl": claim["acl"],
                    "status": claim["status"],
                    "valid_from": claim["valid_from"],
                    "valid_to": claim["valid_to"],
                    "ingested_at": claim["ingested_at"],
                    "tombstone": claim["tombstone"],
                    "redacted": True,
                },
                "episode": None,
                "audit": [event for event in events
                          if event["event"] == "forget"],
                "redacted": True,
            }
        episode = _get_episode(con, claim["episode_id"])
        episode = _episode_for_principal(episode, claim, principal)
        return {"claim": claim, "episode": episode, "audit": events}


def export(*, tenant=None, include_forgotten=False, all_tenants=False,
           principal=None, principal_required=None):
    tenant = _scope_tenant(tenant, all_tenants, "export")
    principal = _optional(principal, "principal", MAX_PRINCIPAL)
    _require_principal(principal, principal_required, "export")

    ep_where, ep_params = [], []
    if tenant is not None:
        ep_where.append("tenant=?")
        ep_params.append(tenant)
    ep_sql = "SELECT * FROM episodes"
    if ep_where:
        ep_sql += " WHERE " + " AND ".join(ep_where)
    ep_sql += " ORDER BY ts, id LIMIT ?"

    cl_where, cl_params = [], []
    if tenant is not None:
        cl_where.append("tenant=?")
        cl_params.append(tenant)
    if not include_forgotten:
        cl_where.append("status<>'forgotten'")
    if principal is not None:
        cl_where.append("acl_allows(acl, ?)=1")
        cl_params.append(principal)
    cl_sql = "SELECT * FROM claims"
    if cl_where:
        cl_sql += " WHERE " + " AND ".join(cl_where)
    cl_sql += " ORDER BY id LIMIT ?"

    ep_scope = "SELECT id FROM episodes"
    if ep_where:
        ep_scope += " WHERE " + " AND ".join(ep_where)
    cl_scope = "SELECT CAST(id AS TEXT) FROM claims"
    if cl_where:
        cl_scope += " WHERE " + " AND ".join(cl_where)
    au_sql = (
        "SELECT * FROM audit WHERE"
        " (entity='episode' AND entity_id IN (" + ep_scope + "))"
        " OR (entity='claim' AND entity_id IN (" + cl_scope + "))"
        " ORDER BY seq LIMIT ?"
    )
    au_params = list(ep_params) + list(cl_params)

    denied_ids = set()
    if principal is not None:
        denied_sql = (
            "SELECT DISTINCT episode_id FROM claims"
            " WHERE acl_allows(acl, ?)=0"
        )
        denied_params = [principal]
        if tenant is not None:
            denied_sql += " AND tenant=?"
            denied_params.append(tenant)

    cap = EXPORT_MAX_ROWS + 1
    with _db() as con:
        episodes = con.execute(ep_sql, ep_params + [cap]).fetchall()
        claims = con.execute(cl_sql, cl_params + [cap]).fetchall()
        audit = con.execute(au_sql, au_params + [cap]).fetchall()
        if principal is not None:
            denied_ids = {
                row[0] for row in con.execute(denied_sql, denied_params)
            }
        if len(episodes) > EXPORT_MAX_ROWS or len(claims) > EXPORT_MAX_ROWS \
                or len(audit) > EXPORT_MAX_ROWS:
            raise LedgerError(f"export exceeds {EXPORT_MAX_ROWS} rows per table")

        exported_episodes = []
        for row in episodes:
            episode = _episode_row(row)
            if principal is not None and episode["id"] in denied_ids:
                episode["raw"] = None
                episode["raw_redacted"] = True
                episode["raw_omitted"] = True
            exported_episodes.append(episode)
        return {
            "version": 1,
            "exported_at": _now(),
            "tenant": tenant,
            "all_tenants": all_tenants,
            "principal": principal,
            "include_forgotten": include_forgotten,
            "episodes": exported_episodes,
            "claims": [_claim_row(r) for r in claims],
            "audit": [
                dict(r, detail=json.loads(r["detail"]) if r["detail"] else None)
                for r in audit
            ],
        }


def _print(obj):
    print(json.dumps(obj, ensure_ascii=False, indent=2, default=str))


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="gama_memory_ledger.py",
        description="Bi-temporal memory ledger (episodes, claims, provenance).",
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("add-episode")
    p.add_argument("--text")
    p.add_argument("--file")
    p.add_argument("--uri")
    p.add_argument("--actor", default="cli")
    p.add_argument("--tenant", default="default")
    p.add_argument("--ts")
    p.add_argument("--meta")
    p.add_argument("--id", dest="episode_id")

    p = sub.add_parser("add-claim")
    p.add_argument("--subject", required=True)
    p.add_argument("--predicate", required=True)
    p.add_argument("--object", required=True)
    p.add_argument("--episode", dest="episode_id", required=True)
    p.add_argument("--span", required=True)
    p.add_argument("--confidence", type=float, default=1.0)
    p.add_argument("--valid-from")
    p.add_argument("--valid-to")
    p.add_argument("--extractor")
    p.add_argument("--extractor-version")
    p.add_argument("--tenant", default="default")
    p.add_argument("--acl")
    p.add_argument("--actor", default="cli")

    p = sub.add_parser("search")
    p.add_argument("query", nargs="?")
    p.add_argument("--tenant")
    p.add_argument("--all-tenants", action="store_true",
                   help="operator-wide read across all tenants")
    p.add_argument("--principal", help="caller identity for ACL filtering")
    p.add_argument("--require-principal", action="store_true", default=None,
                   help="reject the read when --principal is omitted")
    p.add_argument("--as-of")
    p.add_argument("--known-at")
    p.add_argument("--since")
    p.add_argument("--until")
    p.add_argument("--status")
    p.add_argument("--include-forgotten", action="store_true")
    p.add_argument("--include-forgotten-content", action="store_true",
                   help="operator-only: return full forgotten claim content")
    p.add_argument("--limit", type=int, default=SEARCH_LIMIT_DEFAULT)
    p.add_argument("--offset", type=int, default=0)

    p = sub.add_parser("invalidate")
    p.add_argument("claim_id", type=int)
    p.add_argument("--tenant", required=True)
    p.add_argument("--principal", help="caller identity for ACL check")
    p.add_argument("--at")
    p.add_argument("--actor", default="cli")
    p.add_argument("--reason")

    p = sub.add_parser("forget")
    p.add_argument("claim_id", type=int)
    p.add_argument("--tenant", required=True)
    p.add_argument("--principal", help="caller identity for ACL check")
    p.add_argument("--actor", default="cli")
    p.add_argument("--reason")

    p = sub.add_parser("history")
    p.add_argument("claim_id", type=int)
    p.add_argument("--tenant")
    p.add_argument("--all-tenants", action="store_true",
                   help="operator-wide read across all tenants")
    p.add_argument("--principal", help="caller identity for ACL filtering")
    p.add_argument("--require-principal", action="store_true", default=None,
                   help="reject the read when --principal is omitted")
    p.add_argument("--include-forgotten", action="store_true",
                   help="return the full row of a forgotten claim")

    p = sub.add_parser("export")
    p.add_argument("--tenant")
    p.add_argument("--all-tenants", action="store_true",
                   help="operator-wide export across all tenants")
    p.add_argument("--principal", help="caller identity for ACL filtering")
    p.add_argument("--require-principal", action="store_true", default=None,
                   help="reject the read when --principal is omitted")
    p.add_argument("--include-forgotten", action="store_true",
                   help="include tombstoned claims (default: excluded)")
    p.add_argument("--exclude-forgotten", action="store_true",
                   help=argparse.SUPPRESS)
    p.add_argument("--out")

    args = parser.parse_args(argv)
    try:
        if args.cmd == "add-episode":
            if args.file:
                raw = pathlib.Path(args.file).read_text(encoding="utf-8")
            elif args.text is not None:
                raw = args.text
            else:
                parser.error("add-episode requires --text or --file")
            meta = json.loads(args.meta) if args.meta else None
            _print(add_episode(raw, uri=args.uri, actor=args.actor, ts=args.ts,
                               tenant=args.tenant, meta=meta,
                               episode_id=args.episode_id))
        elif args.cmd == "add-claim":
            _print(add_claim(
                args.subject, args.predicate, args.object,
                episode_id=args.episode_id, span=args.span,
                confidence=args.confidence, valid_from=args.valid_from,
                valid_to=args.valid_to, extractor=args.extractor,
                extractor_version=args.extractor_version, tenant=args.tenant,
                acl=args.acl, actor=args.actor))
        elif args.cmd == "search":
            _print(search(args.query, tenant=args.tenant,
                          all_tenants=args.all_tenants,
                          principal=args.principal,
                          principal_required=args.require_principal,
                          as_of=args.as_of,
                          known_at=args.known_at, since=args.since,
                          until=args.until, status=args.status,
                          include_forgotten=args.include_forgotten,
                          include_forgotten_content=args.include_forgotten_content,
                          limit=args.limit, offset=args.offset))
        elif args.cmd == "invalidate":
            _print(invalidate(args.claim_id, tenant=args.tenant,
                              principal=args.principal, at=args.at,
                              actor=args.actor, reason=args.reason))
        elif args.cmd == "forget":
            _print(forget(args.claim_id, tenant=args.tenant,
                          principal=args.principal, actor=args.actor,
                          reason=args.reason))
        elif args.cmd == "history":
            _print(history(args.claim_id, tenant=args.tenant,
                           all_tenants=args.all_tenants,
                           principal=args.principal,
                           principal_required=args.require_principal,
                           include_forgotten=args.include_forgotten))
        elif args.cmd == "export":
            data = export(tenant=args.tenant,
                          all_tenants=args.all_tenants,
                          principal=args.principal,
                          principal_required=args.require_principal,
                          include_forgotten=args.include_forgotten)
            if args.out:
                pathlib.Path(args.out).write_text(
                    json.dumps(data, ensure_ascii=False, indent=2, default=str),
                    encoding="utf-8")
                _print({"ok": True, "out": args.out, "episodes": len(data["episodes"]),
                        "claims": len(data["claims"]), "audit": len(data["audit"])})
            else:
                _print(data)
    except LedgerError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
