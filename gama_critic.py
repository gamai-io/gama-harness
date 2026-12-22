#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
gama_critic.py — maker-checker critic/verifier za GAMA agent artefakte.

Svrha
-----
Prije nego agent kaze "gotovo", nezavisni kritičar (svjez kontekst, drugi
poziv modela) provjeri artefakt (npr. generisanu ponudu, PDF tekst, fajl)
protiv cilja i rubrike. Vraca strogi sud: prolaz/ne, razlozi, popravke.

Cist stdlib. Model se INJEKTUJE kroz `llm_call(system, user) -> str`, pa
radi sa bilo kojim modelom (cloud, lokalni, motor).

Integracija (snippet)
---------------------
    from gama_critic import verify, verify_file_exists

    # 1) deterministicna provjera da fajl stvarno postoji
    fx = verify_file_exists("/tmp/ponuda.pdf")
    if not fx["exists"]:
        raise RuntimeError("Ponuda nije nastala: " + fx["err"])

    # 2) LLM kritičar (drugi model, svjez kontekst)
    def my_llm(system, user):
        # npr. motor :8000 ili opencode ili gama_ask
        return call_my_model(system=system, user=user)

    v = verify(
        goal="Napravi ponudu za ACME Example, 3x Widget X1",
        artifact_text=tekst_ponude,
        checklist=["kupac tačan", "3 stavke", "cijene imaju PDV", "ukupno zbrojeno"],
        llm_call=my_llm,
    )
    if v["pass"] is not True:
        for f in v.get("fixes", []):
            print("POPRAVI:", f)
        # vrati zadatak agentu s v["reasons"] dok se ne popravi

Napomena: `pass` moze biti True / False / None.
None znaci "kritičar nije mogao odlučiti" (npr. nema llm_call).
"""

import json
import os
import re

__all__ = ["verify", "verify_file_exists", "build_rubric", "parse_verdict",
           "DEFAULT_RUBRIC"]

# Zadane stavke rubrike (koriste se ako checklist nije dat).
DEFAULT_RUBRIC = [
    "correctness: činjenice i brojevi su tačni i provjerljivi",
    "completeness: sve što je korisnik tražio je prisutno, ništa ne fali",
    "no-hallucinated-numbers: nijedan broj/cijena/iznos nije izmišljen bez osnove",
    "matches-user-request: artefakt odgovara tačno onome što je korisnik tražio",
    "language: tekst je na bosanskom jeziku, ijekavica, latinica",
]

_SYSTEM = (
    "Ti si strogi, nezavisni verifikator (maker-checker). "
    "Dobijaš CILJ korisnika, ARTEFAKT koji je napravio drugi agent i RUBRIKU. "
    "Provjeri artefakt isključivo protiv cilja i rubrike. Budi sumnjičav: "
    "ako broj/činjenica nije potkrijepljena u artefaktu ili cilju, tretiraj kao "
    "moguću halucinaciju. Ne izmišljaj. "
    "Odgovori ISKLJUČIVO jednim JSON objektom, bez ikakvog teksta prije/poslije: "
    '{"pass": true|false, "reasons": ["..."], "fixes": ["..."]}. '
    "pass=true samo ako artefakt u potpunosti zadovoljava cilj i sve stavke rubrike. "
    "reasons = zašto (kratko, konkretno). fixes = konkretne akcije za popravku."
)


def build_rubric(checklist=None):
    """Vrati listu stavki rubrike: korisnicki checklist ili DEFAULT_RUBRIC."""
    if checklist is None:
        return list(DEFAULT_RUBRIC)
    if isinstance(checklist, str):
        # dozvoli checklist kao novi-redom/tačka-zarezom razdvojen string
        parts = [p.strip() for p in re.split(r"[\n;]+", checklist) if p.strip()]
        return parts or list(DEFAULT_RUBRIC)
    # iterable
    out = [str(x).strip() for x in checklist if str(x).strip()]
    return out or list(DEFAULT_RUBRIC)


def _extract_json(text):
    """Robusno izvuci JSON objekt iz stringa.

    1) direktni json.loads
    2) izvuci balansirani {...} (prvi otvoren do odgovarajuće zatvoren)
    3) regex fallback na najgrublji {...}
    Vrati dict ili None.
    """
    if not text:
        return None
    s = text.strip()
    # 1) cisto
    try:
        obj = json.loads(s)
        if isinstance(obj, dict):
            return obj
    except Exception:
        pass
    # 2) balansirani brace scan
    start = s.find("{")
    if start != -1:
        depth = 0
        in_str = False
        esc = False
        for i in range(start, len(s)):
            c = s[i]
            if in_str:
                if esc:
                    esc = False
                elif c == "\\":
                    esc = True
                elif c == '"':
                    in_str = False
                continue
            if c == '"':
                in_str = True
            elif c == "{":
                depth += 1
            elif c == "}":
                depth -= 1
                if depth == 0:
                    cand = s[start:i + 1]
                    try:
                        obj = json.loads(cand)
                        if isinstance(obj, dict):
                            return obj
                    except Exception:
                        break
    # 3) grubi regex fallback
    m = re.search(r"\{.*\}", s, re.DOTALL)
    if m:
        try:
            obj = json.loads(m.group(0))
            if isinstance(obj, dict):
                return obj
        except Exception:
            pass
    return None


def _norm_list(v):
    """Normalizuj polje u listu stringova."""
    if v is None:
        return []
    if isinstance(v, str):
        return [v] if v.strip() else []
    if isinstance(v, (list, tuple)):
        return [str(x) for x in v if str(x).strip()]
    return [str(v)]


def parse_verdict(text):
    """Parsiraj model output u dict; vrati (verdict_dict, parsed_ok:bool)."""
    obj = _extract_json(text)
    if obj is None:
        return {"pass": None, "err": "unparseable", "raw": (text or "")[:500]}, False
    p = obj.get("pass", obj.get("PASS", obj.get("prolaz")))
    if isinstance(p, str):
        p = p.strip().lower() in ("true", "1", "yes", "da", "ok", "pass")
    elif p is not None:
        p = bool(p)
    return {
        "pass": p,
        "reasons": _norm_list(obj.get("reasons", obj.get("razlozi"))),
        "fixes": _norm_list(obj.get("fixes", obj.get("popravke"))),
    }, True


def verify(goal, artifact_text, checklist=None, llm_call=None):
    """Provjeri artefakt protiv cilja i rubrike.

    Parametri
    ---------
    goal : str            — šta je korisnik tražio
    artifact_text : str   — tekst/sadržaj artefakta koji se provjerava
    checklist : list|str|None — stavke rubrike; None -> DEFAULT_RUBRIC
    llm_call : callable|None — llm_call(system, user) -> str

    Vraca dict:
      {"pass": True|False|None, "reasons": [...], "fixes": [...],
       "rubric": [...], "parsed": bool, "err"?: str}
    Ako llm_call nije dat: {"pass": None, "err": "no_llm", ...}.
    """
    rubric = build_rubric(checklist)
    base = {"rubric": rubric, "reasons": [], "fixes": [], "parsed": False, "pass": None}

    if not callable(llm_call):
        base["err"] = "no_llm"
        return base

    rubric_txt = "\n".join("- " + r for r in rubric)
    user = (
        "CILJ KORISNIKA:\n" + str(goal or "").strip() + "\n\n"
        "RUBRIKA:\n" + rubric_txt + "\n\n"
        "ARTEFAKT (provjeri ovo):\n<<<\n" + str(artifact_text or "") + "\n>>>\n\n"
        "Vrati SAMO JSON: "
        '{"pass": true|false, "reasons": ["..."], "fixes": ["..."]}'
    )

    try:
        raw = llm_call(_SYSTEM, user)
    except Exception as e:
        base["err"] = "llm_error: " + str(e)
        return base

    verdict, ok = parse_verdict(raw)
    base["parsed"] = ok
    base["pass"] = verdict.get("pass")
    base["reasons"] = verdict.get("reasons", [])
    base["fixes"] = verdict.get("fixes", [])
    if not ok:
        base["err"] = verdict.get("err", "unparseable")
        base["raw"] = verdict.get("raw", "")
    return base


def verify_file_exists(path):
    """Deterministička provjera da fajl postoji i nije prazan.

    Vraca {"exists": bool, "path": str, "size": int, "err": str}
    """
    try:
        real = os.path.abspath(os.path.expanduser(str(path)))
    except Exception as e:
        return {"exists": False, "path": str(path), "size": 0,
                "err": "bad_path: " + str(e)}
    if not os.path.exists(real):
        return {"exists": False, "path": real, "size": 0, "err": "not_found"}
    if not os.path.isfile(real):
        return {"exists": False, "path": real, "size": 0, "err": "not_a_file"}
    try:
        size = os.path.getsize(real)
    except Exception as e:
        return {"exists": False, "path": real, "size": 0,
                "err": "stat_error: " + str(e)}
    if size <= 0:
        return {"exists": False, "path": real, "size": 0, "err": "empty_file"}
    return {"exists": True, "path": real, "size": size, "err": ""}


# ---------------------------------------------------------------- self-test
def _self_test():
    results = []

    # 1) no_llm
    r = verify("napravi ponudu", "ponuda tekst", llm_call=None)
    results.append(("no_llm", r.get("pass") is None and r.get("err") == "no_llm", r))

    # 2) dummy llm -> canned PASS (cist JSON)
    def llm_pass(system, user):
        return '{"pass": true, "reasons": ["sve tačno"], "fixes": []}'

    r = verify("napravi ponudu", "Ponuda 252-2026, ACME, 3x Widget X1",
               llm_call=llm_pass)
    results.append(("dummy_pass", r["pass"] is True and r["parsed"]
                    and r["reasons"] == ["sve tačno"], r))

    # 3) dummy llm -> canned FAIL sa prljavim outputom (tekst + brace fallback)
    def llm_fail(system, user):
        return ('Evo moje procjene:\n```json\n'
                '{"pass": false, "reasons": ["nedostaje ukupan iznos", '
                '"broj stavki nije naveden"], "fixes": ["dodaj ukupno", '
                '"navedi 3 stavke"]}\n```\nTo je sve.')

    r = verify("napravi ponudu", "Ponuda bez ukupnog iznosa",
               checklist=["ukupno zbrojeno", "3 stavke"], llm_call=llm_fail)
    results.append(("dummy_fail_brace", r["pass"] is False and r["parsed"]
                    and len(r["fixes"]) == 2 and r["rubric"] == ["ukupno zbrojeno", "3 stavke"], r))

    # 4) custom checklist kao string
    r = verify("x", "y", checklist="prvo\n drugo; treće", llm_call=llm_pass)
    results.append(("checklist_str", r["rubric"] == ["prvo", "drugo", "treće"], r))

    # 5) unparseable output
    r = verify("x", "y", llm_call=lambda s, u: "nemam pojma")
    results.append(("unparseable", r["pass"] is None and r["err"] == "unparseable", r))

    # 6) llm_error
    def llm_boom(system, user):
        raise RuntimeError("model down")

    r = verify("x", "y", llm_call=llm_boom)
    results.append(("llm_error", r["pass"] is None
                    and str(r.get("err", "")).startswith("llm_error"), r))

    # 7) verify_file_exists — postojeci fajl (ovaj fajl)
    r = verify_file_exists(__file__)
    results.append(("file_exists", r["exists"] is True and r["size"] > 0, r))

    # 8) verify_file_exists — ne postoji
    r = verify_file_exists("/tmp/definitivno_ne_postoji_gama_xyz_123.txt")
    results.append(("file_missing", r["exists"] is False and r["err"] == "not_found", r))

    # 9) prazan fajl
    import tempfile
    tf = tempfile.NamedTemporaryFile(delete=False)
    tf.close()
    r = verify_file_exists(tf.name)
    results.append(("file_empty", r["exists"] is False and r["err"] == "empty_file", r))
    os.unlink(tf.name)

    passed = sum(1 for _, ok, _ in results if ok)
    total = len(results)
    print("=== gama_critic self-test ===")
    for name, ok, r in results:
        print("[%s] %-18s %s" % ("OK" if ok else "FAIL", name,
                                 json.dumps(r, ensure_ascii=False)[:180]))
    print("REZULTAT: %d/%d %s" % (passed, total, "OK" if passed == total else "FAIL"))
    return passed == total


if __name__ == "__main__":
    import sys
    sys.exit(0 if _self_test() else 1)
