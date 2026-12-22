# -*- coding: utf-8 -*-
"""Kontekst: jedan token budžet + kompakcija koja čuva dokaze (zadnjih N tool rezultata)."""
import os


def limit_tokens():
    try:
        return int(os.environ.get("GAMA_CTX_TOKENS") or "120000")
    except Exception:
        return 120000


def budget(model="", reserve_tokens=8000):
    try:
        import gama_tokens as _T
        return max(4000, int((limit_tokens() - int(reserve_tokens)) * 4))
    except Exception:
        return 384000


def compact(messages, max_chars=None, keep_recent=8, protect_tools=6):
    try:
        import gama_ctx as _C
        return _C.compact(messages, max_chars=int(max_chars or budget()),
                          keep_recent=int(keep_recent), protect_tools=int(protect_tools))
    except Exception:
        return list(messages or []), {}


COMPACT_MARK = "[compact] "
_DIGEST_HEAD = 200
_DIGEST_TAIL = 300
_DIGEST_MAX = 600


def _digest(c):
    """COMPACT_DIGEST_V1: ogranicen dokazni sazetak: glava + marker + rep (putanje/brojevi/greske
    su cesto na kraju). Deterministicki; ukupno <= _DIGEST_MAX znakova."""
    mid = "\n...[skraceno %d znakova]...\n" % (len(c) - _DIGEST_HEAD - _DIGEST_TAIL)
    d = COMPACT_MARK + c[:_DIGEST_HEAD] + mid + c[-_DIGEST_TAIL:]
    return d[:_DIGEST_MAX]


def compact_messages(messages, max_chars=60000, keep_recent=8):
    """P2_COMPACT_V1 + COMPACT_DIGEST_V1: ako ukupni chars > max_chars, starije tool poruke
    zamijeni ogranicenim dokaznim sazetkom (glava ~200 + rep ~300, <=600 znakova).
    Cuva: system (indeks 0), prvu user poruku, sve system/user i zadnjih keep_recent verbatim.
    Idempotentno: vec sazete poruke (prefiks '[compact] ') se ne diraju.
    Vrati (messages, broj_sazetih)."""
    try:
        msgs = list(messages or [])
        total = sum(len(str(m.get("content") or "")) for m in msgs if isinstance(m, dict))
        if total <= int(max_chars or 60000):
            return msgs, 0
        first_user = next((i for i, m in enumerate(msgs) if isinstance(m, dict) and m.get("role") == "user"), None)
        tail_start = max(0, len(msgs) - int(keep_recent or 8))
        out = []
        n = 0
        for i, m in enumerate(msgs):
            if not isinstance(m, dict):
                out.append(m); continue
            # CTX_KEEP_USERS_V1 (Codex review #3): cuvaj SVE system i user poruke verbatim;
            # sazimaj samo starije tool poruke (nove instrukcije korisnika se ne smiju izgubiti).
            if i == 0 or i == first_user or i >= tail_start or m.get("role") in ("system", "user"):
                out.append(m); continue
            if m.get("role") == "tool":
                c = str(m.get("content") or "")
                # kratke poruke (<= _DIGEST_MAX) i vec sazete ostaju kakve jesu
                if len(c) > _DIGEST_MAX and not c.startswith(COMPACT_MARK):
                    nm = dict(m)
                    nm["content"] = _digest(c)
                    out.append(nm); n += 1; continue
            out.append(m)
        return out, n
    except Exception:
        return list(messages or []), 0
