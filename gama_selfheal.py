#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
gama_selfheal.py — SELF-HEALING wrapper oko poziva GAMA alata (stdlib only).

Namjena:
  - `run_tool(name, args, exec_fn, traj=None)`: pozovi `exec_fn(name, args)`.
    Ako padne: klasifikuj gresku (transient/permanent/arg), pa:
      * transient  -> retry sa backoff-om (do `max_retries`)
      * arg        -> vrati hint za popravku (repair hint)
      * permanent  -> predlozi ALTERNATIVNI alat (name -> alternatives)
  - `classify(err)` -> 'transient' | 'permanent' | 'arg'
  - Prati ponovljene identicne padove (fingerprint) i eskalira.

Integracija (gama_harness):
    from gama_selfheal import run_tool
    res = run_tool("ocr", {"image": p}, exec_tool, traj=traj)
    if not res.get("ok"):
        # res["hint"] / res["alt"] / res.get("escalate")

Ne dira nijedan drugi fajl. Bez vanjskih zavisnosti.
"""

from __future__ import annotations

import hashlib
import re
import time

__all__ = [
    "classify",
    "run_tool",
    "reset",
    "stats",
    "SUGGEST",
    "ESCALATE_AT",
]

# ----------------------------------------------------------------------------
# Konfiguracija
# ----------------------------------------------------------------------------
ESCALATE_AT = 3           # isti fingerprint >= N puta -> escalate
DEFAULT_RETRIES = 3       # transient retry pokusaja (posle prvog)
DEFAULT_BASE = 0.25       # sekunde; backoff = base * 2**attempt

# name -> lista alternativnih alata (redoslijed = prioritet)
SUGGEST = {
    "file_get":   ["file_list", "run"],
    "file_put":   ["file_copy", "run"],
    "file_copy":  ["run", "file_get"],
    "file_list":  ["file_get", "run"],
    "ocr":        ["vision", "see", "ocr_text"],
    "ocr_text":   ["see", "vision", "ocr"],
    "vision":     ["see", "ocr", "ocr_text"],
    "see":        ["ocr_text", "vision", "screenshot"],
    "motor":      ["sql", "opencode", "gama_ask"],
    "sql":        ["gama_ask", "motor", "run"],
    "gama_ask":   ["brain_ask", "motor", "opencode"],
    "brain_ask":  ["gama_ask", "motor", "expert"],
    "run":        ["shell", "ssh", "hc"],
    "shell":      ["run", "ssh", "hc"],
    "ssh":        ["run", "hc", "fleet"],
    "hc":         ["fleet", "run", "ssh"],
    "fleet":      ["hc", "ssh", "run"],
    "opencode":   ["code", "claude", "run"],
    "code":       ["opencode", "claude", "run"],
    "claude":     ["opencode", "code", "run"],
    "tts":        ["say", "media"],
    "say":        ["tts", "media"],
    "image":      ["media", "video"],
    "video":      ["media", "image"],
    "media":      ["image", "tts"],
    "web_search": ["web_fetch", "browser_ai"],
    "web_fetch":  ["web_search", "browser_ai"],
    "ponuda":     ["doc", "make_doc", "gama_ask"],
    "doc":        ["make_doc", "make_pdf", "ponuda"],
    "make_doc":   ["doc", "make_pdf"],
    "type_text":  ["paste_text", "uiact"],
    "uiact":      ["type_text", "click_text", "find_text"],
    "click_text": ["uiact", "find_text"],
    "find_text":  ["ocr_text", "click_text", "uiact"],
}

# ----------------------------------------------------------------------------
# Klasifikacija
# ----------------------------------------------------------------------------
_RE_TRANSIENT = re.compile(
    r"timeout|timed out|temporar|connection|refused|reset by peer|broken pipe|"
    r"\bbusy\b|rate[ _-]?limit|\b42[89]\b|\b50[234]\b|unavailable|try again|"
    r"deadline|network|getaddrinfo|\beof\b|locked|resource temporarily|"
    r"throttl|overload|no route to host|host is down|\bEAGAIN\b|\bETIMEDOUT\b",
    re.I,
)
_RE_ARG = re.compile(
    r"missing|required|obavezn|treba (kupac|stavke|argument|parametar|"
    r"node|path|query|prompt|url|ime)|nepoznat argument|nevalid|invalid|"
    r"bad argument|unexpected keyword|unsupported|must be|expected |"
    r"keyerror|typeerror|attributeerror|\bregion\b|manjka|neispravan|"
    r"not enough|wrong number of|malformed",
    re.I,
)


def _err_of(err) -> str:
    """Normalizuj ulaz (str ili rezultat-dict) u tekst greske."""
    if isinstance(err, dict):
        for k in ("err", "error", "message", "msg", "say"):
            v = err.get(k)
            if v:
                return str(v)
        return str(err)
    return "" if err is None else str(err)


def classify(err) -> str:
    """Vrati 'transient' | 'permanent' | 'arg'."""
    if isinstance(err, dict) and err.get("timeout"):
        return "transient"
    txt = _err_of(err)
    if not txt.strip():
        return "permanent"
    if _RE_TRANSIENT.search(txt):
        return "transient"
    if _RE_ARG.search(txt):
        return "arg"
    return "permanent"


# ----------------------------------------------------------------------------
# Fingerprint / eskalacija
# ----------------------------------------------------------------------------
_FAILS: dict[str, int] = {}


def _fingerprint(name: str, err: str) -> str:
    norm = (err or "").lower()
    norm = re.sub(r"\d+", "#", norm)
    norm = re.sub(r"\s+", " ", norm).strip()[:200]
    raw = "%s|%s" % (name, norm)
    return hashlib.md5(raw.encode("utf-8", "replace")).hexdigest()[:12]


def _bump(fp: str) -> int:
    _FAILS[fp] = _FAILS.get(fp, 0) + 1
    return _FAILS[fp]


def reset() -> None:
    """Ocisti brojace padova (za testove / novu sesiju)."""
    _FAILS.clear()


def stats() -> dict:
    return {"unique": len(_FAILS), "total": sum(_FAILS.values()), "fails": dict(_FAILS)}


# ----------------------------------------------------------------------------
# Pomocno
# ----------------------------------------------------------------------------
def _is_fail(res) -> bool:
    """Pad = None/False, ili dict sa ok==False, ili dict sa err bez ok==True."""
    if res is None or res is False:
        return True
    if isinstance(res, dict):
        if res.get("ok") is False:
            return True
        if res.get("err") and res.get("ok") is not True:
            return True
        return False
    return False


def _ev(traj, ev):
    try:
        if isinstance(traj, list):
            ev = dict(ev)
            ev["ts"] = time.time()
            traj.append(ev)
    except Exception:
        pass


def _suggest(name: str):
    alts = SUGGEST.get(name)
    if not alts:
        return None, []
    return alts[0], list(alts)


def _hint(name, cls, err, res, seen):
    """Vrati (hint, alt_name_or_None)."""
    alt, alts_all = _suggest(name)
    extra = " (isti kvar %dx, ESKALIRAJ)" % seen if seen >= ESCALATE_AT else ""

    if cls == "arg":
        h = ("Greska u argumentima alata '%s': %s. "
             "Provjeri obavezna polja i tipove pa pozovi ponovo." % (name, err[:160]))
        return h + extra, None

    if cls == "transient":
        h = ("Prolazna greska alata '%s': %s. "
             "Pokusaj ponovo ili smanji opseg." % (name, err[:160]))
        return h + extra, alt

    if alt:
        h = ("Trajna greska alata '%s': %s. "
             "Predlazem alternativni alat '%s'%s." % (
                 name, err[:160], alt, (" (ili: %s)" % ", ".join(alts_all[1:]) if len(alts_all) > 1 else "")))
        return h + extra, alt

    h = ("Trajna greska alata '%s': %s. Nema mape alternative — "
         "pozovi list_tools/help za '%s'." % (name, err[:160], name))
    return h + extra, None


# ----------------------------------------------------------------------------
# Glavni wrapper
# ----------------------------------------------------------------------------
def run_tool(name, args, exec_fn, traj=None, max_retries=DEFAULT_RETRIES,
             base=DEFAULT_BASE, sleeper=None):
    """
    Pozovi `exec_fn(name, args)` sa self-healing logikom.

    Vraca:
      uspjeh: dict(res) + {"ok":True, "attempts":N, "selfheal":"ok"}
      pad   : {"ok":False, "err", "cls", "attempts", "hint", "fp", "seen",
               ["alt"], ["escalate"]}
    """
    if args is None:
        args = {}
    if sleeper is None:
        sleeper = time.sleep

    attempts = 0
    last = None
    last_cls = "permanent"

    for attempt in range(max(0, int(max_retries)) + 1):
        attempts += 1
        try:
            res = exec_fn(name, args)
        except Exception as e:  # exec_fn moze i da baci
            res = {"ok": False, "err": "%s: %s" % (type(e).__name__, e)}

        if not _is_fail(res):
            _ev(traj, {"t": "ok", "tool": name, "attempts": attempts})
            if isinstance(res, dict):
                out = dict(res)
            else:
                out = {"ok": True, "result": res}
            out.setdefault("ok", True)
            out["attempts"] = attempts
            out["selfheal"] = "ok"
            return out

        last = res if isinstance(res, dict) else {"ok": False, "err": _err_of(res)}
        if isinstance(last, dict) and last.get("no_retry"):
            # SELFHEAL_NO_RETRY_V1 (20.12.2026): shell/run timeout je vec potrosio svoj rok;
            # 3 automatska retryja su turn produzila na 180s (live: find /var/lib/gama).
            break
        last_cls = classify(last)
        _ev(traj, {"t": "fail", "tool": name, "cls": last_cls,
                   "attempt": attempts, "err": _err_of(last)[:200]})

        if last_cls == "transient" and attempt < int(max_retries):
            delay = max(0.0, float(base)) * (2 ** attempt)
            try:
                sleeper(delay)
            except Exception:
                pass
            continue
        break

    err = _err_of(last)
    fp = _fingerprint(name, err)
    seen = _bump(fp)
    hint, alt = _hint(name, last_cls, err, last, seen)

    out = {"ok": False, "err": err, "cls": last_cls, "attempts": attempts,
           "hint": hint, "fp": fp, "seen": seen}
    if alt:
        out["alt"] = alt
        out["alt_call"] = {"name": alt, "args": dict(args)}
    if seen >= ESCALATE_AT:
        out["escalate"] = True
    _ev(traj, {"t": "giveup", "tool": name, "cls": last_cls,
               "fp": fp, "seen": seen, "alt": alt})
    return out


# ----------------------------------------------------------------------------
# Self-test
# ----------------------------------------------------------------------------
def _selftest():
    reset()
    ok = []

    # 1) transient x2 pa uspjeh -> retry radi
    state = {"n": 0}

    def flaky(name, args):
        state["n"] += 1
        if state["n"] < 3:
            return {"ok": False, "err": "connection refused (transient)"}
        return {"ok": True, "value": 42}

    traj = []
    r1 = run_tool("run", {"cmd": "x"}, flaky, traj=traj, base=0.0, sleeper=lambda s: None)
    ok.append(("retry->success", r1.get("ok") is True and r1.get("attempts") == 3 and r1.get("value") == 42))
    ok.append(("retry-trajectory", any(e.get("t") == "fail" for e in traj)))

    # 2) uvijek pada (permanent) -> alt predlog
    def always_fail(name, args):
        return {"ok": False, "err": "nepoznat alat: ocr (fatal)"}

    r2 = run_tool("ocr", {"image": "x"}, always_fail, base=0.0, sleeper=lambda s: None)
    ok.append(("permanent->fail", r2.get("ok") is False and r2.get("cls") == "permanent"))
    ok.append(("alt-suggested", r2.get("alt") in ("vision", "see", "ocr_text") and bool(r2.get("hint"))))

    # 3) arg-error -> repair hint, bez alt
    def arg_fail(name, args):
        return {"ok": False, "err": "missing required argument: image"}

    r3 = run_tool("ocr", {}, arg_fail, base=0.0, sleeper=lambda s: None)
    ok.append(("arg-hint", r3.get("cls") == "arg" and "argument" in (r3.get("hint") or "").lower()))
    ok.append(("arg-no-retry", r3.get("attempts") == 1))

    # 4) ponovljeni identicni pad -> escalate
    for _ in range(ESCALATE_AT):
        r4 = run_tool("ocr", {"image": "x"}, always_fail, base=0.0, sleeper=lambda s: None)
    ok.append(("escalate", r4.get("seen") >= ESCALATE_AT and r4.get("escalate") is True))

    # 5) exec_fn baci izuzetak -> uhvaceno
    def raiser(name, args):
        raise ValueError("bad argument: node")

    r5 = run_tool("file_get", {"node": "", "path": "x"}, raiser, base=0.0, sleeper=lambda s: None)
    ok.append(("exception-caught", r5.get("ok") is False and r5.get("cls") == "arg"))

    # 6) classify unit
    ok.append(("classify", classify({"timeout": True}) == "transient"
               and classify("Region out of range") == "arg"
               and classify("segfault core dumped") == "permanent"))

    passed = sum(1 for _, v in ok if v)
    for name, v in ok:
        print("  [%s] %s" % ("OK " if v else "FAIL", name))
    print("SELF-TEST: %d/%d" % (passed, len(ok)))
    return passed == len(ok)


if __name__ == "__main__":
    import sys
    sys.exit(0 if _selftest() else 1)
