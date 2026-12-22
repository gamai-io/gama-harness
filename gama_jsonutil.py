# -*- coding: utf-8 -*-
"""MODULARIZACIJA FAZA 2: JSON/text util (1:1 iz gama_harness.py)."""
import json
import re as _re

_CTRL_CHARS_RE = _re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")

def _json_ctrl_sanitize(o):
    try:
        if isinstance(o, str):
            return _CTRL_CHARS_RE.sub("", o)
        if isinstance(o, list):
            return [_json_ctrl_sanitize(x) for x in o]
        if isinstance(o, dict):
            return {k: _json_ctrl_sanitize(v) for k, v in o.items()}
    except Exception:
        pass
    return o

_COT_RE = _re.compile(r'^\s*(I (need|should|will|can|have)|Let me|Here\'s|Step \d|Analysis|Plan:|First,|Next,|Now,|We need|The user|Looking at|Based on the)', _re.I)

def _strip_cot(s):
    """COT_LEAK_FIX_V1: izbaci linije engleskog internog razmisljanja."""
    lines = str(s).splitlines()
    keep = [l for l in lines if not _COT_RE.match(l)]
    out = "\n".join(keep).strip()
    return out if out else str(s)

# JSON_REQ_STORAGE_OK_V1 (21.12.2026): "spremaj u json fajl" / "prima {"url": ...}" je
# STORAGE/API format, ne zahtjev za JSON odgovorom. Prije je _wants_json bio True za svaki
# "u json" -> _json_enforce je pregazio finalni odgovor JSON-om (tool output/LLM konverzija).
_JSON_REQ_RE = _re.compile(r'(kao\s+json|json\s+format|u\s+json\s+formatu|json\s+izlaz|izlaz\s+(?:kao\s+)?json|'
                           r'vrati\s+(?:mi\s+|kao\s+|u\s+)?json|json\s+list|formatu\s+json|json\s+sa\s+polj|'
                           r'poljim[ae]|json\s+lista|json\s+odgovor|odgovor\s+u\s+json|'
                           r'(?:odgovori|vrati|daj|ispisi|prikazi|izbaci|posalji)\s+(?:mi\s+)?u\s+json\b)', _re.I)

_JSON_SYS = ("KORISNIK ZAHTIJEVA JSON IZLAZ. Vrati ISKLJUCIVO validan JSON (bez markdown ograda, bez ```json, bez ikakvog teksta prije/poslije). Imena polja uskladi tacno sa zahtjevom korisnika.")

def _wants_json(text):
    try:
        return bool(_JSON_REQ_RE.search(str(text or "")))
    except Exception:
        return False

_JSON_STRIP_RE = _re.compile(r'\b(?:kao|u|za|vrati|daj|izlaz|izlazom|format|formatu|sa|s|i)\s+json\w*|\bjson\w*', _re.I)

def _strip_json_req(text):
    try:
        return _re.sub(r'\s{2,}', ' ', _JSON_STRIP_RE.sub(' ', str(text or ''))).strip()
    except Exception:
        return str(text or "")

def _json_extract(s):
    if s is None:
        return None
    t = str(s).strip()
    if not t:
        return None
    try:
        return json.loads(t)
    except Exception:
        pass
    m = _re.search(r'```(?:json)?\s*(.+?)```', t, _re.S | _re.I)
    if m:
        try:
            return json.loads(m.group(1).strip())
        except Exception:
            pass
    for _o, _c in (('{', '}'), ('[', ']')):
        i = t.find(_o)
        while i != -1:
            depth = 0
            for j in range(i, len(t)):
                if t[j] == _o:
                    depth += 1
                elif t[j] == _c:
                    depth -= 1
                    if depth == 0:
                        try:
                            return json.loads(t[i:j + 1])
                        except Exception:
                            pass
                        break
            i = t.find(_o, i + 1)
    return None
