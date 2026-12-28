#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gama_brain_auth.py -- brain :8065 token headers (stdlib only).

The token is looked up in this order:
  1) env GAMA_BRAIN_TOKEN
  2) /etc/memory.token
  3) /etc/memory.env  (line GAMA_BRAIN_TOKEN=...)

If the token does not exist, returns an empty dict (no headers -> same behavior as before).
"""
import os

_TOKEN_FILES = ("/etc/gama-brain.token", "/etc/memory.token")
_ENV_FILES = ("/etc/gama-brain.env", "/etc/memory.env")


def brain_token():
    t = os.environ.get("GAMA_BRAIN_TOKEN", "")
    if t and t.strip():
        return t.strip()
    for _tf in _TOKEN_FILES:
        try:
            with open(_tf, "r", encoding="utf-8") as f:
                t = f.read().strip()
            if t:
                return t
        except Exception:
            pass
    for _ef in _ENV_FILES:
        try:
            with open(_ef, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if line.startswith("export "):
                        line = line[7:].strip()
                    if line.startswith("GAMA_BRAIN_TOKEN="):
                        val = line.split("=", 1)[1].strip()
                        if len(val) >= 2 and val[0] == val[-1] and val[0] in ("'", '"'):
                            val = val[1:-1]
                        if val:
                            return val
        except Exception:
            pass
    return ""


def brain_headers(extra=None):
    """Returns a dict of headers for brain :8065 (Authorization + X-GAMA-Brain-Token)."""
    h = dict(extra or {})
    tok = brain_token()
    if tok:
        h["Authorization"] = "Bearer " + tok
        h["X-GAMA-Brain-Token"] = tok
    return h
