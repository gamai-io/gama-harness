# -*- coding: utf-8 -*-
"""GAMA_TOOL_LAZY_V1 — deferred/progressive tool discovery backed by gama_tool_rag.

API expected by gama_harness:
  prompt_tools(text, k=40, tools=[...]) -> list[OpenAI tool schema]
  tool_search(query, k=10, tools=[...]) -> list[OpenAI tool schema]
"""
import logging
import os
import sys

_log = logging.getLogger("gama_tool_lazy")
_warned = set()


def _warn_fallback(where, e):
    try:
        if where not in _warned:
            _warned.add(where)
            _log.warning("TOOL_LAZY_RAG_FALLBACK_V1 %s: %s", where, str(e)[:180])
    except Exception:
        pass

try:
    import gama_tool_rag as _rag
except Exception:
    _rag = None

CORE = ("fs_read", "fs_write", "fs_edit", "multi_file_edit", "apply_patch", "fs_grep", "fs_glob",
        "run", "shell", "test_run", "sql", "memory_search", "memory_write", "memory_read",
        "todo_write", "web_search", "web_fetch", "tool_search", "list_tools", "help",
        "git", "lsp_diagnostics", "code_index", "subagent", "subagent_batch", "subagent_status")


def _names(tools):
    out = {}
    for t in (tools or []):
        try:
            n = str(((t.get("function") or {}).get("name")) or t.get("name") or "")
            if n:
                out[n] = t
        except Exception:
            pass
    return out


def _fallback_rank(query, tools, k=16):
    """Simple lexical fallback when gama_tool_rag is unavailable."""
    q = [w.lower() for w in str(query or "").replace("_", " ").split() if len(w) > 1]
    scored = []
    for t in (tools or []):
        fn = t.get("function") or {}
        nm = str(fn.get("name") or "").lower()
        ds = str(fn.get("description") or "").lower()
        sc = sum(1 for w in q if w in nm) * 5 + sum(1 for w in q if w in ds)
        scored.append((sc, nm, t))
    scored.sort(key=lambda x: (-x[0], x[1]))
    return [t for _s, _n, t in scored[:max(1, int(k or 16))]]


def prompt_tools(text, k=40, tools=None):
    tools = [t for t in (tools or []) if isinstance(t, dict)]
    if not tools:
        return []
    core = [n for n in CORE if n in _names(tools)]
    if _rag is not None:
        try:
            return _rag.pick(str(text or ""), tools, k=max(int(k or 40), len(core)), core_names=core)
        except Exception as _e:
            _warn_fallback("prompt_tools", _e)
    have = {}
    for n in core:
        for t in tools:
            fn = t.get("function") or {}
            if str(fn.get("name") or "") == n:
                have[n] = t
                break
    rest = [t for t in tools if str((t.get("function") or {}).get("name") or "") not in have]
    out = list(have.values())
    for t in _fallback_rank(text, rest, k=max(1, int(k or 40) - len(out))):
        if t not in out:
            out.append(t)
    return out


def tool_search(query, k=10, tools=None):
    tools = [t for t in (tools or []) if isinstance(t, dict)]
    if not tools:
        return []
    if _rag is not None:
        try:
            ranked = _rag.rank(str(query or ""), tools, k=max(1, int(k or 10)), core_names=())
            return [tools[i] for (_s, i, _c) in ranked][:max(1, int(k or 10))]
        except Exception as _e:
            _warn_fallback("tool_search", _e)
    return _fallback_rank(query, tools, k=max(1, int(k or 10)))
