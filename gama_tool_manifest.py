#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GAMA tool manifest v1 — pin MCP tool catalogs, detect drift, require re-approval.

The module is standalone: it never imports or changes the live harness. A caller
feeds it an MCP ``tools/list`` response, a plain catalog file, or an in-memory
list of tools. It canonicalizes every tool, computes a sha256 per tool and one
for the whole manifest, stores approved manifests in SQLite, and compares later
catalogs against the approved state.

Design constraints:
  * no network, no secrets in logs, no secret material in the DB;
  * deterministic canonical JSON (sorted keys, compact separators);
  * default integrity is sha256; HMAC-SHA256 and Ed25519 signatures are optional;
  * drift/new/removed/renamed/description/schema changes all require re-approval
    (re-approval = run ``snapshot`` again).

Python:
    from gama_tool_manifest import snapshot, check, diff
    snapshot({"tools": [...]}, db_path="/tmp/t.db", hmac_key=b"k")
    report = check({"tools": [...]}, db_path="/tmp/t.db", hmac_key=b"k")

CLI:
    python3 gama_tool_manifest.py snapshot --in catalog.json --db /tmp/t.db
    python3 gama_tool_manifest.py check    --in catalog.json --db /tmp/t.db --json
    python3 gama_tool_manifest.py diff     --in catalog.json --db /tmp/t.db
"""

from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import os
import pathlib
import sqlite3
import sys
import time
import unicodedata

MANIFEST_VERSION = "tool-manifest-v1"
REPORT_VERSION = "tool-manifest-report-v1"
DB_PATH = os.path.expanduser(os.path.expanduser(os.environ.get("GAMA_TOOL_MANIFEST_DB", "~/.gamacode/_tool_manifest.db")))

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_DRIFT = 2
EXIT_SIGNATURE = 3

CHANGE_KINDS = (
    "added",
    "removed",
    "renamed",
    "description_changed",
    "schema_changed",
    "modified",
)

_SCHEMA_KEYS = (
    "inputSchema",
    "input_schema",
    "parameters",
    "parameter_schema",
    "schema",
)
_CONTAINER_KEYS = ("tools", "functions", "catalog")


class ManifestError(Exception):
    """Base error for the tool manifest module."""


class CatalogError(ManifestError):
    """The input is not a usable MCP tool catalog."""


class SignatureError(ManifestError):
    """A signature could not be produced or verified."""


# ---------------------------------------------------------------------------
# canonicalization


def _jsonable(obj):
    """Return a JSON-safe structure with deterministic dict key sorting later."""
    if isinstance(obj, dict):
        return {str(k): _jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_jsonable(v) for v in obj]
    if isinstance(obj, (str, int, float, bool)) or obj is None:
        return obj
    return str(obj)


def canonical_json(obj) -> str:
    return json.dumps(
        _jsonable(obj),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )


def sha256_text(text: str) -> str:
    return hashlib.sha256(str(text).encode("utf-8")).hexdigest()


def _sha_obj(obj) -> str:
    return sha256_text(canonical_json(obj))


def normalize_name(name) -> str:
    text = unicodedata.normalize("NFC", str(name if name is not None else "")).strip()
    if not text:
        raise CatalogError("tool entry without a usable name")
    return text


def normalize_text(text) -> str:
    if text is None:
        return ""
    return " ".join(unicodedata.normalize("NFC", str(text)).split())


def canonical_schema(schema):
    """Canonicalize an input schema. JSON object key order never matters."""
    if schema is None:
        return {}
    if isinstance(schema, str):
        raw = schema.strip()
        if not raw:
            return {}
        try:
            parsed = json.loads(raw)
        except (ValueError, TypeError):
            return {"x-gama-raw-schema": unicodedata.normalize("NFC", schema)}
        if isinstance(parsed, (dict, list)):
            return _jsonable(parsed)
        return {"x-gama-raw-schema": _jsonable(parsed)}
    if isinstance(schema, (dict, list)):
        return _jsonable(schema)
    return {"x-gama-raw-schema": _jsonable(schema)}


def _first_present(node: dict, keys):
    for key in keys:
        if key in node and node[key] is not None:
            return node[key]
    return None


def _tool_node(raw):
    if not isinstance(raw, dict):
        raise CatalogError("tool entry is not an object")
    node = dict(raw)
    fn = raw.get("function")
    if isinstance(fn, dict):
        merged = dict(raw)
        merged.update(fn)
        node = merged
    return node


def canonicalize_tool(raw) -> dict:
    node = _tool_node(raw)
    name = normalize_name(node.get("name"))
    description = normalize_text(node.get("description", ""))
    schema = canonical_schema(_first_present(node, _SCHEMA_KEYS))
    description_sha = sha256_text(description)
    schema_sha = _sha_obj(schema)
    tool_sha = _sha_obj({"name": name, "description": description, "schema": schema})
    fingerprint = _sha_obj({"description": description, "schema": schema})
    return {
        "name": name,
        "description": description,
        "description_sha": description_sha,
        "schema": schema,
        "schema_sha": schema_sha,
        "tool_sha": tool_sha,
        "fingerprint": fingerprint,
        "has_schema": bool(schema),
    }


def manifest_sha_for(tools: dict) -> str:
    entries = [
        {"name": name, "tool_sha": tools[name]["tool_sha"]} for name in sorted(tools)
    ]
    return _sha_obj({"version": MANIFEST_VERSION, "tools": entries})


# ---------------------------------------------------------------------------
# input loading


def _read_json_path(path) -> object:
    try:
        raw = pathlib.Path(path).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        raise CatalogError("cannot read catalog file: %s" % path) from None
    try:
        return json.loads(raw)
    except (ValueError, TypeError):
        raise CatalogError("catalog file is not valid JSON: %s" % path) from None


def load_catalog(source):
    """Load a catalog from an injected list/dict, a file path, or a JSON string."""
    if isinstance(source, (list, tuple)):
        return list(source)
    if isinstance(source, dict):
        return source
    if hasattr(source, "read"):
        try:
            return json.load(source)
        except (ValueError, TypeError):
            raise CatalogError("catalog stream is not valid JSON") from None
    if isinstance(source, (str, os.PathLike)):
        text = os.fspath(source)
        if os.path.exists(text):
            return _read_json_path(text)
        stripped = text.lstrip()
        if stripped.startswith(("{", "[")):
            try:
                return json.loads(text)
            except (ValueError, TypeError):
                raise CatalogError("inline catalog is not valid JSON") from None
        raise CatalogError("catalog file does not exist: %s" % text)
    raise CatalogError("unsupported catalog source type: %s" % type(source).__name__)


def _source_label(source) -> str:
    if isinstance(source, (str, os.PathLike)):
        text = os.fspath(source)
        if os.path.exists(text):
            return text
        return "<inline>"
    return "<injected>"


def extract_tools(data) -> list:
    """Return a list of raw tool objects from common MCP/OpenAI catalog shapes."""
    items = data
    if isinstance(data, dict):
        found = False
        for key in _CONTAINER_KEYS:
            if key in data and data[key] is not None:
                items = data[key]
                found = True
                break
        if not found and "result" in data:
            result = data["result"]
            if isinstance(result, dict) and any(k in result for k in _CONTAINER_KEYS):
                for key in _CONTAINER_KEYS:
                    if key in result and result[key] is not None:
                        items = result[key]
                        found = True
                        break
            elif isinstance(result, list):
                items = result
                found = True
        if not found:
            raise CatalogError("catalog has no tools/functions/catalog/result key")

    if isinstance(items, dict):
        out = []
        for key, value in items.items():
            if isinstance(value, dict):
                entry = dict(value)
                entry.setdefault("name", key)
                out.append(entry)
            else:
                out.append({"name": key, "description": str(value)})
        return out
    if isinstance(items, list):
        return items
    raise CatalogError("catalog tools container is not a list or object")


def _build_from_data(data, source_label: str = "", created_at=None) -> dict:
    raw_tools = extract_tools(data)
    tools = {}
    for raw in raw_tools:
        tool = canonicalize_tool(raw)
        if tool["name"] in tools:
            raise CatalogError("duplicate tool name: %s" % tool["name"])
        tools[tool["name"]] = tool
    ordered = {name: tools[name] for name in sorted(tools)}
    return {
        "version": MANIFEST_VERSION,
        "created_at": round(
            time.time() if created_at is None else float(created_at), 3
        ),
        "source": source_label,
        "tool_count": len(ordered),
        "manifest_sha": manifest_sha_for(ordered),
        "tools": ordered,
    }


def build_manifest(source, *, source_label: str | None = None, created_at=None) -> dict:
    data = load_catalog(source)
    label = _source_label(source) if source_label is None else source_label
    return _build_from_data(data, label, created_at)


def coerce_manifest(source) -> dict:
    """Accept a catalog or an already-built manifest file/injected dict."""
    data = load_catalog(source)
    if (
        isinstance(data, dict)
        and data.get("version") == MANIFEST_VERSION
        and isinstance(data.get("tools"), dict)
    ):
        rebuilt = {}
        for key, value in data["tools"].items():
            if not isinstance(value, dict):
                raise CatalogError("manifest tool entry is not an object")
            rebuilt[normalize_name(value.get("name", key))] = canonicalize_tool(
                {
                    "name": value.get("name", key),
                    "description": value.get("description", ""),
                    "inputSchema": value.get("schema", value.get("inputSchema", {})),
                }
            )
        ordered = {name: rebuilt[name] for name in sorted(rebuilt)}
        return {
            "version": MANIFEST_VERSION,
            "created_at": round(float(data.get("created_at", time.time())), 3),
            "source": data.get("source", _source_label(source)),
            "tool_count": len(ordered),
            "manifest_sha": manifest_sha_for(ordered),
            "tools": ordered,
        }
    label = _source_label(source)
    if isinstance(data, dict) and data.get("version") == MANIFEST_VERSION:
        label = str(data.get("source", label))
    return _build_from_data(
        data, label, data.get("created_at") if isinstance(data, dict) else None
    )


# ---------------------------------------------------------------------------
# comparison


def _fingerprints(tools: dict, names) -> dict:
    out = {}
    for name in names:
        out.setdefault(tools[name]["fingerprint"], []).append(name)
    return out


def compare_manifests(old: dict | None, new: dict) -> list:
    if not old:
        return []
    old_tools = old.get("tools", {}) or {}
    new_tools = new.get("tools", {}) or {}
    old_names = set(old_tools)
    new_names = set(new_tools)
    only_old = sorted(old_names - new_names)
    only_new = sorted(new_names - old_names)

    old_fp = _fingerprints(old_tools, only_old)
    new_fp = _fingerprints(new_tools, only_new)

    rename_pairs = []
    consumed_old = set()
    for name in only_new:
        fp = new_tools[name]["fingerprint"]
        candidates = old_fp.get(fp, [])
        if len(candidates) == 1 and len(new_fp.get(fp, [])) == 1:
            candidate = candidates[0]
            if candidate not in consumed_old:
                rename_pairs.append((candidate, name))
                consumed_old.add(candidate)
    renamed_new = {new_name for _, new_name in rename_pairs}

    changes = []
    for old_name, new_name in rename_pairs:
        changes.append(
            {
                "kind": "renamed",
                "old_name": old_name,
                "name": new_name,
                "old_tool_sha": old_tools[old_name]["tool_sha"],
                "tool_sha": new_tools[new_name]["tool_sha"],
            }
        )

    for name in sorted(old_names & new_names):
        before = old_tools[name]
        after = new_tools[name]
        if before["tool_sha"] == after["tool_sha"]:
            continue
        fields = []
        if before["description_sha"] != after["description_sha"]:
            fields.append("description")
        if before["schema_sha"] != after["schema_sha"]:
            fields.append("schema")
        if fields == ["description"]:
            kind = "description_changed"
        elif fields == ["schema"]:
            kind = "schema_changed"
        else:
            kind = "modified"
        changes.append(
            {
                "kind": kind,
                "name": name,
                "fields": fields,
                "old_tool_sha": before["tool_sha"],
                "tool_sha": after["tool_sha"],
            }
        )

    for name in only_old:
        if name not in consumed_old:
            changes.append(
                {
                    "kind": "removed",
                    "name": name,
                    "old_tool_sha": old_tools[name]["tool_sha"],
                }
            )
    for name in only_new:
        if name not in renamed_new:
            changes.append(
                {
                    "kind": "added",
                    "name": name,
                    "tool_sha": new_tools[name]["tool_sha"],
                }
            )

    changes.sort(
        key=lambda item: (item["kind"], item.get("name") or item.get("old_name") or "")
    )
    return changes


def _summary(changes: list) -> dict:
    counts = {kind: 0 for kind in CHANGE_KINDS}
    added, removed, renamed, modified = [], [], [], []
    for change in changes:
        kind = change["kind"]
        counts[kind] = counts.get(kind, 0) + 1
        if kind == "added":
            added.append(change["name"])
        elif kind == "removed":
            removed.append(change["name"])
        elif kind == "renamed":
            renamed.append({"old_name": change["old_name"], "name": change["name"]})
        else:
            modified.append(
                {
                    "name": change["name"],
                    "kind": kind,
                    "fields": change.get("fields", []),
                }
            )
    return {
        "counts": counts,
        "added": added,
        "removed": removed,
        "renamed": renamed,
        "modified": modified,
    }


def _report(old: dict | None, new: dict, *, status: str, signature: dict) -> dict:
    changes = compare_manifests(old, new) if old else []
    parts = _summary(changes)
    return {
        "version": REPORT_VERSION,
        "status": status,
        "changed": bool(changes),
        "requires_reapproval": status != "approved",
        "manifest_sha": new["manifest_sha"],
        "approved_manifest_sha": old["manifest_sha"] if old else None,
        "tool_count": new.get("tool_count", len(new.get("tools", {}))),
        "approved_tool_count": old.get("tool_count", len(old.get("tools", {})))
        if old
        else None,
        "counts": parts["counts"],
        "added": parts["added"],
        "removed": parts["removed"],
        "renamed": parts["renamed"],
        "modified": parts["modified"],
        "changes": changes,
        "signature": signature,
    }


# ---------------------------------------------------------------------------
# signatures


def load_hmac_key(path=None, env_var=None) -> bytes | None:
    """Read an HMAC key from a file or environment variable. Never log it."""
    if path:
        try:
            data = pathlib.Path(path).read_bytes()
        except OSError:
            raise ManifestError("cannot read HMAC key file: %s" % path) from None
    elif env_var:
        value = os.environ.get(env_var)
        if value is None:
            raise ManifestError(
                "HMAC key environment variable is not set: %s" % env_var
            )
        data = value.encode("utf-8")
    else:
        return None
    data = data.rstrip(b"\r\n")
    if not data:
        raise ManifestError("HMAC key is empty")
    return data


def sign_hmac(manifest_sha: str, key: bytes) -> str:
    if not key:
        raise SignatureError("HMAC key is empty")
    return hmac.new(key, manifest_sha.encode("utf-8"), hashlib.sha256).hexdigest()


def verify_hmac(manifest_sha: str, signature: str, key: bytes) -> bool:
    if not key:
        return False
    expected = sign_hmac(manifest_sha, key)
    return hmac.compare_digest(expected, str(signature or "").strip().lower())


def _require_crypto():
    try:
        from cryptography.hazmat.primitives import serialization  # noqa: F401
        from cryptography.hazmat.primitives.asymmetric.ed25519 import (  # noqa: F401
            Ed25519PrivateKey,
            Ed25519PublicKey,
        )
    except Exception:
        raise ManifestError(
            "Ed25519 support requires the 'cryptography' package"
        ) from None


def sign_ed25519(manifest_sha: str, private_key_path) -> str:
    _require_crypto()
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    try:
        data = pathlib.Path(private_key_path).read_bytes()
        key = serialization.load_pem_private_key(data, password=None)
    except Exception:
        raise ManifestError("cannot load Ed25519 private key") from None
    if not isinstance(key, Ed25519PrivateKey):
        raise ManifestError("not an Ed25519 private key")
    return key.sign(manifest_sha.encode("utf-8")).hex()


def verify_ed25519(manifest_sha: str, signature: str, public_key_path) -> bool:
    _require_crypto()
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

    try:
        data = pathlib.Path(public_key_path).read_bytes()
        key = serialization.load_pem_public_key(data)
    except Exception:
        raise ManifestError("cannot load Ed25519 public key") from None
    if not isinstance(key, Ed25519PublicKey):
        raise ManifestError("not an Ed25519 public key")
    try:
        key.verify(bytes.fromhex(str(signature)), manifest_sha.encode("utf-8"))
        return True
    except (InvalidSignature, ValueError, TypeError):
        return False


# ---------------------------------------------------------------------------
# sqlite store


_SCHEMA = """
CREATE TABLE IF NOT EXISTS manifests (
    manifest_sha TEXT PRIMARY KEY,
    version TEXT NOT NULL,
    created_at REAL NOT NULL,
    source TEXT NOT NULL DEFAULT '',
    tool_count INTEGER NOT NULL,
    meta_json TEXT NOT NULL DEFAULT '{}'
);
CREATE TABLE IF NOT EXISTS manifest_tools (
    manifest_sha TEXT NOT NULL,
    name TEXT NOT NULL,
    description TEXT NOT NULL,
    description_sha TEXT NOT NULL,
    schema_json TEXT NOT NULL,
    schema_sha TEXT NOT NULL,
    tool_sha TEXT NOT NULL,
    fingerprint TEXT NOT NULL,
    PRIMARY KEY (manifest_sha, name)
);
CREATE INDEX IF NOT EXISTS idx_manifest_tools_fp
    ON manifest_tools(manifest_sha, fingerprint);
CREATE TABLE IF NOT EXISTS approvals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    manifest_sha TEXT NOT NULL,
    approved_at REAL NOT NULL,
    label TEXT NOT NULL DEFAULT '',
    source TEXT NOT NULL DEFAULT '',
    signature_kind TEXT NOT NULL DEFAULT '',
    signature TEXT NOT NULL DEFAULT '',
    meta_json TEXT NOT NULL DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS idx_approvals_time ON approvals(id DESC);
"""


class ManifestStore:
    """SQLite store for approved manifests and their approval history."""

    def __init__(self, path=None):
        self.path = os.path.expanduser(str(path or DB_PATH))

    def _conn(self) -> sqlite3.Connection:
        target = pathlib.Path(self.path)
        target.parent.mkdir(parents=True, exist_ok=True)
        con = sqlite3.connect(str(target), timeout=30)
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA journal_mode=WAL")
        con.execute("PRAGMA synchronous=NORMAL")
        con.executescript(_SCHEMA)
        return con

    def save_approval(
        self,
        manifest: dict,
        *,
        label: str = "",
        signature_kind: str = "",
        signature: str = "",
        approved_at=None,
        meta=None,
    ) -> None:
        sha = manifest["manifest_sha"]
        tools = manifest.get("tools", {})
        meta_json = canonical_json(meta or {})
        with self._conn() as con:
            con.execute(
                "INSERT OR IGNORE INTO manifests"
                " (manifest_sha, version, created_at, source, tool_count, meta_json)"
                " VALUES (?,?,?,?,?,?)",
                (
                    sha,
                    manifest.get("version", MANIFEST_VERSION),
                    float(manifest.get("created_at", time.time())),
                    str(manifest.get("source", "")),
                    int(manifest.get("tool_count", len(tools))),
                    meta_json,
                ),
            )
            con.execute("DELETE FROM manifest_tools WHERE manifest_sha=?", (sha,))
            con.executemany(
                "INSERT INTO manifest_tools"
                " (manifest_sha, name, description, description_sha, schema_json,"
                "  schema_sha, tool_sha, fingerprint)"
                " VALUES (?,?,?,?,?,?,?,?)",
                [
                    (
                        sha,
                        name,
                        tool["description"],
                        tool["description_sha"],
                        canonical_json(tool["schema"]),
                        tool["schema_sha"],
                        tool["tool_sha"],
                        tool["fingerprint"],
                    )
                    for name, tool in sorted(tools.items())
                ],
            )
            con.execute(
                "INSERT INTO approvals"
                " (manifest_sha, approved_at, label, source,"
                "  signature_kind, signature, meta_json)"
                " VALUES (?,?,?,?,?,?,?)",
                (
                    sha,
                    round(
                        time.time() if approved_at is None else float(approved_at), 3
                    ),
                    str(label or ""),
                    str(manifest.get("source", "")),
                    str(signature_kind or ""),
                    str(signature or ""),
                    meta_json,
                ),
            )

    def latest(self):
        """Return {manifest, approval, corrupt, recomputed_sha} or None."""
        con = self._conn()
        try:
            approval = con.execute(
                "SELECT * FROM approvals ORDER BY id DESC LIMIT 1"
            ).fetchone()
            if approval is None:
                return None
            manifest_row = con.execute(
                "SELECT * FROM manifests WHERE manifest_sha=?",
                (approval["manifest_sha"],),
            ).fetchone()
            if manifest_row is None:
                return {
                    "manifest": None,
                    "approval": dict(approval),
                    "corrupt": True,
                    "recomputed_sha": None,
                }
            rows = con.execute(
                "SELECT * FROM manifest_tools WHERE manifest_sha=? ORDER BY name",
                (approval["manifest_sha"],),
            ).fetchall()
        finally:
            con.close()

        corrupt = False
        tools = {}
        for row in rows:
            try:
                stored_schema = json.loads(row["schema_json"])
            except (ValueError, TypeError):
                corrupt = True
                stored_schema = {}
            try:
                rebuilt = canonicalize_tool(
                    {
                        "name": row["name"],
                        "description": row["description"],
                        "inputSchema": stored_schema,
                    }
                )
            except ManifestError:
                corrupt = True
                rebuilt = {
                    "name": row["name"],
                    "description": row["description"],
                    "description_sha": row["description_sha"],
                    "schema": stored_schema,
                    "schema_sha": row["schema_sha"],
                    "tool_sha": row["tool_sha"],
                    "fingerprint": row["fingerprint"],
                    "has_schema": bool(stored_schema),
                }
            if (
                rebuilt["description_sha"] != row["description_sha"]
                or rebuilt["schema_sha"] != row["schema_sha"]
                or rebuilt["tool_sha"] != row["tool_sha"]
                or rebuilt["fingerprint"] != row["fingerprint"]
            ):
                corrupt = True
            tools[rebuilt["name"]] = rebuilt

        recomputed = (
            manifest_sha_for(tools) if tools or manifest_row["tool_count"] == 0 else ""
        )
        if recomputed != manifest_row["manifest_sha"]:
            corrupt = True
        if len(tools) != int(manifest_row["tool_count"]):
            corrupt = True

        manifest = {
            "version": manifest_row["version"],
            "created_at": manifest_row["created_at"],
            "source": manifest_row["source"],
            "tool_count": manifest_row["tool_count"],
            "manifest_sha": manifest_row["manifest_sha"],
            "tools": tools,
        }
        return {
            "manifest": manifest,
            "approval": dict(approval),
            "corrupt": corrupt,
            "recomputed_sha": recomputed,
        }


# ---------------------------------------------------------------------------
# operations


def snapshot(
    source,
    *,
    db_path=None,
    store=None,
    label: str = "",
    hmac_key: bytes | None = None,
    ed25519_key=None,
    approved_at=None,
    meta=None,
    manifest: dict | None = None,
) -> dict:
    """Approve the current catalog and persist it. This is the re-approval step."""
    if hmac_key is not None and ed25519_key is not None:
        raise ManifestError("choose exactly one signature mode")
    store = store or ManifestStore(db_path)
    manifest = manifest or coerce_manifest(source)
    signature_kind = ""
    signature = ""
    if hmac_key is not None:
        signature_kind = "hmac-sha256"
        signature = sign_hmac(manifest["manifest_sha"], hmac_key)
    elif ed25519_key is not None:
        signature_kind = "ed25519"
        signature = sign_ed25519(manifest["manifest_sha"], ed25519_key)
    store.save_approval(
        manifest,
        label=label,
        signature_kind=signature_kind,
        signature=signature,
        approved_at=approved_at,
        meta=meta,
    )
    return {
        "ok": True,
        "status": "approved",
        "manifest_sha": manifest["manifest_sha"],
        "tool_count": manifest["tool_count"],
        "db": store.path,
        "signature": {
            "kind": signature_kind or "sha256",
            "present": bool(signature),
        },
        "manifest": manifest,
    }


def _signature_info(
    approval: dict,
    *,
    hmac_key: bytes | None,
    ed25519_pub,
    require_signature: bool,
):
    kind = str(approval.get("signature_kind") or "").strip()
    signature = str(approval.get("signature") or "").strip()
    info = {
        "kind": kind or "sha256",
        "present": bool(kind and signature),
        "verified": None,
    }
    invalid = False

    if not kind or not signature:
        if require_signature:
            info["verified"] = False
            info["error"] = "approved manifest is unsigned"
            invalid = True
        return info, invalid

    manifest_sha = str(approval.get("manifest_sha") or "")
    if kind == "hmac-sha256":
        if hmac_key is None:
            info["verified"] = False
            info["error"] = "no HMAC key supplied; cannot verify signed manifest"
            return info, True
        ok = verify_hmac(manifest_sha, signature, hmac_key)
        info["verified"] = ok
        if not ok:
            info["error"] = "HMAC signature mismatch"
            invalid = True
        return info, invalid

    if kind == "ed25519":
        if ed25519_pub is None:
            info["verified"] = False
            info["error"] = "no Ed25519 public key supplied; cannot verify signed manifest"
            return info, True
        ok = verify_ed25519(manifest_sha, signature, ed25519_pub)
        info["verified"] = ok
        if not ok:
            info["error"] = "Ed25519 signature mismatch"
            invalid = True
        return info, invalid

    info["verified"] = False
    info["error"] = "unsupported signature kind: %s" % kind
    return info, True


def check(
    source,
    *,
    db_path=None,
    store=None,
    hmac_key: bytes | None = None,
    ed25519_pub=None,
    require_signature: bool = False,
    manifest: dict | None = None,
) -> dict:
    """Compare the input catalog with the latest approved manifest."""
    store = store or ManifestStore(db_path)
    new = manifest or coerce_manifest(source)
    approved = store.latest()

    if approved is None:
        return _report(
            None,
            new,
            status="unapproved",
            signature={
                "kind": "sha256",
                "present": False,
                "verified": None,
                "error": "no approved manifest; run snapshot",
            },
        )

    if approved.get("corrupt"):
        return _report(
            None,
            new,
            status="corrupt",
            signature={
                "kind": "sha256",
                "present": False,
                "verified": False,
                "error": "approved manifest store failed integrity check",
            },
        )

    old = approved["manifest"]
    approval = approved["approval"]
    info, invalid = _signature_info(
        approval,
        hmac_key=hmac_key,
        ed25519_pub=ed25519_pub,
        require_signature=require_signature,
    )

    if invalid:
        report = _report(old, new, status="signature_invalid", signature=info)
        report["requires_reapproval"] = True
        return report

    if new["manifest_sha"] == old["manifest_sha"]:
        return _report(old, new, status="approved", signature=info)

    report = _report(old, new, status="drift", signature=info)
    report["requires_reapproval"] = True
    return report


def diff(
    source,
    *,
    db_path=None,
    store=None,
    base=None,
    hmac_key: bytes | None = None,
    ed25519_pub=None,
    require_signature: bool = False,
    manifest: dict | None = None,
) -> dict:
    """Show differences. Uses the stored approval unless ``base`` is given."""
    new = manifest or coerce_manifest(source)
    if base is not None:
        old = coerce_manifest(base)
        report = _report(
            old,
            new,
            status="approved",
            signature={"kind": "none", "present": False, "verified": None},
        )
        report["status"] = "drift" if report["changed"] else "approved"
        report["requires_reapproval"] = bool(report["changed"])
        return report
    return check(
        source,
        db_path=db_path,
        store=store,
        hmac_key=hmac_key,
        ed25519_pub=ed25519_pub,
        require_signature=require_signature,
        manifest=new,
    )


def exit_code(report: dict) -> int:
    status = str(report.get("status", ""))
    if status in ("signature_invalid", "corrupt"):
        return EXIT_SIGNATURE
    if status in ("drift", "unapproved"):
        return EXIT_DRIFT
    return EXIT_OK


# ---------------------------------------------------------------------------
# CLI


def format_report(report: dict) -> str:
    lines = [
        "status: %s" % report.get("status"),
        "manifest_sha: %s" % report.get("manifest_sha"),
        "approved_manifest_sha: %s" % report.get("approved_manifest_sha"),
        "tool_count: %s (approved %s)"
        % (report.get("tool_count"), report.get("approved_tool_count")),
        "requires_reapproval: %s" % report.get("requires_reapproval"),
    ]
    for change in report.get("changes", []):
        kind = change["kind"]
        if kind == "renamed":
            lines.append(
                "  [~] renamed %s -> %s" % (change["old_name"], change["name"])
            )
        elif kind == "modified":
            lines.append(
                "  [~] %s %s (%s)"
                % (kind, change["name"], ",".join(change.get("fields", [])))
            )
        elif kind in ("description_changed", "schema_changed"):
            lines.append("  [~] %s %s" % (kind, change["name"]))
        elif kind == "added":
            lines.append("  [+] added %s" % change["name"])
        elif kind == "removed":
            lines.append("  [-] removed %s" % change["name"])
        else:
            lines.append("  [!] %s %s" % (kind, change.get("name", "")))
    sig = report.get("signature") or {}
    lines.append(
        "signature: kind=%s present=%s verified=%s%s"
        % (
            sig.get("kind"),
            sig.get("present"),
            sig.get("verified"),
            (" error=%s" % sig["error"]) if sig.get("error") else "",
        )
    )
    return "\n".join(lines)


def _add_signature_args(parser, *, sign: bool):
    parser.add_argument("--hmac-key", help="path to HMAC key file")
    parser.add_argument(
        "--hmac-key-env", help="environment variable holding the HMAC key"
    )
    if sign:
        parser.add_argument("--ed25519-key", help="path to Ed25519 private key (PEM)")
    else:
        parser.add_argument("--ed25519-pub", help="path to Ed25519 public key (PEM)")


def _resolve_signature(args, *, for_signing: bool):
    hmac_key = load_hmac_key(
        getattr(args, "hmac_key", None), getattr(args, "hmac_key_env", None)
    )
    ed25519 = (
        getattr(args, "ed25519_key", None)
        if for_signing
        else getattr(args, "ed25519_pub", None)
    )
    if hmac_key is not None and ed25519:
        raise ManifestError("choose exactly one signature mode")
    return hmac_key, ed25519


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        prog="gama_tool_manifest.py",
        description="Snapshot, check and diff MCP tool manifests.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    snap = sub.add_parser("snapshot", help="approve and store the current catalog")
    snap.add_argument("--in", dest="input", required=True, help="catalog file or '-'")
    snap.add_argument("--db", default=DB_PATH)
    snap.add_argument("--label", default="")
    _add_signature_args(snap, sign=True)

    chk = sub.add_parser("check", help="compare catalog with the stored approval")
    chk.add_argument("--in", dest="input", required=True)
    chk.add_argument("--db", default=DB_PATH)
    chk.add_argument("--require-signature", action="store_true")
    chk.add_argument("--json", action="store_true")
    _add_signature_args(chk, sign=False)

    df = sub.add_parser("diff", help="show differences without approving")
    df.add_argument("--in", dest="input", required=True)
    df.add_argument("--db", default=DB_PATH)
    df.add_argument("--base", default=None, help="optional baseline catalog/manifest")
    df.add_argument("--require-signature", action="store_true")
    df.add_argument("--json", action="store_true")
    _add_signature_args(df, sign=False)

    args = parser.parse_args(argv)

    try:
        if args.command == "snapshot":
            hmac_key, ed25519_key = _resolve_signature(args, for_signing=True)
            source = sys.stdin.read() if args.input == "-" else args.input
            result = snapshot(
                source,
                db_path=args.db,
                label=args.label,
                hmac_key=hmac_key,
                ed25519_key=ed25519_key,
            )
            visible = {k: v for k, v in result.items() if k != "manifest"}
            print(json.dumps(visible, ensure_ascii=False))
            return EXIT_OK

        if args.command == "check":
            hmac_key, ed25519_pub = _resolve_signature(args, for_signing=False)
            source = sys.stdin.read() if args.input == "-" else args.input
            report = check(
                source,
                db_path=args.db,
                hmac_key=hmac_key,
                ed25519_pub=ed25519_pub,
                require_signature=args.require_signature,
            )
            if args.json:
                print(json.dumps(report, ensure_ascii=False))
            else:
                print(format_report(report))
            return exit_code(report)

        if args.command == "diff":
            hmac_key, ed25519_pub = _resolve_signature(args, for_signing=False)
            source = sys.stdin.read() if args.input == "-" else args.input
            report = diff(
                source,
                db_path=args.db,
                base=args.base,
                hmac_key=hmac_key,
                ed25519_pub=ed25519_pub,
                require_signature=args.require_signature,
            )
            if args.json:
                print(json.dumps(report, ensure_ascii=False))
            else:
                print(format_report(report))
            return exit_code(report)

        return EXIT_ERROR
    except ManifestError as exc:
        print("error: %s" % exc, file=sys.stderr)
        return EXIT_ERROR


if __name__ == "__main__":
    sys.exit(main())
