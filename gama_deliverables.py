# -*- coding: utf-8 -*-
"""Generic deliverable/output path extraction za task instrukcije (stdlib-only).

Namjena: iz teksta zadatka izvuci APSOLUTNE putanje na koje solver treba da
UPISE rezultat (deliverable/output fajl), a ne ulazne/dataset putanje.

- extract_output_paths(text, max_paths=8) -> list[str]
- format_deliverable_hint(paths) -> str   (kratak bosanski sistemski hint)
- check_paths_cmd(paths) -> str           (shell one-liner: OK size / MISSING/EMPTY)

Nijedna funkcija nikad ne baca izuzetak; na problem vraca prazno/parcijalno.
"""

from __future__ import annotations

import re

__all__ = ["extract_output_paths", "format_deliverable_hint", "check_paths_cmd"]

# ---------------------------------------------------------------------------
# Konfiguracija (konzervativna)
# ---------------------------------------------------------------------------

# Apsolutne putanje: pocinju sa / i nemaju razmake.
_PATH_RE = re.compile(r"/[^\s`()<>|\[\]{}]+")

# Izlazni glagoli/fraze (verb + prijedlog "to/in/at/as").
_OUT_VERB_PREP = re.compile(
    r"(?is)\b(?:write|save|create|output|produce|deliver|place|store|put|dump|"
    r"generate|emit|record|redirect)\b[^.;\n]{0,60}?"
    r"\b(?:to|in|into|at|as|onto)\b"
)

# Samostalne izlazne fraze (bez prijedloga).
_OUT_PHRASES = [
    "must exist",
    "must be located at",
    "must be saved",
    "must be created",
    "solution in the file",
    "saved as",
    "save as",
    "output file",
    "output path",
    "output to",
    "output:",
    "deliverable",
    "write the file",
    "write your",
    "write me",
    "write a file",
    "write the answer",
    "write the output",
    "save your",
    "save the output",
    "save the answer",
    "create the file",
    "create a file",
    "created at",
    "produced at",
    "place your",
    "store your",
    "final answer",
    "expected output",
    "expected file",
    "answer to",
    "answer in",
    "solution to",
    "solution in",
    "solution file",
    "submit to",
    "submit at",
    "submit as",
    "submit your",
    "put your",
    "dump to",
    "dump into",
    "produce a file",
    "output of your program",
    "output of your solution",
    "output of the program",
    "output to the file",
    "redirect to",
    "redirect output",
    "place the answer",
    # bosanski izlazni cue-ovi
    "upi\u0161i",
    "upisi",
    "zapi\u0161i",
    "zapisi",
    "sa\u010duvaj",
    "sacuvaj",
    "spremi",
    "pohrani",
    "izlaz",
    "rezultat u",
    "u datoteku",
    "u fajl",
    "u file",
    "datoteka",
    "fajl mora",
    "mora postojati",
    "mora biti",
]

# Fraze koje oznacavaju ULAZ (existing dataset i sl.).
_INPUT_PHRASES = [
    "read",
    "input",
    "given",
    "located at",
    "contains",
    "fetch",
    "download",
    "examples in",
    "example in",
    "verify against",
    "compare against",
    "existing",
    "dataset",
    "load from",
    "open the file",
    "source file",
    "input file",
    "provided in",
    "given in",
    "you are given",
    "available at",
    "can be found at",
    "is located at",
    "points to",
    "refers to",
]

# NEGATION_CUES_V1: "do not modify /app/tests/test.py" nije izlazni deliverable.
_NEGATION_CUES = [
    "do not modify", "do not edit", "do not change", "do not touch",
    "do not alter", "do not overwrite", "do not delete", "do not remove",
    "don't modify", "don't edit", "don't change", "don't touch",
    "must not modify", "must not edit", "must not change", "must not touch",
    "without modifying", "without editing", "without changing",
    "ne mijenjaj", "ne mijenjati", "ne diraj", "ne dirati", "ne brisi", "ne brisati",
    "ne prepisuj", "ne mijenjajte",
]

_LOOKBACK = 100  # znakova prije putanje
_URL_RE = re.compile(r"(?i)\b(?:https?|ftp|mailto|ssh)://")
_STRIP_CHARS = ".,;:!?`'\"\u2019\u201d)]}>"


def _normalize(text):
    """None/non-str -> ''; strip; ublazi sve navodnike u backtick."""
    if not isinstance(text, str):
        return ""
    t = text.strip()
    for q in ('"', "'", "\u2018", "\u2019", "\u201c", "\u201d", "\u0060"):
        t = t.replace(q, "\u0060")
    return t


def _strip_path(raw):
    """Skini trailing interpunkciju/navodnike sa putanje."""
    p = raw
    while p and p[-1] in _STRIP_CHARS:
        p = p[:-1]
    return p


def _looks_like_file(path):
    """Da li putanja lici na fajl (ime + tacka ekstenzija)?"""
    if path.endswith("/"):
        return False
    base = path.rsplit("/", 1)[-1]
    if not base:
        return False
    parts = base.rsplit(".", 1)
    if len(parts) != 2:
        return False
    name, ext = parts
    if not name or not ext:
        return False
    return bool(re.fullmatch(r"[A-Za-z0-9_+-]+", ext))


def _has_output_cue(window):
    if not window:
        return False
    w = window.lower()
    if _OUT_VERB_PREP.search(w):
        return True
    return any(phrase in w for phrase in _OUT_PHRASES)


def _has_negation_cue(window):
    if not window:
        return False
    w = window.lower()
    return any(phrase in w for phrase in _NEGATION_CUES)


def _has_input_cue_strong(window):
    """Strogo ulazni cue (iskljucuje putanju)."""
    if not window:
        return False
    w = window.lower()
    strong = [
        "read from",
        "read the",
        "input file",
        "input is",
        "input at",
        "from the file",
        "from file",
        "you are given",
        "given in",
        "given as",
        "given at",
        "given the file",
        "verify against",
        "compare against",
        "fetch from",
        "download from",
        "load from",
        "examples in",
        "example in",
        "examples are",
        "the examples",
        "dataset is",
        "dataset at",
        "dataset in",
        "provided in",
        "provided at",
        "provided as",
        "is provided",
        "existing file",
        "already exists",
        "already contains",
        "points to",
        "refers to",
        "source file",
        "open the file",
        "available at",
        "can be found at",
    ]
    for phrase in strong:
        if phrase in w:
            return True
    if re.search(r"\bcontains\b", w):
        return True
    return False


def _nearest_out_pos(window):
    w = window.lower()
    pos = -1
    m = _OUT_VERB_PREP.search(w)
    if m:
        pos = max(pos, m.start())
    for phrase in _OUT_PHRASES:
        i = w.rfind(phrase)
        if i > pos:
            pos = i
    return pos


def _nearest_in_pos(window):
    w = window.lower()
    pos = -1
    for phrase in _INPUT_PHRASES:
        i = w.rfind(phrase)
        if i > pos:
            pos = i
    return pos


def _window_before(norm, start):
    """~100 znakova prije putanje, skraceno na granicu recenice."""
    win = norm[max(0, start - _LOOKBACK):start]
    cut = max(win.rfind(". "), win.rfind("\n"))
    if cut != -1:
        tail = win[cut + 2:]
        if tail.strip():
            win = tail
    return win


def extract_output_paths(text, max_paths=8):
    """Izvuci apsolutne output/deliverable putanje iz teksta instrukcije.

    Vraca listu jedinstvenih putanja (prvo-vidjeno-prvo), najvise max_paths.
    Nikad ne baca izuzetak.
    """
    try:
        if max_paths is None:
            max_paths = 8
        try:
            max_paths = int(max_paths)
        except (TypeError, ValueError):
            max_paths = 8
        if max_paths <= 0:
            return []

        norm = _normalize(text)
        if not norm:
            return []

        results = []
        seen = set()

        for match in _PATH_RE.finditer(norm):
            raw = match.group(0)
            start = match.start()
            if not raw or not raw.startswith("/"):
                continue

            path = _strip_path(raw)
            if not path or len(path) < 2:
                continue

            if "*" in path or "?" in path:
                continue

            prefix = norm[:start]
            if "://" in prefix[-40:] or "://" in path:
                continue

            window = _window_before(norm, start)

            if _has_negation_cue(window):
                continue

            has_out = _has_output_cue(window)
            has_in = _has_input_cue_strong(window)

            if not has_out:
                continue

            if has_in:
                nearest_out = _nearest_out_pos(window)
                nearest_in = _nearest_in_pos(window)
                if nearest_in > nearest_out:
                    continue

            if path in seen:
                continue
            seen.add(path)
            results.append(path)
            if len(results) >= max_paths:
                break

        return results
    except Exception:
        return []


def format_deliverable_hint(paths):
    """Kratak bosanski sistemski hint sa ocekivanim output fajlovima.

    Vraca '' ako je lista prazna.
    """
    try:
        if not paths:
            return ""
        clean = [p for p in paths if isinstance(p, str) and p.strip()]
        if not clean:
            return ""
        lines = ["OCEKIVANI IZLAZNI FAJLOVI (deliverables):"]
        for p in clean:
            lines.append("  - " + p)
        lines.append(
            "Prije konacnog odgovora OBAVEZNO provjeri (npr. `ls -l` ili `test -s`) "
            "da svaki navedeni fajl POSTOJI i da NIJE prazan; ako fali ili je prazan, "
            "upisi rezultat u njega."
        )
        return "\n".join(lines)
    except Exception:
        return ""


def _shell_quote(s):
    """Sigurno citiranje za /bin/sh (single-quote)."""
    return "'" + s.replace("'", "'\\''") + "'"


def check_paths_cmd(paths):
    """Shell one-liner: za svaku putanju ispise OK <size> ili MISSING/EMPTY.

    Vraca '' ako je lista prazna. Sigurno citirano.
    """
    try:
        if not paths:
            return ""
        clean = [p for p in paths if isinstance(p, str) and p.strip()]
        if not clean:
            return ""
        parts = []
        for p in clean:
            q = _shell_quote(p)
            label = _shell_quote(p)
            parts.append(
                "if [ -f {q} ]; then if [ -s {q} ]; then "
                "echo {lbl} OK $(wc -c < {q} | tr -d ' '); "
                "else echo {lbl} EMPTY; fi; else echo {lbl} MISSING; fi".format(
                    q=q, lbl=label
                )
            )
        return "; ".join(parts)
    except Exception:
        return ""
