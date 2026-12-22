#!/usr/bin/env python3
"""GAMA phase router — izbor modela po FAZI zadatka (ne po duzini zadatka).

Zasto: mjereno je da tri jaka modela daju istu stopu (McNemar p=1), pa "duzina zadatka"
nije dobar signal. Umjesto toga biramo po fazi i po broju padova:

  PLAN    -> deepseek/deepseek-flash        (jeftino, dovoljno)
  LOCATE  -> deterministicki (fs_grep/glob) prvo; LLM samo ako promasi -> gemini-3.1-flash-lite
  EDIT    -> ollama/gama-ft (lokalno, $0) uz fallback deepseek-flash
  VERIFY  -> BEZ LLM-a (test_run/gama_testsel2)
  REPAIR  -> deepseek-flash; jaci model samo po triggeru (T1..T5)

Eskalacija (<=1 od 3 koraka): T1 isti test pao 2x, T2 diff >400 linija, T3 3+ fajla,
T4 dva prazna grepa, T5 kontekst >60%.
"""
import os

_CHEAP = "deepseek/deepseek-flash"
_MINI = "gemini/gemini-3.1-flash-lite"
_STRONG = os.environ.get("GAMA_STRONG_MODEL", "gemini/gemini-3.1-pro-preview")
_LOCAL = os.environ.get("GAMA_LOCAL_MODEL", "ollama/gama-ft")


def _on(v, default="1"):
    return str(os.environ.get(v, default) or default).strip().lower() in ("1", "true", "on", "yes")


def route(phase, fails=0, diff_lines=0, files_touched=0, empty_greps=0, ctx_pct=0.0,
          local_ok=None, step=0):
    """Vrati (model, razlog). phase u {PLAN,LOCATE,EDIT,VERIFY,REPAIR}."""
    if not _on("GAMA_ROUTE_PHASE"):
        return None, "off"
    ph = str(phase or "").upper()
    strong = (fails >= 2 or diff_lines > 400 or files_touched >= 3
              or empty_greps >= 2 or ctx_pct > 60.0)
    if ph == "VERIFY":
        return None, "no_llm"
    if ph == "PLAN":
        return (_STRONG if strong else _CHEAP), ("strong:T" if strong else "cheap")
    if ph == "LOCATE":
        return _MINI, "mini"
    if ph == "EDIT":
        if local_ok is None:
            try:
                local_ok = _on("GAMA_LOCAL_EDIT")
            except Exception:
                local_ok = False
        if strong:
            return _STRONG, "strong:T"
        if local_ok:
            return _LOCAL, "local"
        return _CHEAP, "cheap"
    if ph == "REPAIR":
        return (_STRONG if strong else _CHEAP), ("strong:T" if strong else "cheap")
    return _CHEAP, "default"
