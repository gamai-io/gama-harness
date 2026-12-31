# -*- coding: utf-8 -*-
"""Read-only SQL guard (extracted from gama_harness.py).

Pure allowlist/blacklist validation; re-exported by gama_harness for callers.
"""
import re as _re

# SQL_STRICT_GUARD_V1 (2026-10-21): read-only allowlist (jedan SELECT/WITH) + blacklist za
# OPENROWSET/OPENDATASOURCE/OPENQUERY/WAITFOR/xp_/sp_configure/BULK (P1 F4 iz audita).
_SQL_BAD_SUB = ("openrowset", "opendatasource", "openquery", "waitfor", "into outfile",
                "into dumpfile", "bulk", "dbcc", "reconfigure", "shutdown")
_SQL_BAD_WORDS = ("insert", "update", "delete", "drop", "alter", "truncate", "merge", "create",
                  "grant", "revoke", "backup", "restore", "exec", "execute", "into")


def _sql_guard(q):
    """Return (True, "") if the query is allowed, otherwise (False, message)."""
    s = str(q or "").strip()
    if not s:
        return False, "no query"
    if s.endswith(";"):
        s = s[:-1].rstrip()
    if ";" in s:
        return False, "dozvoljen je samo jedan SELECT/WITH (bez ';' u upitu)"
    if "--" in s or "/*" in s:
        return False, "komentari nisu dozvoljeni u read-only upitu"
    low = s.lower()
    if not (low.startswith("select") or low.startswith("with")):
        return False, "dozvoljen je samo SELECT/WITH"
    for bad in _SQL_BAD_SUB:
        if bad in low:
            return False, "forbidden token in query: %s" % bad
    if _re.search(r"(?<![A-Za-z0-9_])(xp_|sp_)", low):
        return False, "forbidden token in query: xp_/sp_"
    for bad in _SQL_BAD_WORDS:
        if _re.search(r"(?<![A-Za-z0-9_])%s(?![A-Za-z0-9_])" % bad, low):
            return False, "forbidden token in query: %s" % bad
    return True, ""
