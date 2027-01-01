"""Extracted from gama_harness (_feedback_summary) into gama_core.text.feedback_summary; live harness context resolved at call time."""


def _feedback_summary(harness, days=7):
    """GET /feedback/summary?days=N: agregati po kind/tool u zadnjih N dana."""
    h = harness
    FEEDBACK_PATH = h.FEEDBACK_PATH
    json = h.json
    time = h.time
    try:
        days = max(1, min(365, int(days)))
    except (TypeError, ValueError):
        days = 7
    since = int(time.time()) - days * 86400
    rows = []
    try:
        with open(FEEDBACK_PATH, encoding="utf-8", errors="replace") as fh:
            rows = [json.loads(ln) for ln in fh if ln.strip()]
    except (OSError, ValueError):
        rows = []
    total = 0
    by_kind = {}
    by_tool = {}
    for r in rows:
        if not isinstance(r, dict):
            continue
        try:
            ts = int(r.get("ts") or 0)
        except (TypeError, ValueError):
            ts = 0
        if ts < since:
            continue
        total += 1
        kind = str(r.get("kind") or "unknown")
        tool = str(r.get("tool") or "unknown")
        by_kind[kind] = by_kind.get(kind, 0) + 1
        by_tool[tool] = by_tool.get(tool, 0) + 1
    return {"ok": True, "days": days, "since": since, "total": total,
            "by_kind": by_kind, "by_tool": by_tool}

