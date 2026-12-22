#!/usr/bin/env python3
"""Read-only search/show/stats helper over the GAMA memory ledger.

This module is a thin, read-only layer on top of
``gama_memory_ledger``. Claim search, ACL enforcement and forgotten-row
redaction come from the ledger itself (``search()`` and ``history()``);
episode-level search and aggregate statistics use a read-only SQLite
connection because the ledger does not expose those primitives.

No writes are performed. The database is opened with ``mode=ro`` and
``PRAGMA query_only=ON``. All output is JSON.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import sqlite3
import sys
import time
from contextlib import closing

import gama_memory_ledger as L

DEFAULT_KIND = "claim"
KINDS = ("claim", "episode", "fact", "lesson")
DEFAULT_K = 10
MAX_TIMEOUT = 120.0
DEFAULT_TIMEOUT = 30.0
SNIPPET_CHARS = 240
MAX_SHOW_CLAIMS = 50
REDACTED = "[REDACTED]"

RESULT_FIELDS = (
    "type",
    "id",
    "kind",
    "episode_kind",
    "tenant",
    "title",
    "snippet",
    "rank",
    "score",
    "subject",
    "predicate",
    "object",
    "confidence",
    "status",
    "acl",
    "valid_from",
    "valid_to",
    "ingested_at",
    "episode_id",
    "span",
    "uri",
    "claim_id",
    "sha256",
    "actor",
)

_SECRET_PATTERNS = (
    (
        re.compile(
            r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----.*?"
            r"-----END [A-Z0-9 ]*PRIVATE KEY-----",
            re.DOTALL,
        ),
        "[REDACTED_PRIVATE_KEY]",
    ),
    (
        re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._~+/=-]{8,}"),
        "Bearer " + REDACTED,
    ),
    (re.compile(r"\bsk-[A-Za-z0-9_-]{16,}\b"), REDACTED),
    (re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b"), REDACTED),
    (re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b"), REDACTED),
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), REDACTED),
    (
        re.compile(
            r"(?i)\b(api[_-]?key|apikey|secret|password|passwd|token)"
            r"\s*[:=]\s*[^\s,;]{8,}"
        ),
        r"\1=" + REDACTED,
    ),
)


def _redact(value):
    """Redact high-confidence secret patterns from a stored string.

    This is a display guard, not a data-sanitisation guarantee: the stored
    ledger is unchanged and unknown secret formats are not detected.
    """
    if not isinstance(value, str):
        return value
    out = value
    for pattern, replacement in _SECRET_PATTERNS:
        out = pattern.sub(replacement, out)
    return out


def _redact_obj(value):
    if isinstance(value, dict):
        return {k: _redact_obj(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_redact_obj(v) for v in value]
    return _redact(value)


def _escape_like(text):
    helper = getattr(L, "_escape_like", None)
    if helper is not None:
        return helper(text)
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _resolve_tenant(tenant, all_tenants, operation):
    helper = getattr(L, "_scope_tenant", None)
    if helper is not None:
        return helper(tenant, all_tenants, operation)
    if all_tenants:
        if tenant is not None:
            raise L.ValidationError(
                "tenant and all_tenants are mutually exclusive",
            )
        return None
    if tenant is None:
        raise L.ValidationError(
            f"{operation} requires tenant=<name>; pass all_tenants=True "
            "for an operator-wide read",
        )
    text = str(tenant).strip()
    if not text:
        raise L.ValidationError("tenant is required")
    return text


def _validate_principal(principal):
    if principal is None:
        return None
    text = str(principal).strip()
    if not text:
        return None
    limit = getattr(L, "MAX_PRINCIPAL", 128)
    if len(text) > limit:
        raise L.ValidationError(f"principal exceeds {limit} characters")
    return text


def _require_principal(principal, required, operation):
    helper = getattr(L, "_require_principal", None)
    if helper is not None:
        helper(principal, required, operation)
        return
    enabled = required
    if enabled is None:
        env_name = getattr(
            L, "REQUIRE_PRINCIPAL_ENV", "GAMA_MEMORY_REQUIRE_PRINCIPAL")
        enabled = str(os.environ.get(env_name, "")).strip().lower() in (
            "1", "true", "yes", "on")
    if enabled and principal is None:
        raise L.ValidationError(
            f"{operation} requires principal=<name> when strict principal "
            "enforcement is enabled",
        )


def _clamp_k(k):
    try:
        value = int(k)
    except (TypeError, ValueError) as exc:
        raise L.ValidationError("k must be an integer") from exc
    if value < 1:
        raise L.ValidationError("k must be >= 1")
    return min(value, getattr(L, "SEARCH_LIMIT_MAX", 1000))


def _timeout(value):
    try:
        seconds = float(value)
    except (TypeError, ValueError) as exc:
        raise L.ValidationError("timeout must be a number") from exc
    if not math.isfinite(seconds) or seconds <= 0:
        raise L.ValidationError("timeout must be a positive number")
    return min(seconds, MAX_TIMEOUT)


def _connect(timeout):
    path = L.DB_PATH
    con = sqlite3.connect(
        f"file:{path}?mode=ro", uri=True, timeout=timeout,
    )
    con.row_factory = sqlite3.Row
    udf = getattr(L, "_acl_allows", None)
    if udf is not None:
        con.create_function("acl_allows", 2, udf, deterministic=True)
    con.execute("PRAGMA query_only=ON")
    return con


def _parse_meta(raw):
    if not raw:
        return {}
    try:
        parsed = json.loads(raw)
    except (TypeError, ValueError):
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _terms(query):
    if query is None:
        return []
    text = str(query).strip()
    limit = getattr(L, "MAX_QUERY", 512)
    if len(text) > limit:
        raise L.ValidationError(f"query exceeds {limit} characters")
    return text.split()[: getattr(L, "MAX_QUERY_TERMS", 16)]


def _category_clause(category):
    kind_expr = (
        "json_extract(CASE WHEN json_valid(meta) THEN meta END,'$.kind')"
    )
    source_expr = (
        "json_extract(CASE WHEN json_valid(meta) THEN meta END,"
        "'$.source_path')"
    )
    if category == "fact":
        clause = (
            f"({kind_expr} IN ('fact','gama')"
            f" OR {source_expr} LIKE 'gama/%'"
            " OR uri LIKE 'memory:gama/%'"
            " OR uri LIKE '%/gama/%')"
        )
        return clause
    if category == "lesson":
        clause = (
            f"({kind_expr} IN ('lesson','transakcije')"
            f" OR {source_expr} LIKE 'transakcije/%'"
            " OR uri LIKE 'memory:transakcije/%'"
            " OR uri LIKE '%/transakcije/%')"
        )
        return clause
    return "1=1"


def _search_episodes(query, tenant, category, limit, timeout):
    terms = _terms(query)
    where = []
    params = []
    if tenant is not None:
        where.append("tenant=?")
        params.append(tenant)
    for term in terms:
        where.append("raw LIKE ? ESCAPE '\\'")
        params.append("%" + _escape_like(term) + "%")
    if category is not None:
        where.append(_category_clause(category))
    sql = (
        "SELECT id, raw, uri, sha256, actor, ts, tenant, meta FROM episodes"
    )
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY ts DESC, id DESC LIMIT ?"
    params.append(limit)
    with closing(_connect(timeout)) as con:
        return [dict(row) for row in con.execute(sql, params)]


def _episode_meta(episode_ids, timeout):
    if not episode_ids:
        return {}
    placeholders = ",".join("?" for _ in episode_ids)
    sql = (
        "SELECT id, uri, sha256, actor, meta FROM episodes"
        f" WHERE id IN ({placeholders})"
    )
    out = {}
    with closing(_connect(timeout)) as con:
        for row in con.execute(sql, list(episode_ids)):
            item = dict(row)
            item["meta_obj"] = _parse_meta(item.get("meta"))
            out[item["id"]] = item
    return out


def _snippet(raw):
    if not raw:
        return ""
    text = " ".join(str(raw).split())
    if len(text) > SNIPPET_CHARS:
        return text[:SNIPPET_CHARS] + "..."
    return text


def _first_line(raw):
    if not raw:
        return ""
    for line in str(raw).splitlines():
        text = line.strip()
        if text:
            return text[:SNIPPET_CHARS]
    return ""


def _claim_result(claim, episode, rank):
    subject = _redact(claim.get("subject"))
    predicate = _redact(claim.get("predicate"))
    obj = _redact(claim.get("object"))
    title = " ".join(part for part in (subject, predicate, obj) if part)
    meta = episode.get("meta_obj", {}) if episode else {}
    uri = episode.get("uri") if episode else None
    return {
        "type": "claim",
        "id": str(claim.get("id")),
        "kind": "claim",
        "episode_kind": meta.get("kind"),
        "tenant": claim.get("tenant"),
        "title": title,
        "snippet": title,
        "rank": rank,
        "score": None,
        "subject": subject,
        "predicate": predicate,
        "object": obj,
        "confidence": claim.get("confidence"),
        "status": claim.get("status"),
        "acl": claim.get("acl"),
        "valid_from": claim.get("valid_from"),
        "valid_to": claim.get("valid_to"),
        "ingested_at": claim.get("ingested_at"),
        "episode_id": claim.get("episode_id"),
        "span": claim.get("span"),
        "uri": _redact(uri) if uri else None,
        "claim_id": claim.get("id"),
        "sha256": episode.get("sha256") if episode else None,
        "actor": episode.get("actor") if episode else None,
    }


def _episode_result(row, rank, category):
    meta = _parse_meta(row.get("meta"))
    episode_kind = meta.get("kind")
    if category in ("fact", "lesson"):
        result_kind = category
    else:
        result_kind = episode_kind or "episode"
    uri = row.get("uri")
    title = uri or _first_line(row.get("raw"))
    return {
        "type": "episode",
        "id": row.get("id"),
        "kind": result_kind,
        "episode_kind": episode_kind,
        "tenant": row.get("tenant"),
        "title": _redact(title),
        "snippet": _redact(_snippet(row.get("raw"))),
        "rank": rank,
        "score": None,
        "subject": None,
        "predicate": None,
        "object": None,
        "confidence": None,
        "status": None,
        "acl": None,
        "valid_from": None,
        "valid_to": None,
        "ingested_at": row.get("ts"),
        "episode_id": row.get("id"),
        "span": None,
        "uri": _redact(uri) if uri else None,
        "claim_id": None,
        "sha256": row.get("sha256"),
        "actor": row.get("actor"),
    }


def _claims_to_results(claims, timeout):
    meta = _episode_meta(
        sorted({claim["episode_id"] for claim in claims}), timeout,
    )
    results = []
    for index, claim in enumerate(claims, start=1):
        episode = meta.get(claim["episode_id"])
        results.append(_claim_result(claim, episode, index))
    return results


def search(query, *, tenant=None, all_tenants=False, principal=None,
           principal_required=None, k=DEFAULT_K, kind=DEFAULT_KIND,
           timeout=DEFAULT_TIMEOUT):
    """Search claims or episodes. Returns a stable JSON envelope."""
    started = time.time()
    tenant = _resolve_tenant(tenant, all_tenants, "search")
    principal = _validate_principal(principal)
    _require_principal(principal, principal_required, "search")
    limit = _clamp_k(k)
    wait = _timeout(timeout)
    if kind not in KINDS:
        raise L.ValidationError(
            "kind must be one of: " + ", ".join(KINDS),
        )
    if kind == "claim":
        claims = L.search(
            query, tenant=tenant, all_tenants=all_tenants,
            principal=principal, principal_required=principal_required,
            limit=limit,
        )
        results = _claims_to_results(claims, wait)
    else:
        category = kind if kind in ("fact", "lesson") else None
        rows = _search_episodes(query, tenant, category, limit, wait)
        results = [
            _episode_result(row, index, category)
            for index, row in enumerate(rows, start=1)
        ]
    return {
        "ok": True,
        "command": "search",
        "query": None if query is None else str(query),
        "tenant": tenant,
        "all_tenants": all_tenants,
        "principal": principal,
        "kind": kind,
        "k": limit,
        "count": len(results),
        "results": results,
        "elapsed_ms": round((time.time() - started) * 1000.0, 2),
    }


def _parse_id(identifier):
    text = str(identifier).strip()
    if not text:
        raise L.ValidationError("id is required")
    if text.startswith("claim:"):
        value = text[len("claim:"):].strip()
        if not value.isdigit():
            raise L.ValidationError(f"invalid claim id: {value!r}")
        return "claim", int(value)
    if text.startswith("episode:"):
        value = text[len("episode:"):].strip()
        if not value:
            raise L.ValidationError("invalid episode id")
        return "episode", value
    if text.isdigit():
        return "claim", int(text)
    return "episode", text


def _get_episode(episode_id, tenant, timeout):
    where = ["id=?"]
    params = [episode_id]
    if tenant is not None:
        where.append("tenant=?")
        params.append(tenant)
    sql = (
        "SELECT id, raw, uri, sha256, actor, ts, tenant, meta FROM episodes"
        " WHERE " + " AND ".join(where)
    )
    with closing(_connect(timeout)) as con:
        row = con.execute(sql, params).fetchone()
    if row is None:
        raise L.LedgerError(f"unknown episode: {episode_id!r}")
    return dict(row)


def _episode_claims(episode_id, tenant, principal, timeout):
    where = ["episode_id=?", "status<>'forgotten'"]
    params = [episode_id]
    if tenant is not None:
        where.append("tenant=?")
        params.append(tenant)
    if principal is not None:
        where.append("acl_allows(acl, ?)=1")
        params.append(principal)
    clause = " AND ".join(where)
    with closing(_connect(timeout)) as con:
        total = con.execute(
            f"SELECT COUNT(*) FROM claims WHERE {clause}", params,
        ).fetchone()[0]
        rows = con.execute(
            "SELECT id, subject, predicate, object, confidence, status,"
            " valid_from, valid_to, acl FROM claims"
            f" WHERE {clause} ORDER BY id LIMIT ?",
            params + [MAX_SHOW_CLAIMS],
        ).fetchall()
    claims = []
    for row in rows:
        item = dict(row)
        for key in ("subject", "predicate", "object"):
            item[key] = _redact(item[key])
        claims.append(item)
    return claims, total


def _episode_has_denied_claims(episode_id, tenant, principal, timeout):
    """True when the episode has at least one claim the principal cannot read."""
    if principal is None:
        return False
    where = ["episode_id=?", "acl_allows(acl, ?)=0"]
    params = [episode_id, principal]
    if tenant is not None:
        where.append("tenant=?")
        params.append(tenant)
    with closing(_connect(timeout)) as con:
        row = con.execute(
            f"SELECT COUNT(*) FROM claims WHERE {' AND '.join(where)}",
            params,
        ).fetchone()
    return bool(row[0])


def _redact_episode(episode):
    if episode is None:
        return None
    out = dict(episode)
    if isinstance(out.get("raw"), str):
        out["raw"] = _redact(out["raw"])
    if isinstance(out.get("uri"), str):
        out["uri"] = _redact(out["uri"])
    meta = out.get("meta")
    if isinstance(meta, dict):
        out["meta"] = _redact_obj(meta)
    elif isinstance(meta, str) and meta:
        out["meta"] = _redact_obj(_parse_meta(meta))
    return out


def show(identifier, *, tenant=None, all_tenants=False, principal=None,
         principal_required=None, timeout=DEFAULT_TIMEOUT):
    """Show one claim or episode. Forgotten claims stay redacted by default."""
    started = time.time()
    tenant = _resolve_tenant(tenant, all_tenants, "show")
    principal = _validate_principal(principal)
    _require_principal(principal, principal_required, "show")
    wait = _timeout(timeout)
    ident = str(identifier).strip()
    id_type, value = _parse_id(ident)
    envelope = {
        "ok": True,
        "command": "show",
        "id": ident,
        "type": id_type,
        "tenant": tenant,
        "all_tenants": all_tenants,
        "principal": principal,
        "redacted": False,
        "claim_id": None,
        "claim": None,
        "episode": None,
        "audit": None,
        "claims": None,
        "claim_count": None,
    }
    if id_type == "claim":
        data = L.history(
            value, tenant=tenant, all_tenants=all_tenants,
            principal=principal, principal_required=principal_required,
            include_forgotten=False,
        )
        claim = data.get("claim")
        episode = data.get("episode")
        envelope["claim_id"] = value
        envelope["redacted"] = bool(data.get("redacted"))
        envelope["claim"] = _redact_obj(claim) if claim else None
        envelope["episode"] = _redact_episode(episode)
        envelope["audit"] = _redact_obj(data.get("audit") or [])
    else:
        row = _get_episode(value, tenant, wait)
        claims, total = _episode_claims(
            value, tenant, principal, wait,
        )
        if _episode_has_denied_claims(value, tenant, principal, wait):
            row["raw"] = None
            row["raw_redacted"] = True
            row["raw_omitted"] = True
        envelope["episode"] = _redact_episode(row)
        envelope["claims"] = claims
        envelope["claim_count"] = total
    envelope["elapsed_ms"] = round((time.time() - started) * 1000.0, 2)
    return envelope


def _count(con, table, where, params):
    sql = f"SELECT COUNT(*) FROM {table}"
    if where:
        sql += " WHERE " + " AND ".join(where)
    return con.execute(sql, params).fetchone()[0]


def stats(*, tenant=None, all_tenants=False, principal=None,
          principal_required=None, timeout=DEFAULT_TIMEOUT):
    """Aggregate counts. No row content is returned."""
    started = time.time()
    tenant = _resolve_tenant(tenant, all_tenants, "stats")
    principal = _validate_principal(principal)
    _require_principal(principal, principal_required, "stats")
    wait = _timeout(timeout)
    ep_where, ep_params = [], []
    cl_where, cl_params = [], []
    if tenant is not None:
        ep_where.append("tenant=?")
        ep_params.append(tenant)
        cl_where.append("tenant=?")
        cl_params.append(tenant)
    if principal is not None:
        cl_where.append("acl_allows(acl, ?)=1")
        cl_params.append(principal)

    kind_expr = (
        "COALESCE(json_extract(CASE WHEN json_valid(meta) THEN meta END,"
        "'$.kind'), 'unknown')"
    )
    with closing(_connect(wait)) as con:
        episodes = _count(con, "episodes", ep_where, ep_params)
        claims = _count(con, "claims", cl_where, cl_params)

        by_status = {status: 0 for status in L.VALID_STATUS}
        sql = "SELECT status, COUNT(*) FROM claims"
        if cl_where:
            sql += " WHERE " + " AND ".join(cl_where)
        sql += " GROUP BY status"
        for row in con.execute(sql, cl_params):
            by_status[row[0]] = row[1]

        episodes_by_kind = {}
        sql = f"SELECT {kind_expr} AS k, COUNT(*) FROM episodes"
        if ep_where:
            sql += " WHERE " + " AND ".join(ep_where)
        sql += " GROUP BY k ORDER BY k"
        for row in con.execute(sql, ep_params):
            episodes_by_kind[row[0]] = row[1]

        ts_sql = "SELECT MIN(ts), MAX(ts) FROM episodes"
        if ep_where:
            ts_sql += " WHERE " + " AND ".join(ep_where)
        ts_row = con.execute(ts_sql, ep_params).fetchone()

        tenants = {}
        sql = "SELECT tenant, COUNT(*) FROM episodes"
        if ep_where:
            sql += " WHERE " + " AND ".join(ep_where)
        sql += " GROUP BY tenant"
        for name, count in con.execute(sql, ep_params):
            tenants.setdefault(name, {"episodes": 0, "claims": 0})
            tenants[name]["episodes"] = count
        sql = "SELECT tenant, COUNT(*) FROM claims"
        if cl_where:
            sql += " WHERE " + " AND ".join(cl_where)
        sql += " GROUP BY tenant"
        for name, count in con.execute(sql, cl_params):
            tenants.setdefault(name, {"episodes": 0, "claims": 0})
            tenants[name]["claims"] = count

    try:
        db_bytes = os.path.getsize(L.DB_PATH)
    except OSError:
        db_bytes = None
    return {
        "ok": True,
        "command": "stats",
        "tenant": tenant,
        "all_tenants": all_tenants,
        "principal": principal,
        "stats": {
            "episodes": episodes,
            "claims": claims,
            "claims_by_status": by_status,
            "episodes_by_kind": episodes_by_kind,
            "tenants": tenants,
            "oldest_ts": ts_row[0],
            "newest_ts": ts_row[1],
            "db_path": L.DB_PATH,
            "db_bytes": db_bytes,
        },
        "elapsed_ms": round((time.time() - started) * 1000.0, 2),
    }


def _emit(obj):
    print(json.dumps(obj, ensure_ascii=False, indent=2, default=str))


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="gama_memory_query.py",
        description="Read-only search/show/stats over the memory ledger.",
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("search", help="search claims or episodes")
    p.add_argument("query", nargs="?")
    p.add_argument("--tenant")
    p.add_argument("--all-tenants", action="store_true",
                   help="operator-wide read across all tenants")
    p.add_argument("--principal", help="caller identity for ACL filtering")
    p.add_argument("--require-principal", action="store_true", default=None,
                   help="reject the read when --principal is omitted")
    p.add_argument("--k", "--limit", dest="k", type=int, default=DEFAULT_K)
    p.add_argument("--kind", choices=KINDS, default=DEFAULT_KIND)
    p.add_argument("--json", action="store_true",
                   help="JSON output (default; accepted explicitly)")
    p.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT)

    p = sub.add_parser("show", help="show one claim or episode")
    p.add_argument("id")
    p.add_argument("--tenant")
    p.add_argument("--all-tenants", action="store_true")
    p.add_argument("--principal", help="caller identity for ACL filtering")
    p.add_argument("--require-principal", action="store_true", default=None,
                   help="reject the read when --principal is omitted")
    p.add_argument("--json", action="store_true")
    p.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT)

    p = sub.add_parser("stats", help="aggregate counts")
    p.add_argument("--tenant")
    p.add_argument("--all-tenants", action="store_true")
    p.add_argument("--principal", help="caller identity for ACL filtering")
    p.add_argument("--require-principal", action="store_true", default=None,
                   help="reject the read when --principal is omitted")
    p.add_argument("--json", action="store_true")
    p.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT)

    args = parser.parse_args(argv)
    try:
        if args.cmd == "search":
            out = search(
                args.query, tenant=args.tenant,
                all_tenants=args.all_tenants, principal=args.principal,
                principal_required=args.require_principal,
                k=args.k, kind=args.kind, timeout=args.timeout,
            )
        elif args.cmd == "show":
            out = show(
                args.id, tenant=args.tenant,
                all_tenants=args.all_tenants, principal=args.principal,
                principal_required=args.require_principal,
                timeout=args.timeout,
            )
        else:
            out = stats(
                tenant=args.tenant, all_tenants=args.all_tenants,
                principal=args.principal,
                principal_required=args.require_principal,
                timeout=args.timeout,
            )
        _emit(out)
    except (L.LedgerError, sqlite3.Error, OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
