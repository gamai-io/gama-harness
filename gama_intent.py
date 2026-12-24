# -*- coding: utf-8 -*-
"""gama_intent.py — GAMA-INTENT v1 (unification of LLM with determinism).

Deterministic (regex + slots), WITHOUT LLM, <1ms. For each command return:
  {"intent", "engine", "confidence", "slots", "reason"}

- engine is ONE OF those that harness :7125 already executes:
  block | vllm | opencode | claude | chat | motor | swarm | dag | ollama | hc | wa | media
- confidence: how sure we are (specificity of the matched pattern).
- Used as an ADDITIVE layer: when router2 says "chat" and intent is confident (>=0.75),
  harness redirects to the deterministic engine → "never a blind LLM".

Thresholds (agreed): >=0.75 deterministic; 0.45-0.75 LLM-compiler (outside this module);
<0.45 chat.
"""
import re as _re

def _fold(t):
    return (str(t or "").lower()
            .replace('č', 'c').replace('ć', 'c').replace('š', 's')
            .replace('ž', 'z').replace('đ', 'd'))

_INTENT_TOOL = {
    "napravi_ponudu": "ponuda", "napravi_fakturu": "sql", "napravi_dokument": "doc",
    "mail": "mail", "sql_koliko": "sql", "sql_cijena": "sql", "sql_zaliha": "sql", "sql_upit": "sql",
    "mem_search": "memory_search", "mem_write": "memory_write",
    "web_pretraga": "deep_search", "fleet": "fleet", "browserai": "browser",
}

_RULES = [
    ("block", "block", 0.99, [r"rm\s+-rf\s+/", r"\bmkfs\b", r"\bformat\s+[a-z]:", r"obrisi\s+sve",
                              r"(ugasi|iskljuci|shutdown|reboot|poweroff|resetuj)\b", r"\bobrisi\s+disk\b"], []),
    ("napravi_ponudu", "chat", 0.85, [r"napravi\s+ponud", r"ponud[au]\s+(za|kupc|broj)", r"brza\s+ponuda"], ["kupac"]),
    ("napravi_fakturu", "chat", 0.85, [r"napravi\s+(faktur|racun)", r"unesi\s+(faktur|racun)"], []),
    ("napravi_dokument", "chat", 0.85, [r"napravi\s+(word|excel|pdf|dokument|izvjesta|izvjestaj|tabel)", r"generisi\s+(word|excel|pdf|izvjestaj)"], ["naslov"]),
    ("sql_koliko", "motor", 0.9, [r"koliko\s+(ima\s+)?(kupac|artikal|proizvod|faktur|stavk|zapis)",
                                   r"koliko\s+je\s+(ukupno|promet)", r"broj\s+(kupaca|artikala)"], []),
    ("sql_cijena", "motor", 0.85, [r"(cijena|koliko\s+kosta|vpc|mpc)\s", r"\bsifra\b", r"\bsifmat\b", r"\bkonto\b"], ["sifra"]),
    ("sql_zaliha", "motor", 0.85, [r"\b(zalih\w*|lager|stanje)\b", r"na\s+stanju", r"ima\s+li\s+na\s+stanju"], ["sifra"]),
    ("sql_upit", "motor", 0.8, [r"\bsql\b", r"\bselect\b", r"iz\s+baze\b", r"u\s+bazi\s+appdb", r"\bupit\b"], []),
    ("kod", "opencode", 0.9, [r"(napisi|napiši)\s+(python|kod|funkcij|skript|program|klas)", r"\brefaktor", r"\bdebug\b", r"\bcompile\b"], []),
    ("hc_otvori", "hc", 0.9, [r"\b(otvori|pokreni|startuj)\b", r"\b(opali|klikni)\b"], ["app", "node"]),
    ("hc_screenshot", "hc", 0.9, [r"\b(screenshot|snimak\s+ekrana|ekran|slikaj)\b"], ["node"]),
    ("hc_ukucaj", "hc", 0.85, [r"(ukucaj|tipkaj)\b", r"(napisi)\b.*\b(u|na|preko)\b", r"\btype\b"], ["tekst", "node"]),
    ("wa_poruka", "wa", 0.9, [r"(posalji|posaljite)\s+(poruk|wa|whatsapp|viber|sms)", r"posalji\s+.*\bna\s+\d{6,}"], ["broj", "tekst"]),
    ("wa_fajl", "wa", 0.9, [r"posalji\s+(fajl|pdf|dokument|sliku|ponud).*\b(wa|whatsapp|botu|broj)"], ["path"]),
    ("mail", "chat", 0.85, [r"(posalji|posaljite)\s+(mail|email|mejl)", r"\bmail\s+(na|kupcu|dobavljacu)"], ["to", "subject"]),
    ("media_slika", "media", 0.9, [r"(generisi|napravi|naslikaj)\s+(sliku|fotk|crtez)", r"\bslika\s+(psa|macke|kuc)"], ["opis"]),
    ("media_video", "media", 0.9, [r"(generisi|napravi)\s+(video|animacij)", r"\bvideo\b"], ["opis"]),
    ("media_glas", "media", 0.9, [r"(napravi|generisi)\s+.*(glas|tts|govor)", r"tekst\s+u\s+govor"], ["tekst"]),
    ("web_pretraga", "chat", 0.8, [r"(pretrazi|trazi|nadi)\s+(na\s+)?(internetu|netu|webu|google)", r"\bistrazi\b", r"\bweb\s+search\b"], ["upit"]),
    ("swarm", "swarm", 0.85, [r"\b(swarm|roj)\b", r"\bparalelno\b", r"po\s+masinama", r"sve\s+cvorove"], []),
    ("claude", "claude", 0.85, [r"(pitaj\s+claude|claude:)", r"\banaliziraj\b", r"\breview\b", r"\bprocijeni\s+rizik"], []),
    # --- F2/F3 dopuna kataloga (27+): pokriva A3/B12 praznine ---
    ("fleet", "chat", 0.8, [r"\b(remote|fleet)\b", r"(koji|sve)\s+(cvorovi|masine)\s+(rade|su)", r"status\s+remote"], []),
    ("fleet_status", "hc", 0.8, [r"who\s+na\s+svim", r"\binventar\b", r"inventar\s+cvora"], []),
    ("send_file", "wa", 0.9, [r"posalji\s+(fajl|pdf|dokument|sliku|ponud).*\b(wa|whatsapp|botu|viber|mail)",
                              r"posalji\s+botu", r"posalji\s+.*na\s+wa\b"], ["path"]),
    ("sms", "wa", 0.8, [r"\bsms\b", r"posalji\s+sms"], ["broj", "tekst"]),
    ("music", "media", 0.8, [r"\b(muzik\w*|pjesm\w*|audio\s+file|pusti\s+muziku)\b"], ["opis"]),
    ("tv_stream", "media", 0.8, [r"\b(gledaj|tv)\s+(workstation|nodeb|kucu|kuću|ekran)", r"gama\s+tv", r"live\s+stream\s+ekrana"], ["node"]),
    ("browserai", "chat", 0.8, [r"\b(chatgpt|gemini|perplexity|browser\s*ai)\b"], ["upit"]),
    ("mem_search", "chat", 0.8, [r"(sta\s+znas|šta\s+znaš|pretrazi\s+memorij|nasa\s+memorij|našu\s+memorij)", r"\bbrain\b", r"memory_search"], ["upit"]),
    ("mem_write", "chat", 0.8, [r"(zapamti|zapisi|zabiljezi|zapiši|zabilježi)\b", r"zapamti\s+da\b"], ["fakt"]),
    ("reminder", "chat", 0.75, [r"\b(podsjeti|podsjetnik|reminder|podsjetnik)\b"], ["kada", "tekst"]),
    ("watch_sesiju", "chat", 0.75, [r"(gledaj|prati|watch)\s+(sesij|opencode|agent)", r"sto\s+radis", r"šta\s+radiš"], []),
    ("browserai_open", "chat", 0.75, [r"(otvori|pokreni)\s+(chatgpt|gemini|perplexity|browser)"], []),
]


def classify(text):
    # DESKTOP_OPEN_V1: no deterministic regex intent engine in the public desktop product.
    try:
        import os as _os
        if (str(_os.environ.get("GAMA_PROFILE", "")).strip().lower() == "external"
                and str(_os.environ.get("GAMA_PRODUCT_STRICT", "0")).strip().lower() not in ("1", "true", "on", "yes")):
            return {"intent": "chat", "engine": "chat", "confidence": 0.0, "slots": {}, "reason": "product_desktop", "tool": None}
    except Exception:
        pass
    t = _fold(text)
    if not t.strip():
        return {"intent": "prazno", "engine": "chat", "confidence": 0.0, "slots": {}, "reason": "prazno"}
    for name, engine, conf, pats, slots in _RULES:
        for p in pats:
            m = _re.search(p, t)
            if m:
                return {"intent": name, "engine": engine, "confidence": conf,
                        "slots": {s: None for s in slots}, "reason": "pat:%s" % p[:24],
                        "tool": _INTENT_TOOL.get(name)}
    return {"intent": "opce", "engine": "chat", "confidence": 0.0, "slots": {}, "reason": "nema uzorka", "tool": None}


def catalog():
    return [{"intent": n, "engine": e, "confidence": c, "slots": s} for n, e, c, _p, s in _RULES]


if __name__ == "__main__":
    import sys
    for x in (sys.argv[1:] or ["koliko ima kupaca", "otvori notepad na nodebu", "napisi python funkciju",
                                "napravi ponudu za ACME", "zapamti da je ref TEST-1", "baci sliku psa", "dobar dan"]):
        print(x, "->", classify(x))
