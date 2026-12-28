# -*- coding: utf-8 -*-
"""Exact-prefix prompt-cache discipline helper (stdlib only).

Tracks the stable leading system-message prefix (+ optional tool signature) across
agent-loop steps. If the prefix changes mid-session, the prompt cache is cold; the
caller can reset cache health and emit a diagnostic event.
"""
from __future__ import annotations

import hashlib
import json

__all__ = ["prefix_messages", "prefix_fingerprint", "PrefixGuard"]


def prefix_messages(messages):
    """Leading contiguous system messages (the stable cacheable prefix)."""
    out = []
    for m in messages or []:
        if isinstance(m, dict) and str(m.get("role") or "") == "system":
            out.append({"role": "system", "content": str(m.get("content") or "")})
        else:
            break
    return out


def _tools_sig(tools):
    items = []
    for t in tools or []:
        if isinstance(t, dict):
            fn = t.get("function") if isinstance(t.get("function"), dict) else t
            n = str(fn.get("name") or "")
            if n:
                params = fn.get("parameters")
                if params is None:
                    params = fn.get("inputSchema")
                items.append({"name": n,
                              "description": str(fn.get("description") or ""),
                              "parameters": params if isinstance(params, (dict, list)) else {}})
    # dedupe by canonical JSON; schema/description changes must invalidate the prefix cache too
    seen = {}
    for it in items:
        seen[json.dumps(it, ensure_ascii=False, sort_keys=True, separators=(",", ":"))] = it
    return sorted(seen.values(), key=lambda x: (x["name"], json.dumps(x, sort_keys=True)))


def prefix_fingerprint(messages, tools=None):
    prefix = prefix_messages(messages)
    raw = json.dumps({"prefix": prefix, "tools": _tools_sig(tools)},
                     ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8", "replace")).hexdigest()[:32]


class PrefixGuard:
    """Observe messages each step; report when the exact prefix changed."""

    def __init__(self, tools=None):
        self.tools = tools or []
        self.initial = None
        self.last = None
        self.changes = 0

    def reset(self, messages=None, tools=None):
        if tools is not None:
            self.tools = tools
        fp = prefix_fingerprint(messages or [], self.tools)
        self.initial = fp
        self.last = fp
        return fp

    def observe(self, messages, tools=None):
        if tools is not None:
            self.tools = tools
        fp = prefix_fingerprint(messages, self.tools)
        first = self.last is None
        changed = (not first) and (fp != self.last)
        if first:
            self.initial = fp
            self.last = fp
        elif changed:
            self.changes += 1
            self.last = fp
        return {"first": first, "changed": changed, "fingerprint": fp,
                "initial": self.initial, "changes": self.changes}
