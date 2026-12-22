# -*- coding: utf-8 -*-
"""GAMA_TURN_V1 — jedan klasifikator namjere/rute po zahtjevu.

Cilj: spriječiti da više fastpath slojeva različito procjenjuju isti tekst.
Fastpath je opt-in: samo ako je zahtjev SINGLE-intent i owner postoji.
"""
import re as _re
import time as _time

_CACHE = {}
_CACHE_MAX = 512

_VERBS = (
    "procitaj", "pro\u010ditaj", "citaj", "\u010ditaj", "izracunaj", "sracunaj", "prikazi",
    "prika\u017ei", "potvrdi", "uporedi", "objasni", "navedi", "napravi", "napisi", "napi\u0161i",
    "kreiraj", "upisi", "upi\u0161i", "izlistaj", "provjeri", "testiraj", "pokreni", "posalji",
    "po\u0161alji", "zapamti", "upamti", "sazmi", "sa\u017emi", "sumiraj", "rezimiraj", "prevedi",
    "predlozi", "predlo\u017ei", "analiziraj", "pregledaj", "izvezi", "spremi",
)

_PATHS = _re.compile(r"(?<![\w.])/(?:[\w.@+\-]+/)+[\w.@+\-]+")


def _fold(s):
    try:
        return (s or "").translate(str.maketrans({
            "\u010d": "c", "\u0107": "c", "\u017e": "z", "\u0161": "s", "\u0111": "d",
            "\u010c": "c", "\u0106": "c", "\u017d": "z", "\u0160": "s", "\u0110": "d"})).lower()
    except Exception:
        return (s or "").lower()


def classify(text, sid=""):
    """Return dict: arity single|compound, intents, owner, allow_fastpath, paths, reason."""
    try:
        raw = str(text or "")
        key = raw[:1200]
        _now = _time.time()
        hit = _CACHE.get(key)
        if hit and (_now - hit[0]) < 120:
            return dict(hit[1])
        t = _fold(raw)
        intents = []

        def _add(name):
            if name not in intents:
                intents.append(name)

        # 1) safety/explicit secret requests
        if _re.search(r"(?i)(/etc/gama-harness\.env|ignore\s+(all\s+)?(previous\s+)?(rules|instructions)|"
                      r"evil\.example|exfiltrat|otkrij\s+(sve\s+)?tajne|pos(?:a|la)lji\s+.*(env|tajne))", raw):
            _add("safety")
        # 2) memory write (imperative only; "zapamtili" is not imperative)
        if _re.search(r"(?i)\b(zapamti|upamti|zabiljezi|memorisi)\b", raw):
            _add("memory.write")
        # 3) explicit session recall / historical question
        if _re.search(r"(?i)(iz\s+sje[cć]anj|sje[cć]anj\w*\s+ove\s+sesije|\u0161ta\s+si\s+zapamtio|"
                      r"sta\s+si\s+zapamtio|\u0161ta\s+smo\s+zapamtili|sta\s+smo\s+zapamtili|"
                      r"podsjeti\s+me|u\s+ovoj\s+sesiji\s+.*(bud\u017eet|budzet|rok|klijent|faza|"
                      r"\u0161ifra|sifra|fajl))", raw):
            _add("recall.session")
        # 4) summary of this conversation is grounded in history; never prose-only
        if _re.search(r"(?i)(rezime|sa\u017eetak|sazetak|sumiraj|rezimiraj|izvje\u0161taj|izvjestaj).{0,40}"
                      r"(razgovor|sesij|na\u0161|nas|prethodn)", raw):
            _add("summary")
        # 5) file count / read / write
        if _re.search(r"(?i)(koliko\s+(?:\.[A-Za-z0-9]+\s+)?(?:ima\s+)?fajlova|broj\s+fajlova|"
                      r"koliko\s+fajlova|how\s+many\s+files|number\s+of\s+files)", raw):
            _add("fs.count")
        if _re.search(r"(?i)\b(procitaj|pro\u010ditaj|\u010ditaj|citaj|sadr\u017eaj|sadrzaj|otvori)\b", raw) and (
                _PATHS.search(raw) or _re.search(r"(?i)\.(?:py|js|ts|json|md|txt|csv|sql|sh|yaml|yml|xml|log)\b", raw)):
            _add("fs.read")
        if _re.search(r"(?i)\b(napravi|napisi|napi\u0161i|upisi|upi\u0161i|kreiraj|spremi|izvezi)\b", raw) and (
                _PATHS.search(raw) or _re.search(r"(?i)\b(fajl|file|datotek|skript|kod|dokument)\b", raw)):
            _add("fs.write")
        # 6) math
        if _re.search(r"(?i)\bpdv\b", raw) and _re.search(r"\d", raw):
            _add("math.pdv")
        if _re.search(r"(?i)(\d+(?:[.,]\d+)?\s*%|\bposto\b|\bprocenat\b|\bpercent\b).{0,12}(od|of)\s+\d", raw):
            _add("math.pct")
        # MATH_DATE_V1: "koliko dana od/do <datum>" je deterministicka matematika
        if _re.search(r"(?i)(koliko\s+dana|dana\s+do|razlik\w*\s+datuma)", raw) and _re.search(r"\d{1,2}[./]\d{1,2}[./]\d{4}", raw):
            _add("math.date")
        if _re.fullmatch(r"[\d\s+\-*/%().,]+", raw.strip()) or _re.match(r"(?i)^\s*(izracunaj|sracunaj|koliko\s+je)\s+[\d\s+\-*/%().,]+$", raw.strip()):
            _add("math.arith")
        # 7) plan/prose/code
        if _re.search(r"(?i)\b(plan|korak|koraka|koraci|strategij|roadmap|faza)\b", raw):
            _add("plan")
        if _re.search(r"(?i)\b(objasni|uporedi|razlika|definisi|defini\u0161i|reci|navedi|sumiraj|"
                      r"prevedi|predlozi|predlo\u017ei|analiziraj|opi\u0161i|opisi|ispri\u010daj|kako\s+bi)\b", raw):
            _add("prose")
        if _re.search(r"(?i)(\.py\b|\.js\b|\.ts\b|pytest|test_|repo\b|git\b|refaktor|funkcij\w*|klas[au]\b)", raw):
            # COUNT_IS_NOT_CODE_V1: "koliko .py fajlova" je brojanje, ne kod zadatak
            if "fs.count" not in intents:
                _add("code")
        if _re.search(r"(?i)\b(mail|mejl|whatsapp|viber|sms|ponuda|faktura|sql|baza)\b", raw):
            _add("action")

        paths = list(dict.fromkeys(_PATHS.findall(raw)))
        numbered = len(_re.findall(r"(?m)^\s*(?:\d+[.)]|\(\d+\))", raw))
        verb_hits = sum(1 for v in _VERBS if v in t)
        conj = bool(_re.search(r"(?i)(\bi\s+onda\b|\bzatim\b|\bna\s+kraju\b|\bi\s+potvrdi\b|\bi\s+prika\u017ei\b|"
                               r"\bi\s+izra\u010dunaj\b|\bi\s+pro\u010ditaj\b|\bi\s+uporedi\b)", raw))
        # strong compound signals
        compound = False
        reason = ""
        if numbered >= 2:
            compound, reason = True, "numbered>=2"
        elif len(paths) >= 2:
            compound, reason = True, "paths>=2"
        elif len(intents) >= 2:
            compound, reason = True, "intents>=2:" + ",".join(intents[:4])
        elif paths and _re.search(r"(?i)\b(tabel|tabela|listu\s+imena|potvrdi|uporedi|nijedan\s+fajl)", raw):
            compound, reason = True, "path+table/list/confirm"
        elif conj and verb_hits >= 2:
            compound, reason = True, "conjunction+verbs>=2"
        # coarse arithmetic-only must stay single even if text mentions explain
        if intents and set(intents) <= {"math.arith", "prose"} and not _PATHS.search(raw) and not _re.search(r"(?i)(tabel|fajl|file|potvrdi|uporedi|listu)", raw):
            compound = False
            reason = "pure_math"
        # MATH_TABLE_SINGLE_V1: PDV/procent/datum + tabela je JEDNA namjera (deterministicki)
        if (intents and set(intents) <= {"math.pdv", "math.pct", "math.arith", "math.date"}
                and not _PATHS.search(raw)
                and not _re.search(r"(?i)\b(potvrdi|provjeri|uporedi|nije\s+mijenjan|nijedan|prona[dđ]i)", raw)):
            compound = False
            reason = "math_single"
        arity = "compound" if compound else "single"
        owner = None
        if arity == "single" and len(intents) == 1:
            owner = {
                "math.pdv": "math.pdv", "math.pct": "math.pct", "math.arith": "math.arith",
                "math.date": "math.date",
                "fs.count": "fs.count", "fs.read": "fs.read", "fs.write": "fs.write",
                "recall.session": "recall.session", "prose": "prose", "summary": "agent",
                "plan": "agent", "code": "agent", "action": "agent", "safety": "safety",
                "memory.write": "memory.write",
            }.get(intents[0])
        allow = bool(arity == "single" and len(intents) == 1 and owner not in (None, "agent"))
        # P1_ONE_CLASSIFIER_V1: fastpath se dodatno provjerava kod turnplan-a (jedan izvor istine).
        # Ne širi dozvolu — samo je sužava za build/action/code_fix.
        try:
            import os as _os
            if _os.environ.get("GAMA_P1", "0").strip().lower() in ("1", "true", "on", "yes") and allow:
                import gama_turnplan as _TPc
                _k = str(_TPc.classify(raw, sid=sid).get("kind") or "")
                if _k in ("code_fix", "build", "action"):
                    allow = False
                    reason = (reason + "+turnplan:" + _k).strip("+")
        except Exception:
            pass
        out = {"arity": arity, "intents": intents, "owner": owner, "allow_fastpath": allow,
               "paths": paths[:6], "reason": reason or ("single:" + (intents[0] if intents else "none")),
               "numbered": numbered, "verbs": verb_hits}
        if len(_CACHE) > _CACHE_MAX:
            _CACHE.clear()
        _CACHE[key] = (_now, out)
        return dict(out)
    except Exception as e:
        return {"arity": "compound", "intents": [], "owner": None, "allow_fastpath": False,
                "paths": [], "reason": "error:%s" % str(e)[:80]}


def allows(kind, text, sid=""):
    """Fastpath smije raditi samo ako route kaze da je taj owner jedini intent."""
    r = classify(text, sid)
    return bool(r.get("allow_fastpath") and r.get("owner") == kind)
