#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Startup-safe GAMA guard v1.

Runs ``gama_manifest_guard.py check --startup`` (non-strict) and collects the
policy and approval store status into one atomically written status file
(``startup_guard.json``). The guard is observation-only: it never imports the
live harness, never changes the policy or approval store, and never blocks
startup unless ``--strict`` is requested explicitly.

Classification:

    ok    every component is healthy
    warn  at least one non-fatal warning (manifest drift/missing, policy
          missing/invalid, approval store error)
    error the manifest check failed hard or a component could not be read

Exit codes:

    0  always without ``--strict``; with ``--strict`` when status is ``ok``
    1  ``--strict`` and status is ``error``
    2  ``--strict`` and warnings are present (status ``warn``)

CLI:
    python3 gama_startup_guard.py [--strict] [--json] [--out PATH] [paths...]

``--out`` is an alias for ``--status-file`` provided for the systemd
``ExecStartPre`` drop-in; when both are given ``--out`` wins.
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
import pathlib
import sqlite3
import subprocess
import sys
import tempfile
import time

GUARD_VERSION = "startup-guard-v1"
STATUS_VERSION = "startup-guard-status-v1"

ROOT = pathlib.Path(__file__).resolve().parent
DEFAULT_STATUS = ROOT / "startup_guard.json"
DEFAULT_MANIFEST_GUARD = ROOT / "gama_manifest_guard.py"
DEFAULT_MANIFEST_CATALOG = ROOT / "TOOL_CATALOG.json"
DEFAULT_MANIFEST_DB = ROOT / "_tool_manifest.db"
DEFAULT_MANIFEST_STATUS = ROOT / "manifest_status.json"
DEFAULT_MANIFEST_TIMEOUT = 30.0

MANIFEST_CLASSES = ("approved", "drift", "missing", "error")
_STATUS = ("ok", "warn", "error")

WARNING_POLICY_MISSING = "policy_missing"
WARNING_POLICY_INVALID = "policy_invalid"
WARNING_MANIFEST_DRIFT = "manifest_drift"
WARNING_MANIFEST_MISSING = "manifest_missing"
WARNING_MANIFEST_ERROR = "manifest_error"
WARNING_APPROVAL_ERROR = "approval_error"


def sha256_file(path) -> str:
    digest = hashlib.sha256()
    with open(os.fspath(path), "rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _iso(ts) -> str:
    value = datetime.datetime.fromtimestamp(float(ts), datetime.timezone.utc)
    return value.isoformat().replace("+00:00", "Z")


def _policy_path(path=None) -> pathlib.Path:
    return pathlib.Path(
        os.fspath(path or os.environ.get("GAMA_POLICY_FILE", str(ROOT / "gama_policy.json")))
    )


def _approval_path(path=None) -> pathlib.Path:
    return pathlib.Path(
        os.fspath(path or os.environ.get("GAMA_APPROVAL_DB", str(ROOT / "_approvals.db")))
    )


def policy_status(path=None) -> dict:
    target = _policy_path(path)
    result = {
        "status": "missing",
        "present": False,
        "path": str(target),
        "sha256": None,
        "version": None,
        "default": None,
        "rules": 0,
        "error": None,
    }
    try:
        result["sha256"] = sha256_file(target)
    except OSError as exc:
        result["error"] = "cannot read policy: %s" % exc
        return result
    result["present"] = True
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        result["status"] = "invalid"
        result["error"] = "invalid policy: %s" % exc
        return result
    if not isinstance(data, dict):
        result["status"] = "invalid"
        result["error"] = "invalid policy: root is not an object"
        return result
    rules = data.get("rules")
    result["rules"] = len(rules) if isinstance(rules, list) else 0
    result["version"] = data.get("version")
    result["default"] = data.get("default")
    result["status"] = "ok"
    return result


def approval_status(path=None) -> dict:
    target = _approval_path(path)
    result = {
        "status": "absent",
        "present": False,
        "path": str(target),
        "readable": False,
        "total": 0,
        "pending": 0,
        "approved": 0,
        "denied": 0,
        "expired": 0,
        "consumed": 0,
        "other": 0,
        "error": None,
    }
    if not target.is_file():
        return result
    result["present"] = True
    try:
        con = sqlite3.connect(target.resolve().as_uri() + "?mode=ro", uri=True, timeout=5)
    except sqlite3.Error as exc:
        result["status"] = "error"
        result["error"] = "cannot open approval store: %s" % exc
        return result
    try:
        rows = con.execute(
            "SELECT status, COUNT(*) AS n FROM approvals GROUP BY status"
        ).fetchall()
    except sqlite3.Error as exc:
        result["status"] = "error"
        result["error"] = "cannot read approval store: %s" % exc
        return result
    finally:
        try:
            con.close()
        except sqlite3.Error:
            pass
    counts = {
        "pending": 0,
        "approved": 0,
        "denied": 0,
        "expired": 0,
        "consumed": 0,
        "other": 0,
    }
    for status, number in rows:
        key = str(status or "").strip().lower()
        if key in counts and key != "other":
            counts[key] = int(number or 0)
        else:
            counts["other"] += int(number or 0)
    result.update(counts)
    result["total"] = sum(counts.values())
    result["readable"] = True
    result["status"] = "ok"
    return result


def manifest_status(
    guard=DEFAULT_MANIFEST_GUARD,
    catalog=DEFAULT_MANIFEST_CATALOG,
    db=DEFAULT_MANIFEST_DB,
    status_file=DEFAULT_MANIFEST_STATUS,
    baseline=None,
    timeout=DEFAULT_MANIFEST_TIMEOUT,
) -> dict:
    guard = pathlib.Path(os.fspath(guard))
    result = {
        "status": "error",
        "exit_code": None,
        "catalog": str(catalog),
        "catalog_sha256": None,
        "db": str(db),
        "db_present": pathlib.Path(os.fspath(db)).is_file(),
        "manifest_sha": None,
        "approved_manifest_sha": None,
        "tool_count": None,
        "approved_tool_count": None,
        "baseline_ok": None,
        "counts": None,
        "drift": None,
        "reasons": [],
        "error": None,
        "guard": str(guard),
        "status_file": str(status_file),
    }
    if not guard.is_file():
        result["error"] = "manifest guard not found: %s" % guard
        result["reasons"].append("guard_missing")
        return result
    cmd = [
        sys.executable,
        str(guard),
        "check",
        "--startup",
        "--json",
        "--catalog",
        str(catalog),
        "--db",
        str(db),
        "--status-file",
        str(status_file),
    ]
    if baseline is not None:
        cmd.extend(["--baseline", str(int(baseline))])
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(guard.parent),
            text=True,
            capture_output=True,
            timeout=float(timeout),
        )
    except subprocess.TimeoutExpired:
        result["error"] = "manifest guard timed out after %ss" % timeout
        result["reasons"].append("guard_timeout")
        return result
    except Exception as exc:
        result["error"] = "manifest guard failed: %s: %s" % (type(exc).__name__, exc)
        result["reasons"].append("guard_failed")
        return result
    result["exit_code"] = proc.returncode
    try:
        payload = json.loads(proc.stdout)
    except (TypeError, ValueError):
        detail = (proc.stderr or proc.stdout or "").strip()
        result["error"] = "manifest guard returned no JSON: %s" % (detail[:500] or "empty")
        result["reasons"].append("guard_no_json")
        return result
    if not isinstance(payload, dict):
        result["error"] = "manifest guard returned a non-object payload"
        result["reasons"].append("guard_bad_payload")
        return result
    status = str(payload.get("status") or "")
    result["status"] = status if status in MANIFEST_CLASSES else "error"
    for key in (
        "catalog",
        "catalog_sha256",
        "db",
        "db_present",
        "manifest_sha",
        "approved_manifest_sha",
        "tool_count",
        "approved_tool_count",
        "baseline_ok",
        "counts",
        "drift",
        "reasons",
        "error",
    ):
        if key in payload:
            result[key] = payload[key]
    return result


def _warnings(policy: dict, approval: dict, manifest: dict) -> list[str]:
    warnings = []
    if policy.get("status") == "missing":
        warnings.append(WARNING_POLICY_MISSING)
    elif policy.get("status") == "invalid":
        warnings.append(WARNING_POLICY_INVALID)
    if manifest.get("status") == "drift":
        warnings.append(WARNING_MANIFEST_DRIFT)
    elif manifest.get("status") == "missing":
        warnings.append(WARNING_MANIFEST_MISSING)
    elif manifest.get("status") == "error":
        warnings.append(WARNING_MANIFEST_ERROR)
    if approval.get("status") == "error":
        warnings.append(WARNING_APPROVAL_ERROR)
    return warnings


def _overall(policy: dict, approval: dict, manifest: dict, warnings: list[str]) -> str:
    hard = (
        manifest.get("status") == "error"
        or policy.get("status") == "invalid"
        or approval.get("status") == "error"
    )
    if hard:
        return "error"
    return "warn" if warnings else "ok"


def run_startup_guard(
    *,
    policy=None,
    approval_db=None,
    manifest_guard=DEFAULT_MANIFEST_GUARD,
    manifest_catalog=DEFAULT_MANIFEST_CATALOG,
    manifest_db=DEFAULT_MANIFEST_DB,
    manifest_status_file=DEFAULT_MANIFEST_STATUS,
    manifest_baseline=None,
    manifest_timeout=DEFAULT_MANIFEST_TIMEOUT,
    strict=False,
    status_path=DEFAULT_STATUS,
    write_status_file=True,
    now=None,
) -> dict:
    ts = time.time() if now is None else float(now)
    pol = policy_status(policy)
    appr = approval_status(approval_db)
    man = manifest_status(
        guard=manifest_guard,
        catalog=manifest_catalog,
        db=manifest_db,
        status_file=manifest_status_file,
        baseline=manifest_baseline,
        timeout=manifest_timeout,
    )
    warnings = _warnings(pol, appr, man)
    result = {
        "version": STATUS_VERSION,
        "guard": GUARD_VERSION,
        "ts": _iso(ts),
        "ts_unix": round(ts, 3),
        "pid": os.getpid(),
        "strict": bool(strict),
        "status": _overall(pol, appr, man, warnings),
        "warnings": warnings,
        "policy": pol,
        "approval": appr,
        "manifest": man,
        "status_file": None,
        "status_file_error": None,
    }
    if write_status_file:
        try:
            result["status_file"] = write_status(result, status_path)
        except Exception as exc:
            result["status_file"] = str(pathlib.Path(os.fspath(status_path)))
            result["status_file_error"] = "%s: %s" % (type(exc).__name__, exc)
    return result


def write_status(result: dict, status_path=DEFAULT_STATUS) -> str:
    status_path = pathlib.Path(os.fspath(status_path))
    status_path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(result, ensure_ascii=False, sort_keys=True, indent=2, default=str)
    fd, temp_name = tempfile.mkstemp(
        prefix=".startup_guard.", suffix=".tmp", dir=str(status_path.parent)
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


def read_status(status_path=DEFAULT_STATUS) -> dict | None:
    try:
        data = json.loads(pathlib.Path(os.fspath(status_path)).read_text("utf-8"))
    except (OSError, ValueError, TypeError):
        return None
    if not isinstance(data, dict) or data.get("version") != STATUS_VERSION:
        return None
    if data.get("status") not in _STATUS:
        return None
    if not isinstance(data.get("warnings"), list):
        return None
    return data


def exit_code(result: dict, *, strict=None) -> int:
    if strict is None:
        strict = bool(result.get("strict"))
    if not strict:
        return 0
    if result.get("status") == "error":
        return 1
    if result.get("warnings"):
        return 2
    return 0


def format_result(result: dict) -> str:
    lines = [
        "status: %s" % result.get("status"),
        "ts: %s" % result.get("ts"),
        "pid: %s" % result.get("pid"),
        "strict: %s" % result.get("strict"),
    ]
    warnings = result.get("warnings") or []
    lines.append("warnings: %s" % (", ".join(warnings) if warnings else "none"))
    policy = result.get("policy") or {}
    lines.append(
        "policy: %s (%s, rules=%s)"
        % (policy.get("status"), policy.get("path"), policy.get("rules"))
    )
    approval = result.get("approval") or {}
    lines.append(
        "approval: %s (pending=%s approved=%s total=%s)"
        % (
            approval.get("status"),
            approval.get("pending"),
            approval.get("approved"),
            approval.get("total"),
        )
    )
    manifest = result.get("manifest") or {}
    lines.append(
        "manifest: %s (tools=%s approved=%s baseline_ok=%s)"
        % (
            manifest.get("status"),
            manifest.get("tool_count"),
            manifest.get("approved_tool_count"),
            manifest.get("baseline_ok"),
        )
    )
    if manifest.get("error"):
        lines.append("manifest_error: %s" % manifest["error"])
    if result.get("status_file"):
        lines.append("status_file: %s" % result["status_file"])
    if result.get("status_file_error"):
        lines.append("status_file_error: %s" % result["status_file_error"])
    return "\n".join(lines)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="gama_startup_guard.py",
        description="Collect policy, approval and manifest status for startup.",
    )
    parser.add_argument("--strict", action="store_true")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--status-file", default=str(DEFAULT_STATUS))
    parser.add_argument(
        "--out",
        default=None,
        help="Alias for --status-file (wins when both are supplied).",
    )
    parser.add_argument("--policy", default=None)
    parser.add_argument("--approval-db", default=None)
    parser.add_argument("--manifest-guard", default=str(DEFAULT_MANIFEST_GUARD))
    parser.add_argument("--manifest-catalog", default=str(DEFAULT_MANIFEST_CATALOG))
    parser.add_argument("--manifest-db", default=str(DEFAULT_MANIFEST_DB))
    parser.add_argument("--manifest-status-file", default=str(DEFAULT_MANIFEST_STATUS))
    parser.add_argument("--manifest-baseline", type=int, default=None)
    parser.add_argument(
        "--manifest-timeout", type=float, default=DEFAULT_MANIFEST_TIMEOUT
    )
    return parser


def main(argv=None) -> int:
    args = _build_parser().parse_args(argv)
    status_path = args.out if args.out is not None else args.status_file
    try:
        result = run_startup_guard(
            policy=args.policy,
            approval_db=args.approval_db,
            manifest_guard=args.manifest_guard,
            manifest_catalog=args.manifest_catalog,
            manifest_db=args.manifest_db,
            manifest_status_file=args.manifest_status_file,
            manifest_baseline=args.manifest_baseline,
            manifest_timeout=args.manifest_timeout,
            strict=args.strict,
            status_path=status_path,
        )
    except Exception as exc:
        result = {
            "version": STATUS_VERSION,
            "guard": GUARD_VERSION,
            "ts": _iso(time.time()),
            "ts_unix": round(time.time(), 3),
            "pid": os.getpid(),
            "strict": bool(args.strict),
            "status": "error",
            "warnings": ["startup_guard_failed"],
            "policy": {"status": "error", "error": str(exc)},
            "approval": {"status": "error", "error": str(exc)},
            "manifest": {"status": "error", "error": str(exc)},
            "status_file": None,
            "status_file_error": None,
        }
        try:
            result["status_file"] = write_status(result, status_path)
        except Exception as write_exc:
            result["status_file_error"] = "%s: %s" % (
                type(write_exc).__name__,
                write_exc,
            )
    if args.json:
        print(json.dumps(result, ensure_ascii=False, sort_keys=True, default=str))
    else:
        print(format_result(result))
    return exit_code(result, strict=args.strict)


if __name__ == "__main__":
    sys.exit(main())
