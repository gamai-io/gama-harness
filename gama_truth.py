# -*- coding: utf-8 -*-
"""GATE_BOARD_V1 — jedan uredjen skup kapija i jedan finalni pisac `ok/verified/gate/say`.

Problem (root-cause audit 2026-12-15): 20+ kapija je pisalo direktno u `out` bez ranga;
specificna kapija (npr. test_failed) mogla je izgubiti od kasnije opste (file_claim_missing).
Ovaj modul ne mijenja tekst odgovora — on samo odlucuje **koji gate pobjeđuje** i koji je
konacni verdikt. Kapije se prijavljuju sa `gate_fail(out, name)`, a `finalize()` se poziva
na jednom mjestu (izlaz `/chat`).

RANKS (veci broj = jaci):
  100 safety/tamper   95 test_failed   90 contract   85 schedule/action claim
   80 claim_without_write / claim_without_evidence   75 hash_claim   70 size_claim
   60 numeric_claim   40 style/format
"""
import re
import threading
import time

# BOARD_TLS_V1: `out` dict se u toku obrade zamjenjuje (15+ mjesta: `out = _oX`).
# Zato kapije zivе i u thread-local boardu, pa finalize ne gubi ranije prijave.
_TH = threading.local()
_BOARD_TTL = 300.0


def _tls():
    now = time.time()
    g = getattr(_TH, "gates", None)
    if g is None or now - float(getattr(_TH, "ts", 0)) > _BOARD_TTL:
        g = []
        _TH.gates = g
    _TH.ts = now
    return g


def board_clear():
    _TH.gates = []
    _TH.ts = time.time()

RANKS = {
    "safety": 100,
    "tamper": 100,
    "sha_mismatch": 100,
    "test_failed": 95,
    "test_tampered": 100,
    "contract": 90,
    "review_block": 90,
    "schedule_claim": 85,
    "claim_without_write": 80,
    "claim_without_evidence": 80,
    "hash_claim": 75,
    "size_claim": 70,
    "numeric_claim": 60,
    "py_syntax_error": 90,
    "fabricated_fact": 85,
    "claim_without_tools": 80,
    "deliverable_format": 45,
    "file_claim_missing": 70,
    "lsp_errors": 95,
    "regression": 95,
    "plan_open": 85,
    "action_failed": 85,
    "verifier_failed": 90,
    "phantom_write": 80,
    "memory_delete_unsupported": 85,
    "constraint": 90,
    "timeout": 50,
    "style": 40,
}
# gateovi koji smiju oboriti `ok` (ostali samo `verified`)
HARD_RANK = 90


def rank_of(name):
    return int(RANKS.get(str(name or ""), 50))


def _rank_int(name, rank):
    """RANK_PARSE_V1: neispravan rank ne smije odbaciti kapiju (prije: ValueError -> gate izgubljen)."""
    try:
        if rank is None:
            return rank_of(name)
        if isinstance(rank, bool):
            return rank_of(name)
        return int(rank)
    except Exception:
        return rank_of(name)


def gate_fail(out, name, rank=None, detail=""):
    """Prijavi pad kapije u `out["gates"]`. Isto ime se ne duplira, ali jaci rank pobjedjuje."""
    try:
        if not isinstance(out, dict):
            return out
        _g = [g for g in (out.get("gates") or []) if isinstance(g, dict)]
        _n = str(name or "gate")
        _r = _rank_int(_n, rank)
        for g in _g:
            if g.get("name") == _n:
                if _r > int(g.get("rank") or 0):
                    g["rank"] = _r
                if detail and not g.get("detail"):
                    g["detail"] = str(detail)[:200]
                out["gates"] = _g
                return out
        _g.append({"name": _n, "rank": _r, "detail": str(detail or "")[:200]})
        out["gates"] = _g
        try:  # TLS board: prezivi zamjenu `out` dicta
            _t = _tls()
            _ex = next((x for x in _t if x.get("name") == _n), None)
            if _ex is None:
                _t.append({"name": _n, "rank": _r, "detail": str(detail or "")[:200]})
            elif _r > int(_ex.get("rank") or 0):
                _ex["rank"] = _r  # TLS_RANK_UPGRADE_V1: ne zamrzavaj prvi (slabiji) rang
        except Exception:
            pass
    except Exception:
        pass
    return out


def gate_reset(out):
    """GATE_RESET_V1: prije novog pokusaja istog `out` dicta obrisi stari verdikt."""
    try:
        if isinstance(out, dict):
            for k in ("gates", "gate", "gate_rank", "truth", "verified", "note"):
                out.pop(k, None)
    except Exception:
        pass
    return out


def finalize(out):
    """Jedini pisac verdikta: najjaci prijavljeni gate pobjeđuje, invarijante se postavljaju."""
    try:
        if not isinstance(out, dict):
            return out
        _g = [g for g in (out.get("gates") or []) if isinstance(g, dict)]
        try:  # merge thread-local board (prezivio `out = _oX`)
            for _x in _tls():
                if not any(g.get("name") == _x.get("name") for g in _g):
                    _g.append(dict(_x))
        except Exception:
            pass
        # LEGACY_GATE_MERGE_V1: i direktno postavljen out["gate"] ulazi u rangiranje,
        # inace jaci legacy gate (npr. safety) izgubi od slabijeg prijavljenog (numeric 60).
        _lg = str(out.get("gate") or "")
        if _lg and not any(g.get("name") == _lg for g in _g):
            _g.append({"name": _lg, "rank": _rank_int(_lg, out.get("gate_rank")), "legacy": True})
        if _g:
            # tie-break: veci rank, pa ranije prijavljen
            _top = sorted(enumerate(_g), key=lambda p: (-int(p[1].get("rank") or 0), p[0]))[0][1]
            out["gate"] = str(_top.get("name") or "")
            out["gate_rank"] = int(_top.get("rank") or 0)
            out["verified"] = False
            if out["gate_rank"] >= HARD_RANK:
                out["ok"] = False
            out["truth"] = {"gate": out["gate"], "rank": out["gate_rank"],
                            "gates": [{"name": g.get("name"), "rank": g.get("rank")} for g in _g]}
        elif out.get("gate"):
            # gate postavljen direktno (legacy) — samo rangiraj i normalizuj
            _n = str(out.get("gate"))
            out["gate_rank"] = int(out.get("gate_rank") or rank_of(_n))
            out["verified"] = False
            if out["gate_rank"] >= HARD_RANK:
                out["ok"] = False
            out.setdefault("truth", {"gate": _n, "rank": out["gate_rank"], "gates": [{"name": _n, "rank": out["gate_rank"]}]})
        # invarijanta: ok=false nikad nije verified
        if out.get("ok") is False:
            out["verified"] = False
        # invariant: verified=true nema gate
        if out.get("verified") is True and out.get("gate"):
            out.pop("gate", None)
            out.pop("gate_rank", None)
            if isinstance(out.get("truth"), dict):
                out["truth"].pop("gate", None)
                out["truth"].pop("rank", None)
        board_clear()
        return out
    except Exception:
        # TRUTH_FAIL_CLOSED_V1: greska u finalizaciji ne smije ostaviti "verified=True".
        try:
            if isinstance(out, dict):
                out["verified"] = False
                out["gate"] = "truth_error"
                out["ok"] = False
        except Exception:
            pass
        return out
