#!/usr/bin/env python3
"""GAMA phase router — model selection by task PHASE (not by task length).

Why: measurements showed that three strong models give the same stop rate (McNemar p=1), so "task length"
is not a good signal. Instead we choose by phase and by number of failures:

  PLAN    -> deepseek/deepseek-flash        (cheap, sufficient)
  LOCATE  -> deterministic (fs_grep/glob) first; LLM only if it misses -> gemini-3.1-flash-lite
  EDIT    -> ollama/gama-ft (local, $0) with deepseek-flash fallback
  VERIFY  -> NO LLM (test_run/gama_testsel2)
  REPAIR  -> deepseek-flash; stronger model only on trigger (T1..T5)

Escalation (<=1 of 3 steps): T1 same test failed 2x, T2 diff >400 lines, T3 3+ files,
T4 two empty greps, T5 context >60%.
"""
import os

_CHEAP = "deepseek/deepseek-flash"
_MINI = "gemini/gemini-3.1-flash-lite"
_STRONG = os.environ.get("GAMA_STRONG_MODEL", "gemini/gemini-3.1-pro-preview")
_LOCAL = os.environ.get("GAMA_LOCAL_MODEL", "ollama/gama-ft")


def _on(v, default="1"):
    return str(os.environ.get(v, default) or default).strip().lower() in ("1", "true", "on", "yes")


def route(phase, fails=0, diff_lines=0, files_touched=0, empty_greps=0, ctx_pct=0.0,
          local_ok=None, step=0):
    """Return (model, reason). phase in {PLAN,LOCATE,EDIT,VERIFY,REPAIR}."""
    if not _on("GAMA_ROUTE_PHASE"):
        return None, "off"
    ph = str(phase or "").upper()
    strong = (fails >= 2 or diff_lines > 400 or files_touched >= 3
              or empty_greps >= 2 or ctx_pct > 60.0)
    if ph == "VERIFY":
        return None, "no_llm"
    if ph == "PLAN":
        return (_STRONG if strong else _CHEAP), ("strong:T" if strong else "cheap")
    if ph == "LOCATE":
        return _MINI, "mini"
    if ph == "EDIT":
        if local_ok is None:
            try:
                local_ok = _on("GAMA_LOCAL_EDIT")
            except Exception:
                local_ok = False
        if strong:
            return _STRONG, "strong:T"
        if local_ok:
            return _LOCAL, "local"
        return _CHEAP, "cheap"
    if ph == "REPAIR":
        return (_STRONG if strong else _CHEAP), ("strong:T" if strong else "cheap")
    return _CHEAP, "default"
