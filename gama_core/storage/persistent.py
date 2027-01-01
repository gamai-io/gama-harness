"""Small, dependency-free helpers for OpenCode persistent mode."""
from __future__ import annotations

import os


def _enabled():
    v = str(os.environ.get("GAMA_PERSISTENT", "1") or "1").strip().lower()
    return v not in ("0", "false", "off", "no", "")


def reminders_due(elapsed_s, wall_s, sent_count=0, every_s=0):
    """Return reminder messages whose time thresholds have been reached."""
    if not _enabled():
        return []
    try:
        elapsed = max(0.0, float(elapsed_s))
        wall = float(wall_s)
        sent = max(0, int(sent_count))
        interval = float(every_s)
    except (TypeError, ValueError):
        return []
    if wall <= 0:
        return []
    if interval > 0:
        due_count = int(elapsed // interval)
        return ["Persistent reminder: continue the task and verify progress."] * max(0, due_count - sent)
    thresholds = (0.50, 0.75, 0.90)
    due = sum(elapsed >= wall * threshold for threshold in thresholds)
    return ["Persistent reminder: %d%% of the time budget has elapsed." % int(threshold * 100)
            for threshold in thresholds[:due]][sent:]


def should_continue(status, reason="", gate="", remaining_s=0, continued=0,
                    max_continues=2):
    """Whether another persistent continuation is allowed."""
    if not _enabled():
        return False
    if str(status).strip().lower() == "verified":
        return False
    if str(gate).strip().lower() in {"stop", "blocked", "failed", "fail", "deny", "denied"}:
        return False
    try:
        return float(remaining_s) > 0 and int(continued) < int(max_continues)
    except (TypeError, ValueError):
        return False


def normalize_budget(max_steps=30, wall_s=600):
    """Return persistent defaults, preserving caller values when opted out."""
    try:
        steps = int(max_steps)
    except (TypeError, ValueError):
        steps = 30
    try:
        wall = float(wall_s)
    except (TypeError, ValueError):
        wall = 600.0
    if not _enabled():
        return {"max_steps": steps, "wall_s": wall}
    # idempotent: already-normalized defaults are returned unchanged
    if steps >= 40 and wall >= 900.0:
        return {"max_steps": steps, "wall_s": wall}
    return {"max_steps": max(40, steps), "wall_s": wall * 1.5}
