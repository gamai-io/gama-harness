#!/usr/bin/env python3
"""Normalize a model's tool call to canonical <tool_call><function=...> XML.
Handles: canonical, missing <function=>, positional name(...), key=value, JSON-style, reasoning before/after."""
import json
import re

POS = {
    "service_status": ["service"], "service_restart": ["service"],
    "service_logs": ["service", "lines"], "disk_usage": ["path"],
    "memory_usage": [], "cpu_usage": [], "process_list": ["limit", "sort_by"],
    "network_status": [], "port_check": ["port"], "package_query": ["package"],
    "package_install": ["package"], "file_read": ["path"], "file_list": ["path"],
    "terminal": ["command", "timeout_s"], "command": ["command", "timeout_s"],
}
TOOLS = set(POS)
CALL = re.compile(r"<tool_call>(.*?)</tool_call>", re.S | re.I)
FUNC = re.compile(r"<function=([a-z_][a-z0-9_]*)>", re.I)
PARAM = re.compile(r"<parameter=([a-z_][a-z0-9_]*)>(.*?)</parameter>", re.S | re.I)
NAME = re.compile(r"^\s*(?:<function=)?([a-z_][a-z0-9_]*)", re.I)
PAREN = re.compile(r"\(([^)]*)\)", re.S)
KV = re.compile(r"([a-z_][a-z0-9_]*)\s*=\s*(\"[^\"]*\"|'[^']*'|[^,\)]+)", re.I)


def canonical(name, args):
    ps = "".join("<parameter=%s>%s</parameter>" % (k, v) for k, v in args.items())
    return "<tool_call><function=%s>%s</function></tool_call>" % (name, ps)


def _split_values(content):
    parts, cur, q = [], "", None
    for ch in content:
        if q:
            cur += ch
            if ch == q:
                q = None
        elif ch in "\"'":
            q = ch
            cur += ch
        elif ch == ",":
            parts.append(cur)
            cur = ""
        else:
            cur += ch
    if cur.strip():
        parts.append(cur)
    return [p.strip().strip('"').strip("'") for p in parts if p.strip()]


def _args(block, name):
    args = dict(PARAM.findall(block))
    if args:
        return args
    m = PAREN.search(block)
    if not m:
        return {}
    content = m.group(1)
    if "=" in content:
        for k, v in KV.findall(content):
            args[k] = v.strip().strip('"').strip("'")
        return args
    vals = _split_values(content)
    for k, v in zip(POS.get(name.lower(), []), vals):
        args[k] = v
    return args


def normalize_toolcall(text, allow_bare=True):
    text = text or ""
    for m in CALL.finditer(text):
        block = m.group(1)
        fm = FUNC.search(block)
        if fm:
            name = fm.group(1)
        else:
            nm = NAME.match(block)
            if not nm:
                continue
            name = nm.group(1)
        if name.lower() not in TOOLS:
            continue
        return text[:m.start()] + canonical(name.lower(), _args(block, name.lower())) + text[m.end():]
    m = re.search(r'"name"\s*:\s*"([a-z_][a-z0-9_]*)"\s*,\s*"arguments"\s*:\s*(\{.*?\})', text, re.S)
    if m and m.group(1).lower() in TOOLS:
        try:
            args = json.loads(m.group(2))
        except Exception:
            args = {}
        return text[:m.start()] + canonical(m.group(1).lower(), args) + text[m.end():]
    if allow_bare:
        m = re.search(r"\b([a-z_][a-z0-9_]*)\s*\(([^)]*)\)", text)
        if m and m.group(1).lower() in TOOLS:
            return text[:m.start()] + canonical(m.group(1).lower(), _args(m.group(0), m.group(1).lower())) + text[m.end():]
    return text


if __name__ == "__main__":
    import sys
    print(normalize_toolcall(sys.stdin.read()))
