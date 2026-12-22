# -*- coding: utf-8 -*-
"""GAMA_P0_V1 — prve strukturne mjere (bez novih regex kapija).

1) Jedan repair budžet po turnu: nested `_run_agent_capped` (self-repair, best-of-N, judge)
   se izvršava najviše JEDNOM. Poslije toga turn pošteno završava kao failed.
2) Jedan arbiter za pisanje: ako zahtjev eksplicitno traži kreiranje/izmjenu (u bilo kojem
   jeziku) ili turnplan kaže allow_write, write alati se NE blokiraju; ako ne traži, write
   nudge se NE šalje. Time nestaje write-block vs write-force kontradikcija.
3) `denied` je zaseban status (alat odbijen policy-em, ne „pao“).
"""
import contextvars
import os
import re

_ctx_nested = contextvars.ContextVar("gama_p0_nested", default=0)
MAX_NESTED = 1

# eksplicitni write intent (BS/EN/FR/DE/ES/IT/PT) — isti skup kao turnplan, samo za arbitra
_WRITE_RE = re.compile(
    r"(?i)\b(?:napravi|napi[sš]i|upis|kreiraj|izradi|generi[sš]i|dodaj|popravi|ispravi|izmijeni|"
    r"create|write|save|make|edit|modify|add|fix|patch|build|generate|"
    r"cr[ée]e?[rz]?|cr[ée]ez|[ée]cri[rv]e?[sz]?|enregistr\w*|sauvegard\w*|modifi\w*|ajout\w*|"
    r"erstell\w*|erzeug\w*|schreib\w*|anleg\w*|"
    r"cre[ae]r\w*|escrib\w*|a[ñn]ad\w*|"
    r"scriv\w*|aggiung\w*|criar\w*|escrev\w*|adicion\w*)\b")


def enabled():
    try:
        return str(os.environ.get("GAMA_P0", "1")).strip().lower() not in ("0", "false", "off", "no")
    except Exception:
        return True


def reset_turn():
    try:
        _ctx_nested.set(0)
    except Exception:
        pass


def allow_nested(label=""):
    """NESTED_BUDGET_V1: dozvoli najviše MAX_NESTED nested agent run po turnu."""
    if not enabled():
        return True
    try:
        n = int(_ctx_nested.get() or 0)
        if n >= MAX_NESTED:
            return False
        _ctx_nested.set(n + 1)
        return True
    except Exception:
        return True


def write_allowed(text="", sid=""):
    """WRITE_ARBITER_V1: True ako zahtjev traži upis; False ako ne; None ako P0 off."""
    if not enabled():
        return None
    t = str(text or "")
    if not t.strip():
        return False
    # PAST_CLAIM_NOT_REQUEST_V1: "Napravio sam X" je tvrdnja, ne zahtjev za upis.
    _past = re.search(r"(?i)\b(?:napravio|napisao|uradio|kreirao|dodao|popravio|izmijenio|upisao|zapisao)\s+sam\b", t)
    _imp = re.search(r"(?i)\b(?:napravi|napi[sš]i|upisi|upiši|kreiraj|izradi|generi[sš]i|dodaj|popravi|"
                     r"ispravi|izmijeni|create|write|save|make|edit|modify|add|fix|build|generate|"
                     r"cr[ée]e?[rz]?|cr[ée]ez|[ée]cri[rv]e?[sz]?|erstell\w*|schreib\w*|cre[ae]r\w*|escrib\w*)\b", t)
    if _past and not _imp:
        return False
    if _WRITE_RE.search(t):
        return True
    try:
        import gama_turnplan as _TP
        p = _TP.classify(t, sid=str(sid or ""))
        return bool(p.get("allow_write"))
    except Exception:
        return False


def denied_count(traj):
    """DENIED_STATUS_V1: broj tool poziva koje je policy odbio (nije isto kao pad alata)."""
    n = 0
    try:
        for t in traj or []:
            if not isinstance(t, dict):
                continue
            if t.get("gated") or t.get("blocked"):
                n += 1
                continue
            e = str(t.get("err") or "")
            if e.startswith(("BH-DECISION", "INTENT_READ_ONLY", "CHAT_NO_SHELL_WRITE", "NO_WRITE:")):
                n += 1
    except Exception:
        pass
    return n
