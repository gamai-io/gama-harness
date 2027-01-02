#!/usr/bin/env python3
"""Adapter for the local terminal-style coding slice (stdlib only).

This is a small local wrapper around benchmarks/gamacode_bench.py for the
`terminal-coding-slice-v1` tasks file. It is NOT the official Terminal-Bench
harness and makes no leaderboard claim. Offline `--dry-run` / `--list` validate
the slice and emit a JSON manifest summary without any network access; `--run`
forwards execution arguments to gamacode_bench.main with `--tasks <slice>`.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import gamacode_bench as gb  # noqa: E402

DEFAULT_SLICE = HERE / "terminal_bench_slice.json"
LIMITS = "local terminal-style coding slice; not official Terminal-Bench"
SCHEMA_VERSION = 1


def _sha256_file(path):
    h = hashlib.sha256()
    with open(str(path), "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def manifest_summary(tasks_path):
    """Validate the slice JSON via gamacode_bench and return an offline summary."""
    p = pathlib.Path(tasks_path)
    tasks = gb._load_tasks(p)
    suite = gb._load_suite(p)
    return {
        "schema_version": SCHEMA_VERSION,
        "mode": "dry-run",
        "suite": suite,
        "description": "local terminal-style coding slice, NOT official Terminal-Bench",
        "count": len(tasks),
        "tasks": [
            {
                "id": str(t["id"]),
                "title": str(t.get("title") or ""),
                "test_cmd": [str(x) for x in t["test_cmd"]],
            }
            for t in tasks
        ],
        "sha256": _sha256_file(p),
        "limits": LIMITS,
    }


def build_forward_argv(args, tasks_path, unknown=None):
    """Build a safe argv list for gamacode_bench.main (no shell involvement)."""
    argv = ["--tasks", str(tasks_path)]
    if args.only:
        argv += ["--only", str(args.only)]
    if args.url is not None:
        argv += ["--url", str(args.url)]
    if args.token is not None and args.token != "":
        argv += ["--token", str(args.token)]
    if args.model is not None and args.model != "":
        argv += ["--model", str(args.model)]
    if args.tool_mode is not None:
        argv += ["--tool-mode", str(args.tool_mode)]
    if args.permission_mode is not None:
        argv += ["--permission-mode", str(args.permission_mode)]
    if args.timeout is not None:
        argv += ["--timeout", str(args.timeout)]
    if args.test_timeout is not None:
        argv += ["--test-timeout", str(args.test_timeout)]
    if args.out:
        argv += ["--out", str(args.out)]
    if args.sanitize_out:
        argv.append("--sanitize-out")
    if args.keep:
        argv.append("--keep")
    if args.shared_dir:
        argv.append("--shared-dir")
    if args.allow_remote_insecure:
        argv.append("--allow-remote-insecure")
    if args.require_health is True:
        argv.append("--require-health")
    elif args.require_health is False:
        argv.append("--no-require-health")
    if args.json:
        argv.append("--json")
    if args.list:
        argv.append("--list")
    if unknown:
        argv += [str(x) for x in unknown]
    return argv


def _build_parser():
    ap = argparse.ArgumentParser(
        description="Local terminal-style coding slice adapter "
                    "(NOT official Terminal-Bench; dry-run is offline)")
    ap.add_argument("--tasks", default=str(DEFAULT_SLICE),
                    help="path to slice tasks JSON")
    ap.add_argument("--dry-run", action="store_true",
                    help="validate slice and emit offline JSON manifest summary")
    ap.add_argument("--list", action="store_true",
                    help="same as --dry-run (JSON manifest summary); with --run, forwards to bench --list")
    ap.add_argument("--run", action="store_true",
                    help="forward to gamacode_bench.main with --tasks <slice>")
    ap.add_argument("--only", default="")
    ap.add_argument("--url", default=None)
    ap.add_argument("--token", default=None)
    ap.add_argument("--model", default=None)
    ap.add_argument("--tool-mode", default=None)
    ap.add_argument("--permission-mode", default=None)
    ap.add_argument("--timeout", type=float, default=None)
    ap.add_argument("--test-timeout", type=float, default=None)
    ap.add_argument("--out", default="")
    ap.add_argument("--sanitize-out", action="store_true")
    ap.add_argument("--keep", action="store_true")
    ap.add_argument("--shared-dir", action="store_true")
    ap.add_argument("--allow-remote-insecure", action="store_true")
    ap.add_argument("--require-health", action=argparse.BooleanOptionalAction, default=None)
    ap.add_argument("--json", action="store_true")
    return ap


def main(argv=None):
    raw = list(sys.argv[1:] if argv is None else argv)
    args, unknown = _build_parser().parse_known_args(raw)
    if args.run and args.dry_run:
        print("TERMINAL ADAPTER ERROR: choose either --run or --dry-run", file=sys.stderr)
        return 2
    try:
        if args.run:
            if unknown:
                # Forward unknown args only if the bench parser can validate them.
                pass
            fwd = build_forward_argv(args, args.tasks, unknown)
            print("LIMITS: %s" % LIMITS, file=sys.stderr)
            return int(gb.main(fwd) or 0)
        if unknown:
            print("TERMINAL ADAPTER ERROR: unknown arguments: %s" % " ".join(unknown),
                  file=sys.stderr)
            return 2
        summary = manifest_summary(args.tasks)
        if args.list:
            summary["mode"] = "list"
        sys.stdout.write(json.dumps(summary, ensure_ascii=False, indent=2) + "\n")
        return 0
    except (gb.BenchError, OSError, ValueError) as exc:
        print("TERMINAL ADAPTER ERROR: %s" % exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
