"""Extracted from gama_harness (gama_chat_only); live harness context resolved at call time."""


def chat_only(harness, text):
    """CHAT_ONLY_V1: general conversation must use the LLM, not deterministic canned fastpaths.
    Determinism stays for real tools/data/actions."""
    h = harness
    _chat_sql_data_signal = h._chat_sql_data_signal
    _diag_phrase = h._diag_phrase
    _folda = h._folda
    _re = h._re
    _safety_refuse = h._safety_refuse
    _sysinfo_query = h._sysinfo_query
    try:
        t = _folda(str(text or "").lower())
    except Exception:
        t = str(text or "").lower()
    if not t.strip():
        return False
    try:
        if _safety_refuse(t):
            return False
    except Exception:
        pass
    try:
        if _sysinfo_query(t) or _diag_phrase(t):
            return False
    except Exception:
        pass
    try:
        if _chat_sql_data_signal(t):
            return False
    except Exception:
        pass
    try:
        if _re.search(r"\d", t) and (
            _re.fullmatch(r"[\d\.,\s+\-*/()x\u00d7]+", t)
            or _re.search(r"\d+\s*%\s*(?:od|of)\s*\d+", t)
            or _re.match(r"^\s*(koliko je|izracunaj|izra\u010dunaj|sracunaj|sra\u010dunaj)\b", t)
        ):
            return False
    except Exception:
        pass
    # GAMA_CLI_NOT_CHAT_V1: explicit CLI command goes to agent/tool, not to chat-only.
    if _re.match(r"^\s*(gama\s+(who|hc|sql|find|doctor|health|nodes|ask|chat|tui|acp|demo|sub)|git\s+|systemctl\s+|private-net\s+|curl\s+|ssh\s+|docker\s+)", t):
        return False
    _imper = _re.search(r"\b(napravi|naprav[i\u017e]?|kreiraj|po[sš]alji|posalji|otvori|pokreni|izvr[sš]i|izvrsi|procitaj|read|pokazi|prikazi|izlistaj|nabroj|lista|unesi|upi[sš]i|upisi|obri[sš]i|obrisi|instaliraj|zaka[zž]i|zakazi|podsjeti|remind|prevedi|izra[cč]unaj|izracunaj|dodaj|stavi|promijeni|prebaci|izmeni|izmijeni|azuriraj|ažuriraj|povecaj|povećaj|ukucaj|klikni|snimi|screenshot|provjeri|testiraj|deploy|restartaj|restart|reboot|pusti|popravi|ispravi|napi[s\u0161]i|napisi|preimenuj|komituj|kontiraj|kontiranje|proknjiz|proknjiž|refaktorisi|refaktoriši|pregledaj|pogledaj|analiziraj|skeniraj|istra[zž]i|who|nodes|nastavi|hajde|ajde|kreni|send|write|create|delete|run|exec)\b", t)
    if _imper:
        return False
    # PROSE_EXPLAIN_V1 (2026-11-24): explanation/difference/definition is conversation, not action
    try:
        if _re.search(r"(?i)\b(objasn\w*|obja[sš]n\w*|razlik\w*|uporedi|upore[dđ]\w*|definicij\w*|defini[sš]i|sta je|šta je|kako radi)\b", t) \
           and not _re.search(r"(?i)\b(napravi|napisi|napiši|kreiraj|posalji|pošalji|otvori|pokreni|ukucaj|klikni|install|deploy)\b", t):
            return True
    except Exception:
        pass
    # LIVE_STATE_NOT_CHAT_V1: counts/live state must use tools, not static chat memory.
    if _re.search(r"\b(model\w*|alat\w*|mcp|plugin\w*|vast\w*|nodev2|gpu|cpu|vram|disk|swap|flot\w*|status)\b", t) and _re.match(r"^\s*(koji|koje|koja|koliko|sta|\u0161ta|prikazi|prika\u017ei|nabroji|izlistaj|lista)\b", t):
        return False
    if _re.search(r"\b(brainu|brain|mozgu|mozak|memorij|sje[c\u0107]anj|sjecanj|zapamti|zapisano)\b", t):
        return False
    action = _re.search(r"(export|eksport|dogovor|rezime|sažmi|sazmi|sumiraj|recap|prebaci|prekopiraj|prenesi|desktop|na masin|na ra[c\u010d]unar|sql|baza|kupc|artikl|ponud|faktur|ra[c\u010d]un|mail|mejl|po[s\u0161]alj|napravi|kreiraj|otvori|pokreni|dokument|word|excel|pdf|slik|video|glazb|prevedi|izvje|dodaj|unesi|obri[s\u0161]i|instaliraj|provjeri|koliko|koristi|alata|alati|alat|model|modeli|ulaz|nabavk|dobavlj|sklad|fleet|flot|\bhc\b|shell|\brun\b|skript|python|dag|swarm|rabat|popust|mar[z\u017e]|pdv|kurs|vrijeme|vremen|temperatur|prognoz|weather|procenat|posto|kalkul|skill|skil|mcp|agent|istra[z\u017e]i|research|pretra[z\u017e]i|screenshot|snim|zaka[z\u017e]i|podsjeti|remind|schedule|prozor|inventory|status|stanje|zalih|cijen|cjen|sadrzaj|sadr\u017eaj|https?://|glasom|izgovori|\btts\b|task|todo|plan|audit|test|kod|code|bug|patc|repo|git|fajl|file)", t)
    if action and not _re.match(r"^\s*(objasni|kako\s+radi|zasto|zašto|sta\s+je|šta\s+je|uporedi|razlika|definisi|definiši)\b", t):
        return False
    if len(t.split()) <= 6:
        return True
    return bool(_re.search(r"(zdravo|pozdrav|cao|hvala|kako si|ko si|sta si|šta si|šta mo[z\u017e]e[s\u0161]|sta mozes|kako ide|šta ima novo|sta ima novo|misli[s\u0161]|mislis|mi[s\u0161]ljenje|misljenje|objasni|za[s\u0161]to|zasto|uporedi|razlika|defini[s\u0161]i|definisi|ko je|šta je|sta je|kako radi|sta radi|šta radi|pri[c\u010d]aj|pricaj|razgovor|voli[s\u0161]|volis|osje[c\u0107]a[s\u0161]|osjecas|preporu[c\u010d]i|preporuci|savjet|pomozi|koja je razlika|koji je|šta bi|sta bi)", t))


