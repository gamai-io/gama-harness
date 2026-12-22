"""Observational report for the live shadow journal (v1).

Reads ``_journal.db`` **read-only** and summarises only runs whose ``run_id``
starts with ``shadow-sess-`` (written by ``gama_live_shadow``). The report is
metadata-only: tool names, counts, ok/error, timing percentiles and hashes.
Raw arguments, raw outputs and stored error messages are never selected or
printed.

The latest local anchor status is obtained through
``gama_journal_anchor.verify`` with a temporary read-only ``gama_journal._conn``
so the journal is not modified. Remote anchor verification is opt-in
(``--remote``) and fail-soft: a broken remote produces a warning, never a
failed report.

CLI::

    python3 gama_shadow_report.py [--days N] [--json] [--remote]
                                  [--db PATH] [--out PATH]

``--out`` writes the JSON report atomically with mode 0600 (used by the
``gama-shadow-report`` systemd oneshot).
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sqlite3
import sys
import time
import uuid
from collections import defaultdict
from datetime import datetime, timezone
from urllib.parse import quote

SCHEMA = "shadow-report-v1"
RUN_PREFIX = "shadow-sess-"
RUN_LIKE = RUN_PREFIX + "%"
DEFAULT_DB_PATH = "/opt/gama-harness/_journal.db"
DEFAULT_OUT_PATH = "/opt/gama-harness/shadow_report.json"
MAX_EXAMPLES = 5
MAX_NAME = 120
MAX_TEXT = 256


def default_db() -> str:
    """Journal path; ``GAMA_JOURNAL_DB`` overrides the module default."""
    return os.environ.get("GAMA_JOURNAL_DB") or DEFAULT_DB_PATH


def _sanitize(value, limit: int = MAX_NAME) -> str:
    """Printable, single-line, length-capped text for safe display."""
    if value is None:
        return ""
    text = "".join(ch if ch.isprintable() else " " for ch in str(value))
    text = " ".join(text.split())
    return text[:limit]


def _iso(ts):
    """Epoch seconds -> UTC ISO-8601 with milliseconds, or ``None``."""
    if ts is None:
        return None
    try:
        ts = float(ts)
    except (TypeError, ValueError):
        return None
    try:
        dt = datetime.fromtimestamp(ts, tz=timezone.utc)
    except (OverflowError, OSError, ValueError):
        return None
    return dt.strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def _percentile(values, p) -> float | None:
    """Nearest-rank percentile (p in 0..100); ``None`` for no values."""
    if not values:
        return None
    ordered = sorted(float(v) for v in values)
    rank = max(1, math.ceil((float(p) / 100.0) * len(ordered)))
    return round(ordered[min(rank, len(ordered)) - 1], 3)


def _connect_ro(path: str) -> sqlite3.Connection:
    """Open ``path`` read-only.

    A URI ``mode=ro`` connection is preferred. Some WAL databases cannot be
    opened that way when the ``-shm`` side-car is absent, so the fallback opens
    normally and sets ``PRAGMA query_only=ON`` (no writes are possible).
    """
    absolute = os.path.abspath(path)
    uri = "file:%s?mode=ro" % quote(absolute, safe="/")
    try:
        con = sqlite3.connect(uri, uri=True, timeout=10.0)
    except sqlite3.OperationalError:
        con = sqlite3.connect(absolute, timeout=10.0)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA query_only=ON")
    return con


def _rows(con, sql, params=()) -> list[dict]:
    return [dict(row) for row in con.execute(sql, params).fetchall()]


def _tool_name(row: dict) -> str:
    name = _sanitize(row.get("name"))
    if name:
        return name
    parts = str(row.get("step_id") or "").split(":")
    if len(parts) >= 3 and parts[0] == "shadow" and parts[1]:
        return _sanitize(parts[1])
    return "(unknown)"


def _empty_report(db_path: str, now: float, days) -> dict:
    return {
        "schema": SCHEMA,
        "generated_at": _iso(now),
        "db": db_path,
        "window": {
            "days": days,
            "since": _iso(now - days * 86400) if days is not None else None,
            "until": _iso(now),
        },
        "totals": {
            "runs": 0, "steps": 0, "ok": 0, "error": 0, "running": 0,
            "first_ts": None, "last_ts": None,
        },
        "timing_ms": {
            "count": 0, "p50": None, "p95": None, "min": None, "max": None,
        },
        "tools": {},
        "metadata": {
            "scope": "all-shadow-rows",
            "rows_total": 0,
            "rows_missing_metadata": 0,
            "fields": {},
            "examples": [],
            "runs_missing_metadata": 0,
            "ok": True,
        },
        "anchor": {
            "available": False,
            "checked": False,
            "run_id": None,
            "ok": None,
            "head": None,
            "anchored_head": None,
            "reason": "no shadow runs",
            "anchored_shadow_runs": 0,
            "unanchored_shadow_runs": 0,
            "latest_anchor_ts": None,
        },
        "warnings": [],
    }


def _anchor_status(db_path: str, latest_run_id, all_run_ids) -> dict:
    """Latest local anchor status for the newest shadow run.

    ``gama_journal_anchor.verify`` is called with a temporary read-only
    ``gama_journal._conn`` replacement so the anchor check cannot create or
    modify journal tables. The original functions are always restored.
    """
    result = {
        "available": False,
        "checked": False,
        "run_id": latest_run_id,
        "ok": None,
        "head": None,
        "anchored_head": None,
        "reason": "",
        "anchored_shadow_runs": None,
        "unanchored_shadow_runs": None,
        "latest_anchor_ts": None,
    }
    try:
        import gama_journal as J
        import gama_journal_anchor as A
    except Exception as exc:  # pragma: no cover - import guard
        result["reason"] = "import error: %s" % type(exc).__name__
        return result
    result["available"] = True
    if not latest_run_id:
        result["reason"] = "no shadow runs"
        return result

    original_conn = J._conn
    original_db = J.DB_PATH

    def _readonly_conn():
        return _connect_ro(db_path)

    J._conn = _readonly_conn
    J.DB_PATH = db_path
    try:
        checked = A.verify(latest_run_id)
        result.update({
            "checked": True,
            "ok": bool(checked.get("ok")),
            "head": checked.get("head"),
            "anchored_head": checked.get("anchored_head"),
            "reason": _sanitize(checked.get("reason"), MAX_TEXT) or "unknown",
        })
    except Exception as exc:
        result.update({
            "checked": False,
            "ok": False,
            "reason": _sanitize("%s: %s" % (type(exc).__name__, exc), MAX_TEXT),
        })
    finally:
        J._conn = original_conn
        J.DB_PATH = original_db

    try:
        records = A.list_anchors()
        anchored = {
            str(record.get("run_id"))
            for record in records
            if str(record.get("run_id") or "").startswith(RUN_PREFIX)
        }
        run_ids = set(all_run_ids or [])
        result["anchored_shadow_runs"] = len(anchored & run_ids)
        result["unanchored_shadow_runs"] = len(run_ids - anchored)
        stamps = [
            record.get("ts") for record in records
            if str(record.get("run_id") or "").startswith(RUN_PREFIX)
            and isinstance(record.get("ts"), (int, float))
        ]
        result["latest_anchor_ts"] = _iso(max(stamps)) if stamps else None
    except Exception as exc:
        result["anchor_log_error"] = type(exc).__name__
        result["anchored_shadow_runs"] = None
        result["unanchored_shadow_runs"] = None
    return result


def _remote_status() -> dict:
    """Opt-in remote anchor verification; never raises."""
    try:
        import gama_anchor_push as P
        checked = P.verify()
    except Exception as exc:
        first = str(exc).splitlines()[0] if str(exc) else ""
        warning = "%s: %s" % (type(exc).__name__, _sanitize(first, 200))
        return {"attempted": True, "ok": False, "warning": warning.strip(": ")}
    return {
        "attempted": True,
        "ok": bool(checked.get("ok")),
        "local_runs": checked.get("local_runs"),
        "remote_runs": checked.get("remote_runs"),
        "missing_remote_count": len(checked.get("missing_remote") or []),
        "mismatch_count": len(checked.get("mismatches") or []),
        "extra_remote_count": len(checked.get("extra_remote") or []),
    }


def collect(db_path=None, days=None, now=None) -> dict:
    """Build the shadow report dict. Never prints raw arguments or outputs."""
    db_path = db_path or default_db()
    now = time.time() if now is None else float(now)
    report = _empty_report(db_path, now, days)
    cutoff = None if days is None else now - float(days) * 86400.0

    if not os.path.exists(db_path):
        report["warnings"].append("journal database not found")
        return report
    try:
        con = _connect_ro(db_path)
    except Exception as exc:
        report["warnings"].append(
            "cannot open journal database: %s" % type(exc).__name__)
        return report

    try:
        tables = {
            row["name"] for row in con.execute(
                "SELECT name FROM sqlite_master WHERE type='table'")
        }
        if "runs" not in tables or "steps" not in tables:
            report["warnings"].append("journal schema missing runs/steps")
            return report
        all_runs = _rows(
            con,
            "SELECT run_id, status, created_at FROM runs"
            " WHERE run_id LIKE ? ORDER BY created_at, run_id",
            (RUN_LIKE,),
        )
        all_steps = _rows(
            con,
            "SELECT run_id, step_id, name, input_hash, ok, ms, created_at,"
            " CASE WHEN error='__running__' THEN 1 ELSE 0 END AS running"
            " FROM steps WHERE run_id LIKE ? ORDER BY created_at, seq, step_id",
            (RUN_LIKE,),
        )
    except Exception as exc:
        report["warnings"].append(
            "cannot read journal: %s" % type(exc).__name__)
        return report
    finally:
        con.close()

    def _in_window(row):
        if cutoff is None:
            return True
        stamp = row.get("created_at")
        return stamp is not None and float(stamp) >= cutoff

    runs = [row for row in all_runs if _in_window(row)]
    steps = [row for row in all_steps if _in_window(row)]
    run_ids = [str(row.get("run_id")) for row in all_runs if row.get("run_id")]

    ok_count = sum(1 for row in steps if int(row.get("ok") or 0) == 1)
    error_count = len(steps) - ok_count
    running_count = sum(1 for row in steps if int(row.get("running") or 0) == 1)

    ms_values = []
    for row in steps:
        value = row.get("ms")
        if value is None:
            continue
        try:
            ms_values.append(float(value))
        except (TypeError, ValueError):
            continue

    stamps = [
        float(row["created_at"]) for row in (steps + runs)
        if row.get("created_at") is not None
    ]
    first_ts = _iso(min(stamps)) if stamps else None
    last_ts = _iso(max(stamps)) if stamps else None

    per_tool = defaultdict(
        lambda: {"steps": 0, "ok": 0, "error": 0, "ms": []})
    for row in steps:
        bucket = per_tool[_tool_name(row)]
        bucket["steps"] += 1
        if int(row.get("ok") or 0) == 1:
            bucket["ok"] += 1
        else:
            bucket["error"] += 1
        value = row.get("ms")
        if value is not None:
            try:
                bucket["ms"].append(float(value))
            except (TypeError, ValueError):
                pass
    tools = {}
    for name, bucket in sorted(
            per_tool.items(), key=lambda item: (-item[1]["steps"], item[0])):
        tools[name] = {
            "steps": bucket["steps"],
            "ok": bucket["ok"],
            "error": bucket["error"],
            "p50_ms": _percentile(bucket["ms"], 50),
            "p95_ms": _percentile(bucket["ms"], 95),
        }

    missing_fields = defaultdict(int)
    missing_rows = 0
    examples = []
    for row in all_steps:
        fields = []
        if not _sanitize(row.get("name")):
            fields.append("name")
        if not str(row.get("input_hash") or ""):
            fields.append("input_hash")
        if row.get("ms") is None:
            fields.append("ms")
        if row.get("created_at") is None:
            fields.append("created_at")
        if not str(row.get("step_id") or "").startswith("shadow:"):
            fields.append("step_id")
        if fields:
            missing_rows += 1
            for field in fields:
                missing_fields[field] += 1
            if len(examples) < MAX_EXAMPLES:
                examples.append(
                    _sanitize(row.get("step_id")) or "(no step_id)")
    runs_missing = sum(
        1 for row in all_runs
        if not row.get("run_id") or row.get("created_at") is None
    )

    latest_run_id = None
    dated_runs = [
        row for row in all_runs
        if row.get("run_id") and row.get("created_at") is not None
    ]
    if dated_runs:
        latest_run_id = str(
            max(dated_runs, key=lambda row: float(row["created_at"]))["run_id"])
    elif all_runs:
        latest_run_id = str(all_runs[-1].get("run_id") or "") or None

    report.update({
        "totals": {
            "runs": len(runs),
            "steps": len(steps),
            "ok": ok_count,
            "error": error_count,
            "running": running_count,
            "first_ts": first_ts,
            "last_ts": last_ts,
        },
        "timing_ms": {
            "count": len(ms_values),
            "p50": _percentile(ms_values, 50),
            "p95": _percentile(ms_values, 95),
            "min": round(min(ms_values), 3) if ms_values else None,
            "max": round(max(ms_values), 3) if ms_values else None,
        },
        "tools": tools,
        "metadata": {
            "scope": "all-shadow-rows",
            "rows_total": len(all_steps),
            "rows_missing_metadata": missing_rows,
            "fields": dict(sorted(missing_fields.items())),
            "examples": examples,
            "runs_missing_metadata": runs_missing,
            "ok": missing_rows == 0 and runs_missing == 0,
        },
        "anchor": _anchor_status(db_path, latest_run_id, run_ids),
    })
    return report


def _fmt_ms(value) -> str:
    return "-" if value is None else ("%.3f" % float(value))


def format_text(report: dict) -> str:
    """Human readable summary (never contains raw args or outputs)."""
    totals = report["totals"]
    timing = report["timing_ms"]
    metadata = report["metadata"]
    anchor = report["anchor"]
    days = report["window"]["days"]
    window = "all time" if days is None else "last %d day(s)" % days
    lines = [
        "SHADOW REPORT (%s)" % report["schema"],
        "window: %s" % window,
        "runs: %d  steps: %d  ok: %d  error: %d  running: %d" % (
            totals["runs"], totals["steps"], totals["ok"],
            totals["error"], totals["running"]),
        "first: %s  last: %s" % (
            totals["first_ts"] or "-", totals["last_ts"] or "-"),
        "p50: %s ms  p95: %s ms  max: %s ms (n=%d)" % (
            _fmt_ms(timing["p50"]), _fmt_ms(timing["p95"]),
            _fmt_ms(timing["max"]), timing["count"]),
        "tools: %d" % len(report["tools"]),
    ]
    for name, info in report["tools"].items():
        lines.append(
            "  %-28s steps=%-6d ok=%-6d err=%-6d p50=%s p95=%s" % (
                name[:28], info["steps"], info["ok"], info["error"],
                _fmt_ms(info["p50_ms"]), _fmt_ms(info["p95_ms"])))
    if metadata["rows_missing_metadata"] or metadata["runs_missing_metadata"]:
        lines.append(
            "missing metadata: %d rows, %d runs (WARNING: must be 0)" % (
                metadata["rows_missing_metadata"],
                metadata["runs_missing_metadata"]))
    else:
        lines.append("missing metadata: 0 rows, 0 runs (OK)")
    if anchor.get("checked"):
        head = (anchor.get("head") or "")[:16] or "-"
        lines.append(
            "anchor: run=%s ok=%s head=%s reason=%s" % (
                anchor.get("run_id"), anchor.get("ok"), head,
                anchor.get("reason")))
    else:
        lines.append("anchor: %s" % (anchor.get("reason") or "unavailable"))
    if "remote" in report:
        remote = report["remote"]
        if remote.get("ok"):
            lines.append("remote anchor: ok")
        else:
            lines.append(
                "remote anchor: WARNING %s"
                % (remote.get("warning") or "verification not ok"))
    for warning in report.get("warnings") or []:
        lines.append("warning: %s" % warning)
    return "\n".join(lines)


def _atomic_write(path: str, text: str) -> None:
    """Write ``text`` atomically with mode 0600."""
    absolute = os.path.abspath(path)
    parent = os.path.dirname(absolute) or "."
    os.makedirs(parent, exist_ok=True)
    tmp = "%s.tmp.%d.%s" % (absolute, os.getpid(), uuid.uuid4().hex[:8])
    data = text.encode("utf-8")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        try:
            os.write(fd, data)
            os.fsync(fd)
        finally:
            os.close(fd)
        os.replace(tmp, absolute)
        os.chmod(absolute, 0o600)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
    try:
        dir_fd = os.open(parent, os.O_RDONLY)
        try:
            os.fsync(dir_fd)
        finally:
            os.close(dir_fd)
    except OSError:
        pass


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Observational shadow journal report (metadata only).")
    parser.add_argument("--days", type=int, default=None,
                        help="only include steps/runs from the last N days")
    parser.add_argument("--json", action="store_true", dest="as_json",
                        help="print the report as JSON")
    parser.add_argument("--remote", action="store_true",
                        help="also verify the remote anchor (fail-soft)")
    parser.add_argument("--db", default=None,
                        help="journal database path (default: %s)"
                             % DEFAULT_DB_PATH)
    parser.add_argument("--out", default=None,
                        help="write the JSON report atomically to this path")
    return parser


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.days is not None and args.days < 0:
        parser.error("--days must be >= 0")
    report = collect(args.db, args.days)
    if args.remote:
        report["remote"] = _remote_status()
    payload = json.dumps(report, ensure_ascii=False, sort_keys=True, indent=2)
    if args.out:
        try:
            _atomic_write(args.out, payload + "\n")
        except Exception as exc:
            print("error: cannot write report: %s" % type(exc).__name__,
                  file=sys.stderr)
            return 1
    if args.as_json:
        print(payload)
    else:
        print(format_text(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
