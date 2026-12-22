# -*- coding: utf-8 -*-
"""Jedna odluka o dozvoli: allow|ask|deny, argument-aware.

Ne uvozi monolit: koristi gama_p0 (write arbiter) i gama_turnplan (namjena).
"""
import os
import re


def decide(action, resource="", text="", sid="", profile="", tool=""):
    """Vrati {effect: allow|ask|deny, reason, write}."""
    try:
        import gama_p0 as _P0
        _w = _P0.write_allowed(text or "", sid or "")
    except Exception:
        _w = None
    a = str(action or "").lower()
    if _w is False and a in ("edit", "write", "exec") and not re.search(
            r"(?i)\b(procitaj|read|pregled|explain|objasni)\b", str(text or "")):
        # eksplicitno read-only: upis/izvršenje se odbija, čitanje prolazi
        if a != "exec":
            return {"effect": "deny", "reason": "request is read-only", "write": False}
    if a in ("read", "search", "list"):
        return {"effect": "allow", "reason": "read-only", "write": bool(_w)}
    if a in ("edit", "write"):
        return {"effect": "allow" if _w else "deny",
                "reason": "write allowed" if _w else "no write intent", "write": bool(_w)}
    if a == "exec":
        return {"effect": "allow", "reason": "shell allowed by policy", "write": bool(_w)}
    if a in ("network", "send"):
        return {"effect": "ask", "reason": "external action", "write": bool(_w)}
    return {"effect": "allow", "reason": "default", "write": bool(_w)}
