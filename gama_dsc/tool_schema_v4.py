"""V4_TOOL_SCHEMA_V1: safe bridge from local-model v4 tool names to GAMA harness tools.

The Kaggle v4 dataset contains names from the older Linux-admin model. Only
semantically exact aliases are auto-mapped. Admin/service/package tools are
NOT guessed; they are rejected with an actionable error so the agent can retry
with hc/run/shell and so the P0 gate remains authoritative.
"""
from __future__ import annotations
import json

# Exact aliases: same intent and compatible args.
SAFE_ALIAS = {
    "sql_query": "sql",
    "file_read": "fs_read",
    "read_file": "fs_read",
    "file_write": "fs_write",
    "write_file": "fs_write",
    "file_edit": "fs_edit",
    "edit_file": "fs_edit",
    "file_glob": "fs_glob",
    "file_list": "fs_glob",
    "file_search": "fs_grep",
    "memory_search": "memory_search",
    "web_search": "web_search",
    "make_doc": "make_doc",
    "ponuda": "ponuda",
}

# Read-only admin tools -> local shell equivalents. Values are validated.
UNSUPPORTED = {
    "service_restart", "package_install",
}

def _safe_name(value: str) -> str:
    v = str(value or "").strip()
    if not v or len(v) > 80 or not all(ch.isalnum() or ch in "._@/-" for ch in v):
        return ""
    return v

def canonicalize(name: str, args: dict) -> tuple[str, dict, str]:
    n = str(name or "").strip()
    a = dict(args or {})
    if n in SAFE_ALIAS:
        if n == "file_list" and "pattern" not in a and "path" in a:
            a.setdefault("pattern", "*")
        return SAFE_ALIAS[n], a, ""
    svc = _safe_name(a.get("service") or a.get("name") or "")
    if n == "service_status" and svc:
        return "run", {"cmd": "systemctl is-active %s" % svc}, ""
    if n == "service_logs" and svc:
        return "run", {"cmd": "journalctl -u %s -n 50 --no-pager" % svc}, ""
    if n == "process_list":
        return "run", {"cmd": "ps -eo pid,comm,pcpu,pmem --sort=-pcpu | head -30"}, ""
    if n == "disk_usage":
        return "run", {"cmd": "df -h"}, ""
    if n == "cpu_usage":
        return "run", {"cmd": "top -bn1 | head -20"}, ""
    if n == "memory_usage":
        return "run", {"cmd": "free -h"}, ""
    if n == "network_status":
        return "run", {"cmd": "ss -tulpn"}, ""
    if n == "port_check":
        return "run", {"cmd": "ss -ltnp"}, ""
    if n == "package_query":
        return "run", {"cmd": "dpkg -l | head -100"}, ""
    if n in UNSUPPORTED:
        return n, a, ("V4_TOOL_UNSUPPORTED:%s — destruktivna/instalaciona akcija nije automatski mapirana. "
                      "Koristi hc/run/shell uz eksplicitnu potvrdu." % n)
    return n, a, ""
