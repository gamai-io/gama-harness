# -*- coding: utf-8 -*-
"""Canonical GAMACODE feature/capability registry (pure data, no side effects).

The registry only describes features and defaults; it never enables a tool or
changes permission checks.
"""
from __future__ import annotations

import argparse
import json
import sys

REGISTRY_VERSION = 1

# status: stable | experimental | disabled
FEATURES = (
    {"id": "prompt_snapshot", "status": "stable", "default": True,
     "env": "GAMA_PROMPT_SNAPSHOT", "description": "Per-session leading system prefix snapshot."},
    {"id": "safe_mode", "status": "stable", "default": False,
     "env": "GAMA_SAFE_MODE", "description": "CLI --safe-mode disables plugins/hooks/extra MCP/skills/memory/rules."},
    {"id": "plugin_validate_strict", "status": "stable", "default": False,
     "env": "", "description": "gama-plugin validate/check --strict treats warnings as errors."},
    {"id": "plugin_details", "status": "stable", "default": False,
     "env": "", "description": "gama-plugin details static inventory + heuristic token cost."},
    {"id": "hooks_on_failure_block", "status": "stable", "default": False,
     "env": "", "description": "plugin.json hook on_failure:block fails closed."},
    {"id": "hooks_agent_id", "status": "stable", "default": True,
     "env": "GAMA_AGENT_ID", "description": "Hook payload includes server-derived agent_id."},
    {"id": "headless_budget", "status": "stable", "default": False,
     "env": "", "description": "gama-harness run --max-budget-usd per-request cap."},
    {"id": "headless_fallback_model", "status": "stable", "default": False,
     "env": "", "description": "gama-harness run --fallback-model per-request fallback."},
    {"id": "headless_disabled_tools", "status": "stable", "default": False,
     "env": "", "description": "gama-harness run --disabled-tools server allowlist."},
    {"id": "headless_list_tools", "status": "stable", "default": False,
     "env": "", "description": "gama-harness run --list-tools discovery."},
    {"id": "unified_doctor", "status": "stable", "default": False,
     "env": "", "description": "gama-harness doctor / gama-doctor unified checks."},
    {"id": "agents_cli", "status": "stable", "default": False,
     "env": "", "description": "gama-agents list/logs/attach/wait/stop over existing HTTP routes."},
    {"id": "goal_loop", "status": "stable", "default": False,
     "env": "GAMA_GOALS_DIR", "description": "gama-goal budgeted goal loop with independent verifier."},
    {"id": "oracle", "status": "stable", "default": False,
     "env": "GAMA_ORACLE_LEDGER", "description": "gama-oracle read-only second opinion + usage ledger."},
    {"id": "json_schema", "status": "stable", "default": False,
     "env": "", "description": "gama-harness run --json-schema validation with retries."},
    {"id": "branch_summary", "status": "stable", "default": False,
     "env": "", "description": "gama_session_tree.summarize_branch with secret redaction."},
    {"id": "markdown_checks", "status": "stable", "default": False,
     "env": "", "description": "gama-checks .gama/checks/*.md over diff."},
    {"id": "missions_lite", "status": "stable", "default": False,
     "env": "GAMA_MISSIONS_DIR", "description": "Mission state + fix items appended on failed validation (max rounds)."},
    {"id": "artifact_envelope", "status": "stable", "default": False,
     "env": "GAMA_ARTIFACTS_DIR", "description": "Content-addressed artifact envelope with sha256 verify and 0600 storage."},
    {"id": "recipes_subrecipes_scheduled", "status": "stable", "default": False,
     "env": "GAMA_RECIPES_DIR", "description": "Recipes sub-recipe steps (depth/cycle guards) + cron schedule_spec."},
    {"id": "guardian_preflight", "status": "experimental", "default": False,
     "env": "GAMA_GUARDIAN", "description": "Opt-in deterministic preflight evaluator; only tightens permission decisions."},
)

_BY_ID = {f["id"]: dict(f) for f in FEATURES}


def list_features(status=None, include_disabled=True):
    out = []
    for f in FEATURES:
        if not include_disabled and f.get("status") == "disabled":
            continue
        if status and str(f.get("status")) != str(status):
            continue
        out.append(dict(f))
    return out


def get_feature(feature_id):
    f = _BY_ID.get(str(feature_id or ""))
    return dict(f) if f else None


def registry(include_disabled=True):
    feats = list_features(include_disabled=include_disabled)
    return {"version": REGISTRY_VERSION, "count": len(feats), "features": feats}


def main(argv=None):
    ap = argparse.ArgumentParser(prog="gama-features",
                                 description="GAMACODE capability/feature registry (read-only)")
    ap.add_argument("status", nargs="?", default=None, choices=["stable", "experimental", "disabled"])
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--public", action="store_true", help="omit disabled entries")
    args = ap.parse_args(argv)
    feats = list_features(status=args.status, include_disabled=not args.public)
    if args.json:
        print(json.dumps({"version": REGISTRY_VERSION, "count": len(feats), "features": feats},
                         ensure_ascii=False, indent=2))
    else:
        for f in feats:
            print("%-26s %-12s default=%-5s %s" % (
                f["id"], f["status"], str(bool(f.get("default"))).lower(), f["description"]))
        print("total=%d" % len(feats))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
