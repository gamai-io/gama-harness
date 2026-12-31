# -*- coding: utf-8 -*-
"""GAMA_P1_V1 — consolidation: lean fastpath profile, single classifier, nudge cap.

Goal: fewer deterministic routes and fewer "fix yourself" loops, without new regex gates.
Everything is behind the GAMA_P1=1 flag (default OFF) so the old path remains as rollback.
"""
import os


def enabled():
    try:
        return str(os.environ.get("GAMA_P1", "0")).strip().lower() in ("1", "true", "on", "yes")
    except Exception:
        return False


def fastpath_profile():
    """lean | core (default). Lean keeps ~13 verified shortcuts; the rest goes to the model."""
    try:
        p = str(os.environ.get("GAMA_FASTPATH_PROFILE") or "").strip().lower()
        if p in ("lean", "p1"):
            return "lean"
        return "lean" if enabled() else "core"
    except Exception:
        return "core"


def p1b_enabled():
    try:
        return enabled() and str(os.environ.get("GAMA_P1B", "1")).strip().lower() in ("1", "true", "on", "yes")
    except Exception:
        return False


def nudge_max(default=3):
    return 1 if enabled() else int(default)
