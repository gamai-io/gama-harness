#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GAMA manifest guard v1 — compare TOOL_CATALOG.json with the approved store.

The guard is a thin, read-only layer on top of ``gama_tool_manifest``. It never
imports or changes the live harness, never takes a snapshot, and never writes to
the manifest database. Its only optional write is the atomic startup status file
(``manifest_status.json``).

Classification:

    approved  catalog matches the latest approval and the 236-tool baseline
    drift     catalog differs from the approval (added/removed/changed tools)
    missing   manifest database or approval does not exist
    error     catalog is unreadable/corrupt or the store failed integrity checks

Exit codes for ``check``:

    0  approved; also drift/missing in non-strict mode (observation only)
    1  error (unreadable catalog, corrupt store, I/O failure)
    2  drift or missing when ``--strict`` is set

``--startup`` never blocks by default: without ``--strict`` it always exits 0
after writing the status file, even when the catalog drifted or is missing.

CLI:
    python3 gama_manifest_guard.py check [--strict] [--json] [--startup]
    python3 gama_manifest_guard.py status [--json]
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
import pathlib
import sys
import tempfile
import time

try:  # normal import when run from /opt/gama-harness or as a module
    import gama_tool_manifest as TM
except ImportError:  # running the file directly from another cwd
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
    import gama_tool_manifest as TM


GUARD_VERSION = "manifest-guard-v1"
STATUS_VERSION = "manifest-status-v1"
BASELINE_TOOL_COUNT = 236

ROOT = pathlib.Path(__file__).resolve().parent
DEFAULT_CATALOG = ROOT / "TOOL_CATALOG.json"
DEFAULT_DB = pathlib.Path(
    os.environ.get("GAMA_TOOL_MANIFEST_DB", str(ROOT / "_tool_manifest.db"))
)
DEFAULT_STATUS = ROOT / "manifest_status.json"

CLASSES = ("approved", "drift", "missing", "error")

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_STRICT = 2

_STATUS_MAP = {
    "approved": "approved",
    "drift": "drift",
    "unapproved": "missing",
    "corrupt": "error",
    "signature_invalid": "error",
}


def sha256_file(path) -> str:
    """SHA-256 of a file, streamed (never loads the whole catalog in memory)."""
    digest = hashlib.sha256()
    with open(os.fspath(path), "rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _iso(ts) -> str:
    value = datetime.datetime.fromtimestamp(float(ts), datetime.timezone.utc)
    return value.isoformat().replace("+00:00", "Z")


def _empty_drift() -> dict:
    return {
        "changed": False,
        "requires_reapproval": False,
        "counts": {kind: 0 for kind in TM.CHANGE_KINDS},
        "added": [],
        "removed": [],
        "renamed": [],
        "modified": [],
        "changes": [],
    }


def _base_result(catalog_path, db_path, baseline, strict, ts) -> dict:
    return {
        "version": GUARD_VERSION,
        "status": "error",
        "strict": bool(strict),
        "ts": _iso(ts),
        "ts_unix": round(float(ts), 3),
        "catalog": str(catalog_path),
        "catalog_sha256": None,
        "db": str(db_path),
        "db_present": pathlib.Path(db_path).is_file(),
        "manifest_sha": None,
        "approved_manifest_sha": None,
        "tool_count": None,
        "approved_tool_count": None,
        "baseline_expected": baseline,
        "baseline_ok": None,
        "counts": {
            "tools": None,
            "approved_tools": None,
            "changes": 0,
            "added": 0,
            "removed": 0,
            "renamed": 0,
            "modified": 0,
        },
        "drift": _empty_drift(),
        "reasons": [],
        "error": None,
        "status_file": None,
        "status_file_error": None,
    }


def _fill_from_report(result: dict, report: dict) -> None:
    result["manifest_sha"] = report.get("manifest_sha")
    result["approved_manifest_sha"] = report.get("approved_manifest_sha")
    result["tool_count"] = report.get("tool_count")
    result["approved_tool_count"] = report.get("approved_tool_count")

    changes = report.get("changes") or []
    drift = result["drift"]
    drift["changed"] = bool(report.get("changed"))
    drift["requires_reapproval"] = bool(report.get("requires_reapproval"))
    drift["counts"] = dict(report.get("counts") or {})
    drift["added"] = list(report.get("added") or [])
    drift["removed"] = list(report.get("removed") or [])
    drift["renamed"] = list(report.get("renamed") or [])
    drift["modified"] = list(report.get("modified") or [])
    drift["changes"] = changes

    result["counts"] = {
        "tools": result["tool_count"],
        "approved_tools": result["approved_tool_count"],
        "changes": len(changes),
        "added": len(drift["added"]),
        "removed": len(drift["removed"]),
        "renamed": len(drift["renamed"]),
        "modified": len(drift["modified"]),
    }


def _apply_baseline(result: dict) -> None:
    expected = result.get("baseline_expected")
    count = result.get("tool_count")
    if expected is None:
        result["baseline_ok"] = None
        return
    result["baseline_ok"] = count == expected
    if not result["baseline_ok"] and result["status"] == "approved":
        result["status"] = "drift"
        result["drift"]["changed"] = True
        result["drift"]["requires_reapproval"] = True
        result["reasons"].append(
            "baseline mismatch: catalog has %s tools, expected %s"
            % (count, expected)
        )


def check_catalog(
    catalog_path=DEFAULT_CATALOG,
    db_path=DEFAULT_DB,
    *,
    baseline: int | None = BASELINE_TOOL_COUNT,
    strict: bool = False,
    write_status_file: bool = False,
    status_path=DEFAULT_STATUS,
    now=None,
) -> dict:
    """Compare ``catalog_path`` with the approved manifest in ``db_path``."""
    catalog_path = pathlib.Path(os.fspath(catalog_path))
    db_path = pathlib.Path(os.fspath(db_path))
    ts = time.time() if now is None else float(now)
    result = _base_result(catalog_path, db_path, baseline, strict, ts)

    try:
        result["catalog_sha256"] = sha256_file(catalog_path)
    except OSError as exc:
        result["error"] = "cannot read catalog: %s" % exc
        result["reasons"].append("catalog_unreadable")
        return _maybe_write_status(
            result, write_status_file, status_path
        )

    try:
        manifest = TM.coerce_manifest(str(catalog_path))
    except TM.ManifestError as exc:
        result["error"] = "invalid catalog: %s" % exc
        result["reasons"].append("catalog_invalid")
        return _maybe_write_status(
            result, write_status_file, status_path
        )
    except Exception as exc:  # defensive: guard classifies, never crashes
        result["error"] = "catalog failed: %s: %s" % (type(exc).__name__, exc)
        result["reasons"].append("catalog_failed")
        return _maybe_write_status(
            result, write_status_file, status_path
        )

    result["manifest_sha"] = manifest.get("manifest_sha")
    result["tool_count"] = manifest.get("tool_count")

    if not db_path.is_file():
        result["status"] = "missing"
        result["reasons"].append("db_missing")
        result["counts"]["tools"] = result["tool_count"]
        _apply_baseline(result)
        return _maybe_write_status(
            result, write_status_file, status_path
        )

    try:
        report = TM.check(str(catalog_path), db_path=str(db_path), manifest=manifest)
    except TM.ManifestError as exc:
        result["status"] = "error"
        result["error"] = "manifest store failed: %s" % exc
        result["reasons"].append("store_error")
        _apply_baseline(result)
        return _maybe_write_status(
            result, write_status_file, status_path
        )
    except Exception as exc:  # sqlite/logic failures are classified as error
        result["status"] = "error"
        result["error"] = "manifest check failed: %s: %s" % (type(exc).__name__, exc)
        result["reasons"].append("check_failed")
        _apply_baseline(result)
        return _maybe_write_status(
            result, write_status_file, status_path
        )

    _fill_from_report(result, report)
    source_status = str(report.get("status") or "")
    result["status"] = _STATUS_MAP.get(source_status, "error")

    if result["status"] == "missing":
        result["reasons"].append("approval_missing")
    elif result["status"] == "error":
        result["error"] = (
            report.get("signature", {}).get("error")
            or "manifest store status: %s" % source_status
        )
        result["reasons"].append(source_status or "store_error")
    elif result["status"] == "drift":
        result["reasons"].append("catalog_drift")

    _apply_baseline(result)
    return _maybe_write_status(result, write_status_file, status_path)


def _status_payload(result: dict) -> dict:
    return {
        "version": STATUS_VERSION,
        "guard": GUARD_VERSION,
        "ts": result.get("ts"),
        "ts_unix": result.get("ts_unix"),
        "status": result.get("status"),
        "strict": result.get("strict"),
        "catalog": result.get("catalog"),
        "catalog_sha256": result.get("catalog_sha256"),
        "db": result.get("db"),
        "db_present": result.get("db_present"),
        "manifest_sha": result.get("manifest_sha"),
        "approved_manifest_sha": result.get("approved_manifest_sha"),
        "tool_count": result.get("tool_count"),
        "approved_tool_count": result.get("approved_tool_count"),
        "baseline_expected": result.get("baseline_expected"),
        "baseline_ok": result.get("baseline_ok"),
        "counts": result.get("counts"),
        "drift": result.get("drift"),
        "reasons": result.get("reasons"),
        "error": result.get("error"),
    }


def write_status(result: dict, status_path=DEFAULT_STATUS) -> str:
    """Atomically write the startup status file; return its path."""
    status_path = pathlib.Path(os.fspath(status_path))
    status_path.parent.mkdir(parents=True, exist_ok=True)
    payload = _status_payload(result)
    text = json.dumps(
        payload, ensure_ascii=False, sort_keys=True, indent=2, default=str
    )
    fd, temp_name = tempfile.mkstemp(
        prefix=".manifest_status.", suffix=".tmp", dir=str(status_path.parent)
    )
    temp_path = pathlib.Path(temp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(str(temp_path), str(status_path))
        try:
            dir_fd = os.open(str(status_path.parent), os.O_DIRECTORY)
            try:
                os.fsync(dir_fd)
            finally:
                os.close(dir_fd)
        except OSError:
            pass
    except Exception:
        try:
            temp_path.unlink()
        except OSError:
            pass
        raise
    return str(status_path)


def _maybe_write_status(result, enabled, status_path):
    if not enabled:
        return result
    try:
        result["status_file"] = write_status(result, status_path)
    except Exception as exc:
        result["status_file"] = str(pathlib.Path(os.fspath(status_path)))
        result["status_file_error"] = "%s: %s" % (type(exc).__name__, exc)
        result["reasons"].append("status_write_failed")
    return result


def read_status(status_path=DEFAULT_STATUS) -> dict | None:
    """Read and validate a status file; ``None`` when missing or corrupt."""
    try:
        data = json.loads(pathlib.Path(os.fspath(status_path)).read_text("utf-8"))
    except (OSError, ValueError, TypeError):
        return None
    if not isinstance(data, dict) or data.get("version") != STATUS_VERSION:
        return None
    if data.get("status") not in CLASSES:
        return None
    return data


def exit_code(result: dict, *, startup: bool = False) -> int:
    status = str(result.get("status") or "error")
    strict = bool(result.get("strict"))
    if startup and not strict:
        return EXIT_OK
    if status == "error":
        return EXIT_ERROR
    if status in ("drift", "missing"):
        return EXIT_STRICT if strict else EXIT_OK
    return EXIT_OK


def format_result(result: dict) -> str:
    lines = [
        "status: %s" % result.get("status"),
        "catalog: %s" % result.get("catalog"),
        "catalog_sha256: %s" % result.get("catalog_sha256"),
        "manifest_sha: %s" % result.get("manifest_sha"),
        "approved_manifest_sha: %s" % result.get("approved_manifest_sha"),
        "tools: %s (approved %s, baseline %s ok=%s)"
        % (
            result.get("tool_count"),
            result.get("approved_tool_count"),
            result.get("baseline_expected"),
            result.get("baseline_ok"),
        ),
        "db: %s (present %s)" % (result.get("db"), result.get("db_present")),
        "strict: %s" % result.get("strict"),
    ]
    counts = result.get("counts") or {}
    lines.append(
        "changes: %s (added %s, removed %s, renamed %s, modified %s)"
        % (
            counts.get("changes"),
            counts.get("added"),
            counts.get("removed"),
            counts.get("renamed"),
            counts.get("modified"),
        )
    )
    drift = result.get("drift") or {}
    for name in drift.get("added") or []:
        lines.append("  [+] added %s" % name)
    for name in drift.get("removed") or []:
        lines.append("  [-] removed %s" % name)
    for item in drift.get("renamed") or []:
        lines.append("  [~] renamed %s -> %s" % (item.get("old_name"), item.get("name")))
    for item in drift.get("modified") or []:
        lines.append(
            "  [~] %s %s (%s)"
            % (item.get("kind"), item.get("name"), ",".join(item.get("fields") or []))
        )
    for reason in result.get("reasons") or []:
        lines.append("reason: %s" % reason)
    if result.get("error"):
        lines.append("error: %s" % result["error"])
    if result.get("status_file"):
        lines.append("status_file: %s" % result["status_file"])
    if result.get("status_file_error"):
        lines.append("status_file_error: %s" % result["status_file_error"])
    return "\n".join(lines)


def format_status(payload: dict) -> str:
    counts = payload.get("counts") or {}
    drift = payload.get("drift") or {}
    lines = [
        "status: %s" % payload.get("status"),
        "ts: %s" % payload.get("ts"),
        "catalog_sha256: %s" % payload.get("catalog_sha256"),
        "manifest_sha: %s" % payload.get("manifest_sha"),
        "approved_manifest_sha: %s" % payload.get("approved_manifest_sha"),
        "tools: %s (approved %s, baseline ok=%s)"
        % (
            payload.get("tool_count"),
            payload.get("approved_tool_count"),
            payload.get("baseline_ok"),
        ),
        "db_present: %s" % payload.get("db_present"),
        "changes: %s" % counts.get("changes"),
    ]
    if drift.get("changed"):
        lines.append(
            "drift: added=%s removed=%s renamed=%s modified=%s"
            % (
                counts.get("added"),
                counts.get("removed"),
                counts.get("renamed"),
                counts.get("modified"),
            )
        )
    for reason in payload.get("reasons") or []:
        lines.append("reason: %s" % reason)
    if payload.get("error"):
        lines.append("error: %s" % payload["error"])
    return "\n".join(lines)


def _build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--catalog", default=str(DEFAULT_CATALOG))
    common.add_argument("--db", default=str(DEFAULT_DB))
    common.add_argument("--status-file", default=str(DEFAULT_STATUS))

    parser = argparse.ArgumentParser(
        prog="gama_manifest_guard.py",
        description="Compare TOOL_CATALOG.json with the approved tool manifest.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    check = sub.add_parser(
        "check", parents=[common], help="classify catalog vs approved manifest"
    )
    check.add_argument("--strict", action="store_true")
    check.add_argument("--json", action="store_true")
    check.add_argument("--startup", action="store_true")
    check.add_argument("--baseline", type=int, default=BASELINE_TOOL_COUNT)

    status = sub.add_parser(
        "status", parents=[common], help="read manifest_status.json"
    )
    status.add_argument("--json", action="store_true")
    return parser


def main(argv=None) -> int:
    args = _build_parser().parse_args(argv)

    if args.command == "status":
        payload = read_status(args.status_file)
        if payload is None:
            print("status: unavailable (%s)" % args.status_file)
            return EXIT_ERROR
        if args.json:
            print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
        else:
            print(format_status(payload))
        return EXIT_OK

    try:
        result = check_catalog(
            args.catalog,
            args.db,
            baseline=args.baseline,
            strict=args.strict,
            write_status_file=args.startup,
            status_path=args.status_file,
        )
    except Exception as exc:
        print("error: %s: %s" % (type(exc).__name__, exc), file=sys.stderr)
        return EXIT_OK if (args.startup and not args.strict) else EXIT_ERROR

    if args.json:
        print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    else:
        print(format_result(result))
    return exit_code(result, startup=args.startup)


if __name__ == "__main__":
    sys.exit(main())
