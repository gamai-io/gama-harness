# -*- coding: utf-8 -*-
"""BUILD_FINGERPRINT_V1 — identitet paketa, ne samo jednog fajla.

Dokaz (2026-12-15): `/health` je prijavljivao `build` kao sha256 samo `gama_harness.py`.
Promjena u `gama_session.py`/`gama_truth.py` nije mijenjala build, pa se „stale“ nije mogao
primijetiti. Ovaj modul racuna jedan bundle id preko svih runtime modula + VERSION.
"""
import hashlib
import os

PKG = os.path.dirname(os.path.abspath(__file__))

# moduli koji ucestvuju u ponasanju odgovora (provjereno importima u gama_harness.py)
CORE = (
    "gama_harness.py",
    "gama_session.py",
    "gama_truth.py",
    "gama_turn.py",
    "gama_policy.py",
    "gama_turnplan.py",
    "gama_evidence.py",
    "gama_memory_service.py",
    "gama_skillmem.py",
    "gama_acp.py",
)

_CACHE = {"sig": None, "files": {}, "bundle": ""}


def _sha16(path):
    try:
        with open(path, "rb") as fh:
            return hashlib.sha256(fh.read()).hexdigest()[:16]
    except Exception:
        return ""


def _sig(paths):
    out = []
    for p in paths:
        try:
            st = os.stat(p)
            # mtime_ns: cache mora primijetiti i prepisivanje iste duzine u istoj sekundi
            out.append("%s:%d:%d" % (p, int(getattr(st, "st_mtime_ns", int(st.st_mtime * 1e9))), int(st.st_size)))
        except Exception:
            out.append(p + ":0:0")
    return "|".join(out)


def files(pkg=None):
    """Mapa ime -> sha16 za sve prisutne core module (bez VERSION)."""
    base = pkg or PKG
    paths = [os.path.join(base, n) for n in CORE]
    # kesiraj samo stvarni paket; proizvoljni pkg (testovi) uvijek svjez (FS moze zaokruziti mtime)
    _use_cache = os.path.abspath(base) == os.path.abspath(PKG)
    sig = _sig(paths) if _use_cache else None
    if _use_cache and _CACHE["sig"] == sig and _CACHE["files"]:
        return dict(_CACHE["files"])
    out = {}
    for n, p in zip(CORE, paths):
        h = _sha16(p)
        if h:
            out[n] = h
    if _use_cache:
        _CACHE["sig"] = sig
        _CACHE["files"] = out
    return dict(out)


def version(pkg=None):
    try:
        with open(os.path.join(pkg or PKG, "VERSION"), "r", encoding="utf-8", errors="replace") as fh:
            return (fh.readline() or "").strip()
    except Exception:
        return ""


def fingerprint(pkg=None):
    """Jedan 16-hex id: sha256 nad sortiranim 'ime:sha' + VERSION."""
    base = pkg or PKG
    fs = files(base)
    if not fs:
        return ""
    blob = "\n".join("%s:%s" % (k, fs[k]) for k in sorted(fs))
    blob += "\nVERSION:%s" % version(base)
    return hashlib.sha256(blob.encode("utf-8", "replace")).hexdigest()[:16]


def identity(pkg=None):
    return {"ver": version(pkg), "build": fingerprint(pkg), "files": files(pkg)}


def changed_since(snapshot, pkg=None):
    """Imena modula ciji se sha razlikuje od snapshot mape."""
    cur = files(pkg)
    return sorted([k for k in set(cur) | set(snapshot or {})
                   if (snapshot or {}).get(k) != cur.get(k)])
