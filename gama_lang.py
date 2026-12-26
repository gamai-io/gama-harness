# -*- coding: utf-8 -*-
"""gama_lang.py — LANGUAGE_DETECT_V1 + LANGUAGE_LOCK_V1 + mini i18n catalog.

General language layer for GAMA harness:
- detect(text, sid) -> {"lang": "bs|hr|sr|en|...", "conf": float, "source": str}
  Uses script detection, weighted function-word / lexeme scoring for English vs
  Bosnian/Croatian/Serbian, session inheritance for short follow-ups, and never
  lets paths/URLs/code identifiers dominate the decision.
- lock(lang) -> strongest user-facing LANGUAGE_LOCK instruction appended to the
  end of system prompts (overrides older hardcoded "bosanski" text).
- t(lang, key, **kw) -> localized short canned answer (bs default, en supported).
"""
import os
import re
import threading
import time



_LOCK = threading.Lock()
_MAX = 1000
_SID_LANG = {}      # sid -> {"lang": str, "ts": float}
_SID_LAST = {}      # sid -> last user text (short, for debugging only)
_LAST = {"lang": "en", "ts": 0.0, "text": ""}

_FOLD_TBL = str.maketrans({
    "č": "c", "ć": "c", "š": "s", "ž": "z", "đ": "d",
    "Č": "c", "Ć": "c", "Š": "s", "Ž": "z", "Đ": "d",
})

_EN_WORDS = {
    "the", "is", "are", "am", "was", "were", "be", "been", "being", "to", "of", "and", "or",
    "for", "with", "without", "from", "into", "on", "in", "at", "by", "about", "as", "this",
    "that", "these", "those", "it", "its", "my", "me", "you", "your", "we", "our", "they",
    "their", "he", "she", "his", "her", "can", "could", "would", "should", "will", "shall",
    "may", "might", "must", "do", "does", "did", "done", "have", "has", "had", "please",
    "hello", "hi", "hey", "thanks", "thank", "good", "morning", "evening", "what", "which",
    "who", "where", "when", "why", "how", "explain", "describe", "tell", "show", "make",
    "build", "create", "write", "read", "find", "search", "list", "run", "use", "using",
    "app", "application", "website", "web", "site", "file", "files", "code", "function",
    "script", "program", "project", "report", "document", "email", "message", "table",
    "data", "database", "error", "bug", "fix", "change", "update", "delete", "remove",
    "need", "want", "like", "just", "only", "also", "then", "after", "before", "here",
    "there", "yes", "yes", "sure", "ok", "okay", "again", "please", "help", "difference",
    "between", "compare", "please", "working", "works", "not", "no", "don't", "do not",
}
_SL_WORDS = {
    "je", "su", "sam", "si", "smo", "ste", "da", "li", "se", "u", "na", "za", "od", "do",
    "po", "sa", "su", "ne", "nemoj", "bez", "i", "a", "ali", "ili", "ako", "kad", "kada",
    "kako", "zasto", "zasto", "sta", "sto", "ko", "koji", "koja", "koje", "gdje", "gde",
    "ovdje", "tamo", "to", "taj", "ta", "te", "oni", "ona", "ono", "mi", "vi", "nisu",
    "nije", "bilo", "bila", "bilo", "treba", "trebam", "hocu", "hoces", "zelim", "mozes",
    "moze", "molim", "hvala", "zdravo", "cao", "pozdrav", "dobar", "dobro", "jutro", "dan",
    "vece", "napravi", "napraviti", "napis", "napisati", "kreiraj", "kreirati", "izradi",
    "izraditi", "generisi", "generisati", "dodaj", "dodati", "popravi", "popraviti",
    "ispravi", "ispraviti", "promijeni", "promijeniti", "izmijeni", "izmijeniti", "obrisi",
    "ukloni", "procitaj", "procitas", "pokazi", "prikazi", "izlistaj", "pretrazi", "istrazi",
    "objasni", "uporedi", "poredi", "razlika", "razlike", "izmedju", "izmedu", "fajl",
    "fajlova", "fajlovi", "datoteka", "aplikacija", "aplikaciju", "aplikacije", "sajt",
    "sajtova", "stranica", "stranicu", "stranice", "program", "programa", "skripta",
    "skriptu", "funkcija", "funkciju", "funkcije", "kod", "koda", "kodu", "projekat",
    "projekta", "repo", "repou", "izvjestaj", "izvjestaja", "dokument", "dokumenta",
    "tabela", "tabelu", "tabelom", "podaci", "podataka", "baza", "baze", "bazu", "greska",
    "gresku", "bug", "test", "testove", "testovi", "pitanje", "odgovor", "pomoc", "pomogni",
    "kako", "radi", "rade", "sta", "zasto", "mora", "moras", "moze", "mozemo", "sve",
    "jos", "malo", "dobro", "lijepo", "lijepe", "lijepse", "brzo", "sada", "poslije",
    "prije", "danas", "juce", "sutra", "vrijeme", "vremena", "posao", "posla", "uradi",
    "urade", "urade", "uraditi", "probaj", "proba", "reci", "kazi", "pisi", "pisanje",
    "hajde", "ajde", "de", "kreni", "nastavi", "gotovo", "radi", "jel", "li",
}
_SL_WORDS |= {
    "optimiziraj", "optimizirajte", "optimizirati", "ovaj", "ova", "ovo", "ove", "ovih", "ovim",
    "upit", "upita", "upitu", "upite", "upitima", "tabela", "tabele", "tabelu", "tabeli",
    "uporedi", "uporedite", "poredi", "poredite", "istrazi", "istrazite", "pretrazi", "pretrazite",
    "obrisi", "obrisite", "preimenuj", "preimenujte", "premjesti", "premjestite", "posalji", "posaljite",
    "zapamti", "zapamtite", "zaboravi", "napisi", "napise", "napisu", "napisite", "napravio", "napravila",
    "uradi", "urade", "urade", "uraditi", "koristi", "koristite", "upotrijebi", "upotrebljavaj",
    "prevedi", "prevesti", "prevod", "prijevod", "prepričaj", "prepricaj", "rezimiraj", "sumiraj",
}
_EN_HINT = {"the", "and", "with", "this", "that", "what", "how", "why", "create", "build",
            "make", "write", "please", "explain", "show", "find", "file", "app", "using", "for", "to", "of"}
_SL_HINT = {"je", "su", "na", "za", "od", "li", "se", "sta", "kako", "zasto", "napravi",
            "napis", "fajl", "aplikacij", "molim", "hvala", "zdravo", "cao", "u", "sa", "iz",
            "ili", "ali", "koji", "koja", "koje", "gdje", "gde", "hajde", "ajde"}
_HR_HINT = {"tisuću", "tisuća", "vrijeme", "uvijek", "uvijek", "gdje", "što", "nije", "biti",
            "prije", "poslije", "uvjet", "sve", "tko"}
_SR_HINT = {"hiljadu", "hiljada", "vreme", "uvek", "gde", "šta", "nije", "biti", "pre",
            "posle", "uslov", "sve", "ko"}

def _external_mode():
    try:
        return (str(os.environ.get("GAMA_PROFILE", "")).strip().lower() == "external"
                or str(os.environ.get("GAMA_PUBLIC", "0")).strip().lower() in ("1", "true", "on", "yes")
                or str(os.environ.get("GAMA_EXTERNAL", "0")).strip().lower() in ("1", "true", "on", "yes"))
    except Exception:
        return False


if _external_mode():
    # Standalone/product mode: common English coding words must not count as Bosnian.
    _SL_WORDS -= {"do", "to", "test", "testove", "testovi", "kod", "koda", "kodu", "repo", "repou",
                  "program", "programa", "projekat", "projekta", "radi", "rade", "sve", "de"}
    _SL_HINT -= {"do"}
    _EN_WORDS |= {"test", "tests", "code", "repo", "repository", "file", "files", "continue",
                  "start", "stop", "run", "fix", "review", "commit", "branch", "merge",
                  "approval", "permission", "build", "create", "make", "write", "read", "list",
                  "show", "find", "search", "edit", "change", "return", "output", "error"}


_EN_WORDS |= {
    "send", "an", "section", "sections", "words", "word", "exactly", "steps", "step",
    "article", "articles", "quote", "summary", "numbered", "remember", "memory", "sentence",
    "sentences", "paragraph", "paragraphs", "short", "long", "translate", "translation",
    "compose", "draft", "rewrite", "paraphrase", "describe",
}
_FR_HINT = {"le", "la", "les", "un", "une", "des", "du", "de", "et", "est", "sont", "dans", "pour",
            "avec", "sans", "sur", "au", "aux", "ce", "cette", "ces", "qui", "que", "quoi", "comment",
            "pourquoi", "où", "quand", "je", "tu", "il", "elle", "nous", "vous", "ils", "elles",
            "fichier", "fichiers", "dossier", "code", "fonction", "script", "programme", "erreur",
            "corriger", "créer", "créez", "créer", "écrire", "écrivez", "exécuter", "exécutez",
            "montrer", "montrez", "afficher", "affichez", "ajouter", "ajoutez", "modifier", "modifiez",
            "supprimer", "faites", "svp", "merci", "bonjour", "salut", "projet", "application", "site"}
_DE_HINT = {"der", "die", "das", "und", "ist", "sind", "ein", "eine", "für", "mit", "ohne", "auf",
            "datei", "dateien", "ordner", "code", "funktion", "skript", "programm", "fehler",
            "erstellen", "erstellen", "erzeuge", "schreiben", "schreibe", "ausführen", "führe",
            "zeigen", "zeige", "hinzufügen", "ändern", "löschen", "bitte", "danke", "hallo",
            "wie", "warum", "wo", "wann", "ich", "du", "sie", "wir", "nicht", "kein", "projekt"}
_ES_HINT = {"el", "la", "los", "las", "un", "una", "de", "del", "y", "es", "son", "en", "para",
            "con", "sin", "sobre", "archivo", "archivos", "carpeta", "código", "codigo", "función",
            "funcion", "script", "programa", "error", "crear", "crea", "escribir", "escribe",
            "ejecutar", "ejecuta", "mostrar", "muestra", "añadir", "anadir", "modificar", "borrar",
            "por", "favor", "gracias", "hola", "cómo", "como", "por", "qué", "que", "dónde", "donde",
            "yo", "tú", "usted", "nosotros", "no", "proyecto", "aplicación", "aplicacion"}
_IT_HINT = {"il", "lo", "la", "gli", "le", "un", "una", "di", "del", "e", "è", "sono", "in", "per",
            "con", "senza", "su", "file", "cartella", "codice", "funzione", "script", "programma",
            "errore", "creare", "crea", "scrivere", "scrivi", "eseguire", "esegui", "mostrare",
            "mostra", "aggiungere", "aggiungi", "modificare", "eliminare", "per", "favore",
            "grazie", "ciao", "come", "perché", "perche", "dove", "quando", "io", "tu", "lei",
            "noi", "non", "progetto", "applicazione"}
_PT_HINT = {"o", "a", "os", "as", "um", "uma", "de", "do", "da", "e", "é", "são", "em", "para",
            "com", "sem", "sobre", "arquivo", "arquivos", "pasta", "código", "codigo", "função",
            "funcao", "script", "programa", "erro", "criar", "cria", "escrever", "escreve",
            "executar", "executa", "mostrar", "mostra", "adicionar", "modificar", "apagar",
            "por", "favor", "obrigado", "olá", "ola", "como", "porque", "onde", "quando",
            "eu", "você", "voce", "nós", "nos", "não", "nao", "projeto", "aplicação", "aplicacao"}
_EXTRA_HINTS = {"de": _DE_HINT, "es": _ES_HINT, "it": _IT_HINT, "pt": _PT_HINT}
_SCRIPT_LANGS = (("ru", re.compile(r"[\u0400-\u04FF]")), ("ar", re.compile(r"[\u0600-\u06FF]")),
                 ("ja", re.compile(r"[\u3040-\u30FF]")), ("zh", re.compile(r"[\u4E00-\u9FFF]")),
                 ("ko", re.compile(r"[\uAC00-\uD7AF]")), ("hi", re.compile(r"[\u0900-\u097F]")),
                 ("el", re.compile(r"[\u0370-\u03FF]{2,}")), ("he", re.compile(r"[\u0590-\u05FF]")))  # LANG_GREEK_MATH_V1 / JA_BEFORE_ZH
_LANG_NAMES = {"bs": "bosanski", "en": "English", "fr": "français", "de": "Deutsch",
               "es": "español", "it": "italiano", "pt": "português", "nl": "Nederlands",
               "pl": "polski", "tr": "Türkçe", "ru": "русском", "ar": "العربية",
               "zh": "中文", "ja": "日本語", "ko": "한국어", "hi": "हिन्दी", "el": "ελληνικά",
               "he": "עברית", "hr": "hrvatski", "sr": "srpski"}
_CYR = re.compile(r"[\u0400-\u04FF]")


def _strip_noise(text):
    """Remove URLs, paths, code fences, identifiers, numbers so language score is text-only."""
    try:
        t = str(text or "")
        t = re.sub(r"```.*?```", " ", t, flags=re.S)
        t = re.sub(r"`[^`\n]{1,160}`", " ", t)
        t = re.sub(r"\b[\w.+-]+@[\w.-]+\.\w+\b", " ", t)
        # LANGUAGE_SQL_STRIP_V1 (regex audit 2026-12-26): SQL statement in a Bosnian/English prompt
        # must not vote as English (SELECT/FROM/WHERE/email). Only strip SQL-looking statements.
        if re.search(r"(?is)\bselect\b[^;\n]{0,200}\bfrom\b", t) and re.search(
                r"(?i)(\*|\b(?:count|sum|avg|min|max)\s*\(|\bwhere\b\s+[\w.]+\s*=)", t):
            t = re.sub(r"(?is)\bselect\b[^;\n]*\bfrom\b[^;\n]*", " ", t)
        t = re.sub(r"https?://\S+|www\.\S+", " ", t, flags=re.I)
        t = re.sub(r"(?<![\w])/(?:[\w.@+-]+/)*[\w.@+-]+", " ", t)
        t = re.sub(r"\b[\w.-]+\.(?:py|js|jsx|ts|tsx|go|rs|java|rb|php|cs|c|cpp|h|html|css|json|yaml|yml|sh|md|sql|txt|csv|docx|xlsx|pdf|png|jpg)\b", " ", t, flags=re.I)
        t = re.sub(r"\b[A-Za-z_][A-Za-z0-9_]*\([^)]*\)", " ", t)
        t = re.sub(r"[_`{}<>|=+*/\\]", " ", t)
        return t
    except Exception:
        return str(text or "")


def _words(text):
    try:
        t = _strip_noise(text).lower().replace("\u2019", "'").replace("\u2018", "'")
        t = t.translate(_FOLD_TBL)
        return re.findall(r"[a-z0-9']+", t)
    except Exception:
        return []


def _score(text):
    raw = str(text or "")
    _short = raw.strip().lower()
    if _short in ("da", "ne", "hvala", "zdravo", "cao", "ćao", "dobar dan", "laku noc", "laku noć"):
        return "bs", 0.6
    if _short in ("yes", "no", "thanks", "thank you", "ok", "okay", "hello", "hi", "hey", "sure"):
        return "en", 0.6
    if _CYR.search(raw):
        _low = raw.lower()
        if any(h in _low for h in ("šta", "sta", "gde", "vreme", "uvek", "hiljada")):
            return "sr", 0.9
        # SR_CYR_DETECT_V1: Serbian Cyrillic markers (re.finditer with word boundaries below)
        if re.search(r"(?iu)\b(?:шта|што|време|увек|хиљада|зашто|како|треба|може|апликац\w*|пошаљ\w*|"
                     r"прочита\w*|поправ\w*|обриш\w*|сачувај\w*|фајл\w*|датотек\w*|ми|је|су)\b", _low):
            return "sr", 0.9
        return "ru", 0.9
    for _code, _rx in _SCRIPT_LANGS[1:]:
        if _rx.search(raw):
            return _code, 0.95
    ws = _words(raw)
    if not ws:
        return "", 0.0
    en = 0.0
    sl = 0.0
    fr = 0.0
    _EXTRA_SCORE = {}
    for w in ws:
        if w in _EN_HINT:
            en += 2.0
        elif w in _SL_HINT:
            sl += 2.0
        elif w in _FR_HINT:
            fr += 2.0
        elif w in _EN_WORDS:
            en += 1.0
        elif w in _SL_WORDS:
            sl += 1.0
        if len(w) >= 5 and w.endswith(("tion", "eux", "euse", "ment", "ique", "ait", "ées")):
            fr += 0.6
        for _lc, _hs in _EXTRA_HINTS.items():
            if w in _hs:
                _EXTRA_SCORE[_lc] = _EXTRA_SCORE.get(_lc, 0.0) + 2.0
        # light suffix heuristics for BS/HR/SR inflections (aplikacij-u, funkcij-e, ...)
        if len(w) >= 6 and w.endswith(("cija", "ciju", "cije", "ijom", "ijama", "acija", "aciju", "acije", "anje", "anja", "enje", "enja")):
            sl += 0.7
        if len(w) >= 5 and w.endswith(("iraj", "irati", "irala", "iralo", "iraju", "irao", "iramo", "irate", "ujem", "ujes", "uje", "ujemo", "ujete", "uju")):
            sl += 0.7
        if len(w) >= 5 and w.endswith(("ing", "tion", "ment", "ness", "ship", "able", "ible")):
            en += 0.7
    # strong language n-grams (short prompts otherwise tie on a/i/do)
    try:
        _lowf = raw.translate(_FOLD_TBL).lower()
        if re.search(r"(?i)\b(?:how\s+do\s+i|how\s+can\s+i|what\s+is|what\s+are|why\s+is|why\s+do|where\s+is|can\s+you|could\s+you|would\s+you|please\s+\w+|the\s+\w+|is\s+the|are\s+the|in\s+the|to\s+the|of\s+the|write\s+a|make\s+a|create\s+a|fix\s+the|show\s+me|tell\s+me)\b", _lowf):
            en += 1.5
        if re.search(r"(?i)\b(?:da\s+li|je\s+li|kako\s+da|sta\s+je|sta\s+radi|treba\s+li|molim\s+te|napravi\s+mi|napisi\s+mi|u\s+fajl|fajl\s+u|na\s+internetu)\b", _lowf):
            sl += 1.0
    except Exception:
        pass
    # diacritics strongly indicate South-Slavic latinica (not English)
    if re.search(r"[čćšžđČĆŠŽĐ]", raw):
        sl += 1.5
    # HR/SR hints no longer override EN (bug: English "pre-commit" contains SR hint "pre");
    # Slavic diacritics/lexicon already score SL when present.
    _extra = sum(_EXTRA_SCORE.values())
    total = en + sl + fr + _extra
    if total <= 0:
        return "", 0.0
    for _lc, _sc in sorted(_EXTRA_SCORE.items(), key=lambda x: -x[1]):
        if _sc >= 2.0 and _sc > en and _sc > sl and _sc > fr:
            return _lc, min(0.95, _sc / (total + 0.0001))
    if fr >= 2.0 and fr > en and fr > sl:
        return "fr", min(0.97, fr / (total + 0.0001))
    # LANG_CONF_OVERLAP_V1 (regex audit 2026-12-26): overlapping IT/PT/DE/ES words (a, in, do) must not
    # crash EN/BS confidence below the 0.50 session-fallback threshold when EN/BS clearly wins.
    _cden = en + sl + fr + 0.2 * _extra
    if en > sl:
        return "en", min(0.99, en / (_cden + 0.0001))
    if sl > en:
        return "bs", min(0.99, sl / (_cden + 0.0001))
    # tie: diacritics/short words -> bs
    return ("bs" if re.search(r"[čćšžđČĆŠŽĐ]", raw) or sl > 0 else "en"), 0.5


def _default_lang():
    if _external_mode():
        return os.environ.get("GAMA_DEFAULT_LANG") or "en"
    return os.environ.get("GAMA_DEFAULT_LANG") or ("en" if os.environ.get("GAMA_EXTERNAL", "0").lower() in ("1", "true", "on", "yes") else "bs")


def get_session_lang(sid=None, default=None):
    try:
        s = str(sid or "")
        if s:
            with _LOCK:
                v = _SID_LANG.get(s)
            if v and (time.time() - float(v.get("ts") or 0)) < 7 * 86400:
                return str(v.get("lang") or "")
        if default is not None:
            return str(default)
        return _default_lang()
    except Exception:
        return _default_lang()


def detect(text, sid=None, use_session=True):
    try:
        raw = str(text or "").strip()
        lang, conf = _score(raw)
        src = "lexicon" if lang else "none"
        _neutral = {"ok", "okay", "yes", "no", "sure", "thanks", "thank", "hvala", "da", "ne",
                    "hajde", "ajde", "de", "kreni", "nastavi", "continue", "go", "start", "stop",
                    "stani", "super", "good", "dobro", "fine", "great"}
        _w0 = _words(raw)
        if len(_w0) <= 1 and (not _w0 or _w0[0] in _neutral) and use_session:
            _prev0 = get_session_lang(sid, default="")
            if _prev0:
                return {"lang": _prev0, "conf": 0.75, "source": "session"}
        if (not lang or conf < 0.50) and use_session:
            prev = get_session_lang(sid, default="")
            if prev:
                lang, conf, src = prev, max(conf, 0.6), "session"
        if not lang:
            lang = get_session_lang(sid, default=_default_lang())
            conf, src = 0.35, "default"
        # normalize hr/sr Latin to bs for response lock? keep actual language code
        if lang not in ("bs", "hr", "sr", "en", "fr", "de", "es", "it", "pt", "nl", "pl", "tr",
                        "ru", "ar", "zh", "ja", "ko", "hi", "el", "he"):
            lang = _default_lang()
        if conf < 0.45 and not raw:
            lang, conf, src = _default_lang(), 0.3, "default"
        if sid and raw:
            s = str(sid)
            with _LOCK:
                _SID_LANG[s] = {"lang": lang, "ts": time.time()}
                _SID_LAST[s] = raw[:200]
                if len(_SID_LANG) > _MAX:
                    for k in list(_SID_LANG.keys())[:len(_SID_LANG) - _MAX]:
                        _SID_LANG.pop(k, None)
                _LAST.update({"lang": lang, "ts": time.time(), "text": raw[:200]})
        return {"lang": lang, "conf": round(float(conf), 3), "source": src}
    except Exception:
        return {"lang": _default_lang(), "conf": 0.0, "source": "error"}


def lock(lang=None):
    """LANGUAGE_LOCK: always placed at the END of system prompts (highest priority)."""
    l = str(lang or _default_lang()).lower()
    if l == "en":
        return ("LANGUAGE_LOCK (highest priority, overrides any earlier language line): "
                "The user writes in English. Respond ONLY in English in every user-visible part "
                "(answer, plan, status, questions, summaries). Do not translate to Bosnian. "
                "Keep code identifiers, paths and commands unchanged.")
    if l in _LANG_NAMES and l not in ("bs", "hr", "sr", "en"):
        return ("LANGUAGE_LOCK (highest priority, overrides any earlier language line): "
                "The user writes in %s. Respond ONLY in that language in every user-visible part "
                "(answer, plan, status, questions, summaries). Do not translate to Bosnian or English. "
                "Keep code identifiers, paths and commands unchanged." % _LANG_NAMES[l])
    if l == "fr":
        return ("LANGUAGE_LOCK (priorité maximale): l'utilisateur écrit en français. "
                "Réponds uniquement en français dans toutes les parties visibles "
                "(réponse, plan, statut, questions, résumés). Ne traduis pas en bosnien. "
                "Garde les identifiants, chemins et commandes inchangés.")
    if l in ("hr", "sr"):
        if l == "hr":
            return ("LANGUAGE_LOCK (najnovija uputa, najviši prioritet): Korisnik piše hrvatski. "
                    "Odgovaraj isključivo na hrvatskom (latinica), sa dijakritikom, u svim korisniku vidljivim dijelovima.")
        return ("LANGUAGE_LOCK (najnovija uputa, najviši prioritet): Korisnik piše srpski. "
                "Odgovaraj isključivo na srpskom jeziku (latinica ako korisnik piše latinicom), u svim korisniku vidljivim dijelovima.")
    return ("LANGUAGE_LOCK (najnovija uputa, najviši prioritet): Korisnik piše bosanski (latinica). "
            "Odgovaraj isključivo na bosanskom (ijekavica, latinica), sa dijakritikom (č, ć, š, ž, đ), "
            "u svim korisniku vidljivim dijelovima — odgovor, plan, status, pitanja, sažeci.")


def language_of_text(text, sid=None):
    return detect(text, sid=sid).get("lang") or _default_lang()


_MSG = {
    "greet": {
        "bs": "Zdravo! Tu sam — reci šta treba.",
        "en": "Hello! I'm here — tell me what you need.",
        "hr": "Bok! Tu sam — reci što treba.",
        "sr": "Zdravo! Tu sam — reci šta treba.",
    },
    "thanks": {
        "bs": "Nema na čemu! Ako trebaš još nešto, tu sam.",
        "en": "You're welcome! If you need anything else, I'm here.",
        "hr": "Nema na čemu! Ako trebaš još nešto, tu sam.",
        "sr": "Nema na čemu! Ako trebaš još nešto, tu sam.",
    },
    "start_empty": {
        "bs": "Šta da uradim? Reci konkretan zadatak (npr. koji fajl, koji grad, koji iznos).",
        "en": "What would you like me to do? Tell me the concrete task (e.g. which file, which city, which amount).",
        "hr": "Što da napravim? Reci konkretan zadatak (npr. koja datoteka, koji grad, koji iznos).",
        "sr": "Šta da uradim? Reci konkretan zadatak (npr. koji fajl, koji grad, koji iznos).",
    },
    "clarify": {
        "bs": "Šta treba da uradim? Reci konkretno.",
        "en": "What should I do? Tell me concretely.",
        "hr": "Što treba da napravim? Reci konkretno.",
        "sr": "Šta treba da uradim? Reci konkretno.",
    },
    "recall_none": {
        "bs": "Nemam zapis o tome ni u ovoj sesiji ni u memoriji.",
        "en": "I have no record of that in this session or in memory.",
        "hr": "Nemam zapis o tome ni u ovoj sesiji ni u memoriji.",
        "sr": "Nemam zapis o tome ni u ovoj sesiji ni u memoriji.",
    },
    "recall_degraded": {
        "bs": "Nisam mogao potvrditi zajedničku memoriju (mozak :8065 ne odgovara); lokalno nema zapisa.",
        "en": "I could not verify shared memory (brain :8065 is not responding); there is no local record either.",
        "hr": "Nisam mogao potvrditi zajedničku memoriju (mozak :8065 ne odgovara); lokalno nema zapisa.",
        "sr": "Nisam mogao potvrditi zajedničku memoriju (mozak :8065 ne odgovara); lokalno nema zapisa.",
    },
}


def t(lang, key, **kw):
    try:
        l = str(lang or "bs").lower()
        cat = _MSG.get(str(key)) or {}
        s = (cat.get(l) or (cat.get("en") if _external_mode() else cat.get("bs")) or cat.get("en") or cat.get("bs") or str(key))
        return s.format(**kw) if kw else s
    except Exception:
        return str(key)
