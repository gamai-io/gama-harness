#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gama_sig_jit.py — SIGNATURE_ONLY_JIT_V1 (dvokoračni izbor alata).

Problem: slanje punih šema 30-40 alata u prvom koraku = 15-25k tokena.

Rješenje (dvo-koračno):
  KORAK A (ruter): modelu se šalje SAMO lista potpisa alata — `ime(kratki opis)`.
                   Model vrati samo IME alata (1-3 tokena).
  KORAK B (izvršni): u glavni agent loop ide puna šema SAMO za izabrani alat
                   (+ core set), pa model popuni argumente tačno.

Ušteda: korak A ~800-1200 tokena umjesto 15-25k; korak B nosi 1-3 pune šeme.

Sigurnost:
  * opt-in: GAMA_SIG_JIT=1 (default OFF)
  * samo kad je broj kandidata > GAMA_SIG_JIT_MIN (default 12)
  * ako ruter ne vrati poznato ime -> fallback na normalan tok (bez gubitka)
  * nikad za SEND/IRREVERSIBLE tier (tu želimo pune šeme i strože arg validacije)
"""
from __future__ import annotations

import json
import os
import re
import time
from typing import Any, Dict, List, Optional, Tuple

_LOCK_STATS = {"calls": 0, "picked": 0, "fallback": 0,
               "tokens_saved_est": 0, "last_ms": 0.0}


def enabled() -> bool:
    return os.environ.get("GAMA_SIG_JIT", "0").strip().lower() in ("1", "true", "yes", "on")


def min_tools() -> int:
    try:
        return int(os.environ.get("GAMA_SIG_JIT_MIN", "12"))
    except Exception:
        return 12


def _fn(t: Dict[str, Any]) -> Dict[str, Any]:
    return (t or {}).get("function") or {}


def signature_list(tools: List[Dict[str, Any]], desc_cap: int = 70) -> str:
    """Kompaktna lista potpisa: `ime(kratki opis)`, jedan po redu."""
    lines = []
    for t in tools or []:
        f = _fn(t)
        n = str(f.get("name") or "").strip()
        if not n:
            continue
        d = str(f.get("description") or "").strip().replace("\n", " ")
        if len(d) > desc_cap:
            d = d[:desc_cap].rstrip() + "…"
        lines.append("- %s: %s" % (n, d) if d else "- %s" % n)
    return "\n".join(lines)


def router_prompt(user_text: str, tools: List[Dict[str, Any]]) -> List[Dict[str, str]]:
    """Poruke za KORAK A. Model treba da vrati SAMO ime alata ili NONE."""
    names = [str(_fn(t).get("name") or "") for t in tools if _fn(t).get("name")]
    return [
        {"role": "system", "content": (
            "Ti si ruter alata. Dobijes korisnicki zahtjev i listu dostupnih alata. "
            "Odgovori ISKLJUCIVO imenom jednog alata koje treba pozvati, bez objasnjenja. "
            "Ako nijedan alat nije potreban, odgovori NONE."
        )},
        {"role": "user", "content": (
            "Zahtjev: %s\n\nDostupni alati:\n%s\n\nIme alata:" % (
                str(user_text)[:800], signature_list(tools))
        )},
    ]


def parse_choice(answer: str, tools: List[Dict[str, Any]]) -> Optional[str]:
    """Izvuci ime alata iz odgovora; vrati None ako nije poznato."""
    try:
        a = str(answer or "").strip()
        if not a:
            return None
        names = {str(_fn(t).get("name") or "") for t in tools}
        # tačan pogodak
        for n in names:
            if a == n:
                return n
        # prvo pojavljivanje poznatog imena (model često doda tačku/objašnjenje)
        m = re.search(r"[a-zA-Z_][a-zA-Z0-9_]{1,60}", a)
        if m and m.group(0) in names:
            return m.group(0)
        for n in sorted(names, key=len, reverse=True):
            if n and n in a:
                return n
        return None
    except Exception:
        return None


def narrow_tools(tools: List[Dict[str, Any]], picked: str,
                 core: Optional[List[str]] = None) -> Tuple[List[Dict[str, Any]], List[str]]:
    """Vrati suzeni set: core + izabrani alat. Vraća i imena."""
    core = core or ["zbroj", "fs_read", "fs_grep", "fs_glob", "run", "sql", "tool_search"]
    keep = set(core) | {picked}
    out = [t for t in (tools or []) if str(_fn(t).get("name") or "") in keep]
    return out, sorted(keep)


def estimate_saved(tools: List[Dict[str, Any]], narrowed: List[Dict[str, Any]]) -> int:
    """Procjena ušteđenih tokena (bajtovi/4) između punog i suzenog seta."""
    try:
        b_full = len(json.dumps(tools, ensure_ascii=False))
        b_nar = len(json.dumps(narrowed, ensure_ascii=False))
        return max(0, (b_full - b_nar)) // 4
    except Exception:
        return 0


def note(call: bool = True, picked: bool = False, fallback: bool = False,
         saved: int = 0, ms: float = 0.0):
    try:
        if call:
            _LOCK_STATS["calls"] += 1
        if picked:
            _LOCK_STATS["picked"] += 1
        if fallback:
            _LOCK_STATS["fallback"] += 1
        _LOCK_STATS["tokens_saved_est"] += int(saved or 0)
        _LOCK_STATS["last_ms"] = round(float(ms or 0.0), 2)
    except Exception:
        pass


def stats() -> Dict[str, Any]:
    return dict(_LOCK_STATS)


if __name__ == "__main__":
    import sys
    sys.path.insert(0, "/opt/gama-harness")
    from gama_harness import all_tools
    tools = all_tools()
    sig = signature_list(tools)
    print("alata:", len(tools))
    print("potpisi:", len(sig), "B (", len(sig) // 4, "tokena )")
    print("pune seme:", len(json.dumps(tools, ensure_ascii=False)), "B")
    print("primjer:\n" + "\n".join(sig.splitlines()[:6]))
    print("parse test:", parse_choice(" sql.", tools), parse_choice("NONE", tools))

def local_url() -> str:
    """GAMA_SIG_JIT_URL — lokalni OpenAI-kompatibilni ruter (llama.cpp), bez cloud tokena."""
    return str(os.environ.get("GAMA_SIG_JIT_URL") or "").strip()


def router_prompt_local(user_text: str, tools: List[Dict[str, Any]]) -> List[Dict[str, str]]:
    """Prompt prilagodjen malim modelima (0.5B-1.5B): primjer + lista + kratko pitanje."""
    lines = []
    for t in tools or []:
        f = _fn(t)
        n = str(f.get("name") or "").strip()
        if not n:
            continue
        d = str(f.get("description") or "").strip().replace("\n", " ")
        if len(d) > 60:
            d = d[:60].rstrip() + "…"
        lines.append("- %s: %s" % (n, d) if d else "- %s" % n)
    return [{"role": "user", "content": (
        "Odgovori samo imenom alata iz liste.\n"
        "Primjer: za 'posalji mail' odgovor je: mail\n\n"
        "Alati:\n%s\n\nZahtjev: %s\nOdgovor:" % ("\n".join(lines), str(user_text)[:600])
    )}]


def router_call(user_text: str, tools: List[Dict[str, Any]],
                timeout: float = 8.0) -> Tuple[Optional[str], Dict[str, Any]]:
    """Pozovi lokalni ruter ako je konfigurisan; vrati (ime_alata|None, meta)."""
    import urllib.request

    url = local_url()
    if not url:
        return None, {"used": "none"}
    if not url.rstrip("/").endswith("/chat/completions"):
        url = url.rstrip("/") + "/v1/chat/completions"
    body = {"messages": router_prompt_local(user_text, tools),
            "max_tokens": 6, "temperature": 0, "stop": ["\n"]}
    t0 = time.time()
    try:
        req = urllib.request.Request(url, data=json.dumps(body).encode("utf-8"),
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=max(1.0, float(timeout))) as r:
            d = json.loads(r.read().decode("utf-8"))
        ans = ((d.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
        pick = parse_choice(ans, tools)
        ms = round((time.time() - t0) * 1000.0, 1)
        if pick:
            note(call=True, picked=True, ms=ms)
        else:
            note(call=True, fallback=True, ms=ms)
        return pick, {"used": "local", "answer": ans[:60], "ms": ms,
                      "tokens": (d.get("usage") or {}).get("total_tokens", 0)}
    except Exception as e:
        note(call=True, fallback=True, ms=(time.time() - t0) * 1000.0)
        return None, {"used": "local", "err": str(e)[:120]}
