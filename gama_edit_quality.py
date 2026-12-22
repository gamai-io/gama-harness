# -*- coding: utf-8 -*-
"""EDIT_QUALITY_V1 (2026-12-04): deterministicki gate-ovi za kwalitet izmjena (bez LLM-a).

Cilj: smanjiti "prazan patch" (~29%) i "pogresnu funkciju" (~17%) iz taksonomije.

Gate-ovi (svi deterministicki, testabilni in-process):
  1. EDIT_UNIQUE_OLD      : `old` se javlja >1x a replace_all nije dat -> odbij + trazi 3+ linije konteksta.
  2. EDIT_IN_CHANGED_FUNC : izmjena dira funkciju koja nije pomenuta -> SAMO upozorenje (ne blokira).
  3. NO_OP_EDIT          : old==new ili razlika samo u whitespace -> odbij (ne mijenja ponasanje).
  4. SIBLING_HINT        : issue tekst pominje simptom ("X fails") a u repou postoji test koji sadrzi X
                            -> hint "test <put>::<test> pokriva ovaj simptom — procitaj ga".
  5. DELETE_FIRST_hint   : 2 pokusaja u istom fajlu nisu promijenila nijedan test ishod
                            -> hint "probaj ukloniti/pojednostaviti kod umjesto dodavanja".

Nijedna funkcija ovdje ne pise na disk (osim read-only skeniranja testova za SIBLING_HINT).
Integracija u gama_harness.py: gate 1-3 u fs_edit bloku; gate 4-5 kao hint poruke u agent-loopu.
"""
import os
import re

# ---------------------------------------------------------------------------
# Gate 1: EDIT_UNIQUE_OLD
# ---------------------------------------------------------------------------
_MIN_CONTEXT_LINES = 3


def check_unique_old(text, old, replace_all=False):
    """EDIT_UNIQUE_OLD: ako se `old` javlja >1x i replace_all nije dat -> odbij.

    Vraca {"ok": True} kad je izmjena dozvoljena, ili
           {"ok": False, "gate": "edit_unique_old", "count": N, "lines": [...], "err": "..."}.
    Poruka trazi specificniji kontekst (3+ linije).
    """
    old = str(old or "")
    if not old:
        return {"ok": False, "gate": "edit_unique_old", "err": "nema old", "count": 0}
    if replace_all:
        return {"ok": True, "gate": "edit_unique_old", "count": text.count(old)}
    cnt = text.count(old)
    if cnt <= 1:
        return {"ok": True, "gate": "edit_unique_old", "count": cnt}
    lines = []
    pos = 0
    while True:
        k = text.find(old, pos)
        if k < 0:
            break
        lines.append(text.count("\n", 0, k) + 1)
        pos = k + len(old)
    return {
        "ok": False, "gate": "edit_unique_old", "count": cnt, "lines": lines[:20],
        "err": ("old se javlja %dx u fajlu (linije %s). Posalji SPECIFICNIJI `old` sa 3+ "
                "susjedne linije konteksta (dovoljno da bude jedinstven), ili replace_all=true "
                "ako STVARNO zelis sve pojave." % (cnt, ", ".join(str(x) for x in lines[:8]))),
    }


# ---------------------------------------------------------------------------
# Gate 3: NO_OP_EDIT
# ---------------------------------------------------------------------------
_WS_RE = re.compile(r"\s+")


def check_noop(old, new):
    """NO_OP_EDIT: old==new ili se razlikuju samo u whitespace -> odbij.

    Vraca {"ok": False, "gate": "no_op_edit", "err": "..."} kad je no-op,
           {"ok": True} kad izmjena nesto mijenja.
    """
    old = str(old if old is not None else "")
    new = str(new if new is not None else "")
    if old == new:
        return {"ok": False, "gate": "no_op_edit",
                "err": "izmjena ne mijenja ponasanje (old == new)"}
    if _WS_RE.sub("", old) == _WS_RE.sub("", new):
        return {"ok": False, "gate": "no_op_edit",
                "err": "izmjena ne mijenja ponasanje (razlika je samo u whitespace)"}
    return {"ok": True, "gate": "no_op_edit"}


# ---------------------------------------------------------------------------
# Gate 2: EDIT_IN_CHANGED_FUNC  (samo upozorenje)
# ---------------------------------------------------------------------------
_DEF_RE = re.compile(r"^\s*(?:async\s+)?def\s+([A-Za-z_]\w*)")
_FUNC_WORD_RE = re.compile(r"[A-Za-z_]\w{2,}")


def _line_of(text, pos):
    return text.count("\n", 0, max(0, pos)) + 1


def enclosing_func(text, line_no):
    """Vrati ime funkcije koja sadrzi datu liniju (do 1 bazna), ili None (module scope)."""
    try:
        lines = text.splitlines()
        for i in range(min(int(line_no) - 1, len(lines) - 1), -1, -1):
            m = _DEF_RE.match(lines[i])
            if m:
                return m.group(1)
    except Exception:
        pass
    return None


def mentioned_funcs(reasoning):
    """Skup imena funkcija pomenutih u tekstu modela/korisnika (heuristika: def-rijec + rijeci)."""
    out = set()
    for m in _FUNC_WORD_RE.finditer(str(reasoning or "")):
        out.add(m.group(0))
    return out


def check_in_changed_func(text, old, reasoning, replace_all=False):
    """EDIT_IN_CHANGED_FUNC: samo UPOZORENJE ako izmjena dira funkciju koja nije pomenuta.

    Nema blokiranja — vraca {"ok": True, "gate": ..., "warn": str|None, "func": ...}.
    Radi samo za JS/Python `def` (best-effort); kad ne moze zakljuciti, ne upozorava.
    """
    res = {"ok": True, "gate": "edit_in_changed_func", "warn": None, "func": None}
    try:
        pos = text.find(old)
        if pos < 0:
            return res
        line_no = _line_of(text, pos)
        func = enclosing_func(text, line_no)
        res["func"] = func
        if not func:
            return res  # module scope — ne upozoravaj
        why = str(reasoning or "")
        if not why.strip():
            return res
        ment = mentioned_funcs(why)
        # funkcija je "pomenuta" ako se ime pojavljuje kao citava rijec ili je ocigledno fokus
        if func in ment or ("def " + func) in why or (func + "(") in why:
            return res
        # nijedan def nije pomenut eksplicitno, ali je funkcija jedina def u fokusu -> ok
        res["warn"] = ("EDIT_IN_CHANGED_FUNC: izmjena je u funkciji `%s` koja nije pomenuta u "
                       "zahtjevu/razmisljanju. Provjeri da ne diras pogresnu funkciju." % func)
    except Exception:
        pass
    return res


# ---------------------------------------------------------------------------
# Gate 4: SIBLING_HINT  (deterministicki, read-only sken testova)
# ---------------------------------------------------------------------------
_SYMPTOM_RES = [
    re.compile(r"([A-Za-z_][\w.\-]{2,})\s+(?:fails?|failing|faled|breaks?|broken|crash(?:es)?)\b", re.I),
    re.compile(r"\b(?:test|build|import|login|checkout|parse|route|endpoint)\s+(?:for\s+)?([A-Za-z_][\w.\-]{2,})\s+(?:fails?|broken)\b", re.I),
    re.compile(r"\b([A-Za-z_][\w.\-]{2,})\s+(?:ne radi|ne rade|pada|pucaju|kvarna)\b", re.I),
]


def extract_symptoms(issue_text):
    """Iz issue teksta izvuci kljucne identifikatore simptoma (imena koja 'fail-uju')."""
    found = []
    seen = set()
    for rx in _SYMPTOM_RES:
        for m in rx.finditer(str(issue_text or "")):
            tok = m.group(1).strip("`'\".,;:()[]")
            low = tok.lower()
            if low in seen or len(tok) < 3:
                continue
            seen.add(low)
            found.append(tok)
    return found


_TEST_FILE_RE = re.compile(r"(^test_.*\.py$|.*_test\.py$|.*\.test\.(?:js|ts|tsx|jsx)$|.*\.spec\.(?:js|ts|tsx|jsx)$)")


def _iter_test_files(repo, cap=400):
    n = 0
    for root, dirs, files in os.walk(repo):
        # preskoci teske/sumne foldere
        dirs[:] = [d for d in dirs if d not in (".git", "node_modules", ".venv", "venv", "__pycache__",
                                                 ".tox", "build", "dist", ".mypy_cache", ".pytest_cache")]
        for fn in files:
            if _TEST_FILE_RE.match(fn):
                yield os.path.join(root, fn)
                n += 1
                if n >= cap:
                    return


def _defs_in_file(path):
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            txt = f.read()
    except Exception:
        return "", []
    defs = [m.group(1) for m in re.finditer(r"^\s*(?:async\s+)?def\s+([A-Za-z_]\w*)", txt, re.M)]
    defs += [m.group(1) for m in re.finditer(r"^\s*(?:it|test)\s*\(\s*['\"]([^'\"]+)['\"]", txt, re.M)]
    return txt, defs


def find_sibling_test(repo, issue_text):
    """SIBLING_HINT: vrati dict {path, test, symptom} za prvi test koji pokriva simptom, ili {}."""
    if not repo or not os.path.isdir(repo):
        return {}
    symptoms = extract_symptoms(issue_text)
    if not symptoms:
        return {}
    low_syms = [(s, s.lower()) for s in symptoms]
    try:
        for path in _iter_test_files(repo):
            txt, defs = _defs_in_file(path)
            low = txt.lower()
            for orig, s in low_syms:
                if s not in low:
                    continue
                # nadji test koji sadrzi simptom (ili po imenu testa, ili preko def bloka)
                test_name = ""
                for d in defs:
                    if s in d.lower():
                        test_name = d
                        break
                if not test_name:
                    # pripisati simptom najblizoj def liniji prije pojave simptoma
                    try:
                        idx = low.index(s)
                        head = txt[:idx]
                        mdefs = list(re.finditer(r"^\s*(?:async\s+)?def\s+([A-Za-z_]\w*)", head, re.M))
                        mjs = list(re.finditer(r"^\s*(?:it|test)\s*\(\s*['\"]([^'\"]+)['\"]", head, re.M))
                        if mdefs and (not mjs or mdefs[-1].start() > mjs[-1].start()):
                            test_name = mdefs[-1].group(1)
                        elif mjs:
                            test_name = mjs[-1].group(1)
                    except Exception:
                        test_name = ""
                return {"path": os.path.relpath(path, repo), "test": test_name or "?", "symptom": orig}
    except Exception:
        return {}
    return {}


def sibling_hint_line(repo, issue_text):
    """SIBLING_HINT kao jedna linija za prompt (ili "" ako nema pokrivenog simptoma)."""
    r = find_sibling_test(repo, issue_text)
    if not r:
        return ""
    return "test %s::%s pokriva ovaj simptom — procitaj ga" % (r.get("path"), r.get("test"))


# ---------------------------------------------------------------------------
# Gate 5: DELETE_FIRST_hint
# ---------------------------------------------------------------------------
def delete_first_hint(attempts):
    """DELETE_FIRST_hint: 2 pokusaja u istom fajlu bez promjene ijednog test ishoda -> hint.

    `attempts`: lista dict-ova {"path": str, "test_outcome": hashable|None} hronoloski.
    Vraca hint string kad su ZADNJA 2 pokusaja istog fajla imala iste (nepromijenjene) test
    ishode (i barem jedan nije None), inace "".
    """
    try:
        a = [x for x in (attempts or []) if isinstance(x, dict) and x.get("path")]
    except Exception:
        return ""
    if len(a) < 2:
        return ""
    last, prev = a[-1], a[-2]
    if last.get("path") != prev.get("path"):
        return ""
    o1, o2 = prev.get("test_outcome"), last.get("test_outcome")
    if o1 is None or o2 is None:
        return ""
    if o1 != o2:
        return ""
    return ("DELETE_FIRST: 2 pokusaja u istom fajlu (%s) nisu promijenila nijedan test ishod. "
            "Probaj UKLONITI/POJEDNOSTAVITI kod umjesto dodavanja." % os.path.basename(str(last["path"])))
