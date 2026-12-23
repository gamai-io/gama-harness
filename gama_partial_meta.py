# -*- coding: utf-8 -*-
"""PARTIAL_META_V1 — partial metadata for outer (envelope) timeout.

When `_run_agent_bounded_inner` terminates the agent thread on outer deadline expiry, by
then `gama_agent/loop.py` has already populated the shared `progress` dict (phases, step
count, last tools, job handles from Harbor auto-background). This module builds from
that snapshot a small, stable, JSON-serializable `partial` block that goes into the
timeout response / envelope and into Harbor `context.metadata`.

No dependency on the monolith and no I/O (easily testable).
"""
from __future__ import annotations

import math
from typing import Any, Dict, List

MAX_TRAJ = 12
MAX_JOBS = 8
MAX_STR = 400


def _s(v: Any, n: int = MAX_STR) -> str:
    try:
        t = str(v if v is not None else "")
    except Exception:
        t = ""
    return t[:n]


def _i(v: Any, default: int = 0) -> int:
    try:
        return int(v)
    except Exception:
        return default


def _f(v: Any, default: float = 0.0) -> float:
    try:
        x = float(v)
        return x if math.isfinite(x) else default
    except Exception:
        return default


def _clean_traj(items: Any) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    try:
        seq = list(items or [])
    except Exception:
        seq = []
    for it in seq[-MAX_TRAJ:]:
        if not isinstance(it, dict):
            continue
        e: Dict[str, Any] = {
            "tool": _s(it.get("tool") or it.get("name"), 80),
            "ok": bool(it.get("ok")),
        }
        if it.get("rc") is not None:
            _rc = it.get("rc")
            e["rc"] = _rc if isinstance(_rc, (int, float, bool, str)) else _s(_rc, 80)
        if it.get("err"):
            e["err"] = _s(it.get("err"), 160)
        _cmd = it.get("cmd") or it.get("command")
        if _cmd:
            e["cmd"] = _s(_cmd, 200)
        _path = it.get("path") or it.get("file")
        if _path:
            e["path"] = _s(_path, 200)
        if it.get("out_tail"):
            e["out_tail"] = _s(it.get("out_tail"), 240)
        out.append(e)
    return out


def _clean_jobs(items: Any) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    seen = set()
    try:
        seq = list(items or [])
    except Exception:
        seq = []
    for it in seq:
        if not isinstance(it, dict):
            continue
        jid = _s(it.get("job_id") or it.get("pid") or "", 64)
        if not jid or jid in seen:
            continue
        seen.add(jid)
        e: Dict[str, Any] = {"job_id": jid}
        if it.get("pid") is not None:
            _pid = it.get("pid")
            e["pid"] = _pid if isinstance(_pid, (int, float, bool, str)) else _s(_pid, 80)
        if it.get("log"):
            e["log"] = _s(it.get("log"), 200)
        if it.get("status"):
            e["status"] = _s(it.get("status"), 24)
        if it.get("tool"):
            e["tool"] = _s(it.get("tool"), 40)
        out.append(e)
    return out[-MAX_JOBS:]


def build_partial_meta(progress: Any = None, timeout_s: Any = None,
                       elapsed_ms: Any = None, reason: str = "envelope_timeout") -> Dict[str, Any]:
    """Return the partial metadata block from the (optional) shared progress dict.

    Never raises; empty progress yields a valid block with steps=0 and
    progress_available=False.
    """
    p: Dict[str, Any] = {}
    if isinstance(progress, dict):
        try:
            p = dict(progress)
        except Exception:
            p = {}
    traj = _clean_traj(p.get("trajectory_tail") or p.get("trajectory"))
    jobs = _clean_jobs(p.get("jobs"))
    last_tool = _s(p.get("last_tool") or (traj[-1].get("tool") if traj else ""), 80)
    meta: Dict[str, Any] = {
        "partial": True,
        "timeout": True,
        "status": "partial",
        "reason": _s(reason or "envelope_timeout", 80),
        "progress_available": bool(p),
        "steps": _i(p.get("steps"), 0),
        "tool_calls": _i(p.get("tool_calls"), 0),
        "phase": _s(p.get("phase") or "", 40),
        "last_tool": last_tool,
        "current_tool": _s(p.get("current_tool") or "", 80),
        "last_content": _s(p.get("last_content") or "", 500),
        "tokens": _i(p.get("tokens"), 0),
        "cost_usd": round(_f(p.get("cost_usd"), 0.0), 6),
        "trajectory_tail": traj,
        "jobs": jobs,
    }
    if p.get("llm_started_ts") is not None:
        _v = _f(p.get("llm_started_ts"), 0.0)
        if _v:
            meta["llm_started_ts"] = _v
    if p.get("started_ts") is not None:
        _v = _f(p.get("started_ts"), 0.0)
        if _v:
            meta["started_ts"] = _v
    if timeout_s is not None:
        meta["timeout_s"] = timeout_s
    if elapsed_ms is not None:
        meta["elapsed_ms"] = elapsed_ms
    return meta


def format_partial_summary(meta: Any) -> str:
    """Short human-readable line for `say` on timeout (without claiming the job is done)."""
    try:
        if not isinstance(meta, dict) or not meta:
            return ""
        m = meta
        if not m.get("progress_available"):
            return "Nema zabiljezenog napretka prije isteka roka."
        bits = ["steps=%s" % m.get("steps", 0), "tool_calls=%s" % m.get("tool_calls", 0)]
        if m.get("phase"):
            bits.append("phase=%s" % m.get("phase"))
        lt = m.get("current_tool") or m.get("last_tool")
        if lt:
            bits.append("last_tool=%s" % lt)
        if m.get("jobs"):
            bits.append("jobs=%s" % ",".join(str(j.get("job_id")) for j in m["jobs"][:4]))
        return "Djelimicni napredak prije isteka: " + " ".join(bits) + "."
    except Exception:
        return ""
