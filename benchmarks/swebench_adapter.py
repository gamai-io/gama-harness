#!/usr/bin/env python3
"""Offline dry-run adapter for the SWE-bench Verified mini20 subset (stdlib only).

This is an offline/dry-run increment only: it validates the local manifest and
emits a deterministic report about which instances would be prepared. It does
not clone repositories, call a harness or run tests. A live run and grader are
future work, and any old internal SWE-bench numbers are historical only and
must not be compared to this dry-run report.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
DEFAULT_MANIFEST = HERE / "swebench_verified_mini20.json"
SUITE = "swebench-verified-mini20"
SCHEMA_VERSION = 1
LIMITS = "offline dry-run only; not a leaderboard"

REQUIRED_STRING_FIELDS = ("instance_id", "repo", "base_commit", "problem_statement", "test_patch", "patch")
REQUIRED_LIST_FIELDS = ("FAIL_TO_PASS", "PASS_TO_PASS")
ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,199}$")


class ManifestError(ValueError):
    """Invalid SWE-bench manifest or adapter usage."""


def _validate_instance_id(instance_id):
    if not isinstance(instance_id, str):
        raise ManifestError("instance_id must be a string")
    if not instance_id or instance_id != instance_id.strip():
        raise ManifestError("instance_id must be non-empty without surrounding whitespace: %r" % (instance_id,))
    if ".." in instance_id or "/" in instance_id or "\\" in instance_id:
        raise ManifestError("unsafe instance_id: %r" % (instance_id,))
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in instance_id):
        raise ManifestError("unsafe instance_id: %r" % (instance_id,))
    if not ID_RE.match(instance_id):
        raise ManifestError("unsafe instance_id: %r" % (instance_id,))
    return instance_id


def _validate_instances(instances):
    if not isinstance(instances, list) or not instances:
        raise ManifestError("manifest must contain a non-empty instances list")
    seen = set()
    for idx, inst in enumerate(instances):
        if not isinstance(inst, dict):
            raise ManifestError("instance %d must be an object" % idx)
        for field in REQUIRED_STRING_FIELDS:
            if field not in inst:
                raise ManifestError("instance %d missing required field %s" % (idx, field))
            if not isinstance(inst[field], str):
                raise ManifestError("instance %d field %s must be a string" % (idx, field))
            if not inst[field].strip():
                raise ManifestError("instance %d field %s must be non-empty" % (idx, field))
        iid = _validate_instance_id(inst["instance_id"])
        if iid in seen:
            raise ManifestError("duplicate instance_id: %r" % (iid,))
        seen.add(iid)
        for field in REQUIRED_LIST_FIELDS:
            if field not in inst:
                raise ManifestError("instance %s missing required field %s" % (iid, field))
            value = inst[field]
            if not isinstance(value, list):
                raise ManifestError("instance %s field %s must be a list" % (iid, field))
            if any(not isinstance(item, str) for item in value):
                raise ManifestError("instance %s field %s must contain strings" % (iid, field))
        if not inst["FAIL_TO_PASS"]:
            raise ManifestError("instance %s FAIL_TO_PASS must be non-empty" % iid)
    return instances


def _load_manifest_data(path):
    p = pathlib.Path(path)
    try:
        with open(str(p), "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except OSError as exc:
        raise ManifestError("cannot read manifest %s: %s" % (p, exc))
    except json.JSONDecodeError as exc:
        raise ManifestError("manifest is not valid JSON: %s" % (exc,))
    if isinstance(data, dict):
        meta = data
        instances = data.get("instances")
    elif isinstance(data, list):
        meta = {"dataset": None, "split": None}
        instances = data
    else:
        raise ManifestError("manifest must be a JSON object or instances list")
    return meta, _validate_instances(instances)


def load_manifest(path):
    """Load and validate a manifest, returning its list of instances."""
    _meta, instances = _load_manifest_data(path)
    return instances


def build_prompt(instance):
    """Deterministic prompt with only public task fields (no hidden tests/solution)."""
    repo = instance["repo"]
    base_commit = instance["base_commit"]
    problem = instance["problem_statement"]
    return (
        "You are fixing a real repository issue.\n\n"
        "Repository: {repo}\n"
        "Base commit: {base_commit}\n\n"
        "Problem statement:\n{problem}\n\n"
        "Make the minimal code change to resolve the issue in the repository at the "
        "base commit. Do not inspect or alter hidden tests. When done, summarize the change."
    ).format(repo=repo, base_commit=base_commit, problem=problem)


def _parse_only(only):
    if only is None:
        return None
    if isinstance(only, str):
        items = [x.strip() for x in only.split(",") if x.strip()]
    else:
        items = [str(x).strip() for x in only if str(x).strip()]
    return sorted(set(items))


def dry_run_report(source, only=None):
    """Return a JSON-able deterministic offline dry-run report.

    `source` may be a manifest path, a manifest dict, or an instances list.
    """
    if isinstance(source, (str, pathlib.Path)):
        manifest, instances = _load_manifest_data(source)
    elif isinstance(source, dict):
        manifest = source
        instances = _validate_instances(source.get("instances"))
    elif isinstance(source, list):
        manifest = {"dataset": None, "split": None}
        instances = _validate_instances(source)
    else:
        raise ManifestError("dry_run_report requires path, dict, or instances list")
    wanted = _parse_only(only)
    if wanted is not None:
        by_id = {inst["instance_id"]: inst for inst in instances}
        unknown = [x for x in wanted if x not in by_id]
        if unknown:
            raise ManifestError("unknown instance_id(s): %s" % ", ".join(unknown))
        selected = [inst for inst in instances if inst["instance_id"] in set(wanted)]
    else:
        selected = list(instances)
    ids = sorted(inst["instance_id"] for inst in selected)
    ids_hash = hashlib.sha256(json.dumps(ids).encode("utf-8")).hexdigest()
    rows = []
    for inst in selected:
        rows.append({
            "instance_id": inst["instance_id"],
            "repo": inst["repo"],
            "base_commit": inst["base_commit"],
            "f2p_count": len(inst["FAIL_TO_PASS"]),
            "p2p_count": len(inst["PASS_TO_PASS"]),
            "hidden_fields_excluded": True,
        })
    return {
        "schema_version": SCHEMA_VERSION,
        "suite": SUITE,
        "mode": "dry-run",
        "dataset": manifest.get("dataset"),
        "split": manifest.get("split"),
        "count": len(rows),
        "instance_ids_sha256": ids_hash,
        "instances": rows,
        "limits": LIMITS,
    }


def main(argv=None):
    ap = argparse.ArgumentParser(
        description="Offline dry-run adapter for the SWE-bench Verified mini20 manifest")
    ap.add_argument("--manifest", default=str(DEFAULT_MANIFEST),
                    help="path to manifest JSON (default: benchmarks/swebench_verified_mini20.json)")
    ap.add_argument("--dry-run", action="store_true", help="emit the offline dry-run report")
    ap.add_argument("--only", default="", help="comma-separated instance_ids to include")
    ap.add_argument("--out", default="", help="write JSON report to this path instead of stdout")
    ap.add_argument("--list", action="store_true", help="list instance_ids and exit")
    ap.add_argument("--json", action="store_true", help="emit JSON output for --list")
    args = ap.parse_args(argv)
    try:
        instances = load_manifest(args.manifest)
        if args.list:
            ids = [inst["instance_id"] for inst in instances]
            if args.json:
                print(json.dumps({"instance_ids": ids}, ensure_ascii=False))
            else:
                for iid in ids:
                    print(iid)
            return 0
        if not args.dry_run:
            raise ManifestError("only --dry-run and --list are supported (live run/grader is future work)")
        report = dry_run_report(args.manifest, only=args.only or None)
        text = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
        if args.out:
            out = pathlib.Path(args.out)
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(text, encoding="utf-8")
        else:
            sys.stdout.write(text)
        return 0
    except (ManifestError, OSError, ValueError) as exc:
        print("SWEBENCH ADAPTER ERROR: %s" % exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
