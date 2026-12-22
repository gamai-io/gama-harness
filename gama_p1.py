# -*- coding: utf-8 -*-
"""GAMA_P1_V1 — konsolidacija: lean fastpath profil, jedan klasifikator, nudge cap.

Cilj: manje determinističkih ruta i manje „popravi se“ petlji, bez novih regex kapija.
Sve je iza flaga GAMA_P1=1 (default OFF) da stari put ostane rollback.
"""
import os


def enabled():
    try:
        return str(os.environ.get("GAMA_P1", "0")).strip().lower() in ("1", "true", "on", "yes")
    except Exception:
        return False


def fastpath_profile():
    """lean | core (default). Lean drži ~13 provjerenih precica; ostalo ide modelu."""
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
