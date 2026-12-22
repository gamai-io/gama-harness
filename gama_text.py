# -*- coding: utf-8 -*-
"""GAMA text helperi (MODULARIZACIJA FAZA 1, 2026-11-11).

Ciste funkcije izdvojene 1:1 iz gama_harness.py: bez globalnog stanja,
bez I/O i bez mreze. gama_harness ih re-eksportuje pod istim imenima.
"""
import re as _re
import json
import base64


def _is_bad_answer(s):
    """SENTINEL_GUARD_V1: browser-AI (Oracle :8790) i slicni mogu vratiti 'zauzet' sentinel ili prazno.
    Takav odgovor NE smije biti finalni odgovor — preskoci provider i predji na sljedeci."""
    s = str(s or "").strip().lower()
    if not s:
        return True
    return any(m in s for m in ("zauzet - drugi zadatak", "drugi zadatak u toku", "[zauzet"))

def _f2(v):
    """V15: 2-decimalno formatiranje za mat-fastpath (Decimal-safe)."""
    try:
        return "%.2f" % float(v)
    except Exception:
        return str(v)

def _b64ps(script):
    import base64 as _b
    return _b.b64encode(script.encode("utf-16-le")).decode()

def _ps_sk(sk):
    return ("Add-Type -AssemblyName System.Windows.Forms;[System.Windows.Forms.SendKeys]::SendWait('%s');'KEY_OK'" % sk)

def _nt6_ics_unesc(v):
    return str(v or "").replace("\\n", "\n").replace("\\,", ",").replace("\\;", ";").replace("\\\\", "\\")

def _nt6_ics_esc(v):
    _s = str(v or "").replace("\\", "\\\\").replace("\r\n", "\n").replace("\r", "\n")
    _s = _s.replace("\n", "\\n").replace(",", "\\,").replace(";", "\\;")
    return _s

def _nt6_phone_digits(p):
    return _re.sub(r"[^0-9]", "", str(p or ""))

def _lsp_clean(f):
    """Filtriraj ogledalo /dist/ iz rezultata serene."""
    s = str(f or "").replace("\\", "/")
    while s.startswith("./"):
        s = s[2:]
    if not s:
        return None
    if s.startswith("dist/") or "/dist/" in ("/" + s):
        return None
    return s

def _safe_sid(s):
    # SID_SAFE_V2 (2026-11-13): strogo bez tacaka -> onemogucava path traversal (".." / "../x")
    _v = _re.sub(r"[^A-Za-z0-9_-]", "_", str(s or ""))[:80].strip("_")
    return _v or "anon"

def _safe_filename(s):
    # UPLOAD_FILENAME_V1 (2026-11-14): cuva ekstenziju (SID_SAFE_V2 ju je brisao pa je svaki upload bio 400)
    # basename + samo [A-Za-z0-9._-]; tačke na kraju/početku se skidaju (nema ".." ni skrivenih fajlova)
    _b = str(s or "").replace("\\", "/").split("/")[-1]
    _b = _re.sub(r"[^A-Za-z0-9._-]", "_", _b)[:120].strip("._")
    if not _b or _b in (".", ".."):
        return ""
    return _b

def _scope_norm(sid):
    return ("sid:%s" % str(sid).strip()) if sid else "global"

def _wc(txt):
    return len(_re.findall(r"[0-9A-Za-z\u00c0-\u017e_'\u2019-]+", str(txt or "")))

def _num_found(txt):
    return set(int(x) for x in _re.findall(r"(?m)^\s*(\d{1,2})[\.\)]\s+\S", str(txt or "")))

def _plan_id_ok(pid):
    return bool(pid) and bool(_re.match(r"^[A-Za-z0-9_.-]{1,80}$", str(pid))) and ".." not in str(pid)

def _ponuda_norm(x):
    try:
        return _re.sub(r"\s+", " ", str(x if x is not None else "")).strip()
    except Exception:
        return ""

def _norm_say(x):
    import re as _r
    return _r.sub(r'[^0-9a-z]+',' ',str(x or '').lower()).strip()[:400]

def _fmt_bytes(n):
    try:
        n = float(n)
    except Exception:
        return "0 B"
    for u in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024.0 or u == "TB":
            return ("%d %s" % (int(n), u)) if u == "B" else ("%.1f %s" % (n, u))
        n /= 1024.0
    return "%d B" % int(n)

def _hook_match(pat, tool, text=None):
    if not pat or pat in ("*", ".*"):
        return True
    try:
        if _re.search(str(pat), str(tool or "")) is not None:
            return True
        return text is not None and _re.search(str(pat), str(text or "")) is not None
    except Exception:
        return False
