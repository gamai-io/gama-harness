"""Extracted from gama_harness (gama_pick_tools); live harness context resolved at call time."""


def pick_tools(harness, text):
    """SMOOTH_V2: task-router — give the model ONLY relevant tools (less wandering)."""
    h = harness
    TOOLS = h.TOOLS
    _folda = h._folda
    all_tools = h.all_tools
    try:
        at = all_tools()
    except Exception:
        return list(TOOLS)
    t = _folda((text or "").lower())

    def sel(names):
        s = [x for x in at if (x.get("function") or {}).get("name") in names]
        return s if len(s) >= 3 else at

    if any(w in t for w in ("dev_run", "pytest", "typecheck", "lint", "testove", "testovi", "pokreni test", "diagnostika", "diagnostics")):
        return sel(("dev_run", "test_run", "diagnostics_run", "fs_read", "fs_write", "fs_edit"))
    if "skill_load" in t or "skill" in t or "vjestin" in t or "vještin" in t:
        return sel(("skill_load", "skill", "skill_find", "skill_add"))
    if any(w in t for w in ("bot", "whatsapp", "wacap", "watsap", "viber", "poruk")) and any(w in t for w in ("posalj", "pošalj", "poslaj", "poslaji", "salji", "šalji", "s lik", "slik", "pdf", "fajl", "foto")):
        return sel(("wa_send_file", "wa_send", "wa_read", "wa_status", "send_file"))
    if any(w in t for w in ("procitaj sa slike", "procitaj tekst sa", "ocr", "izvuci tekst", "prepoznaj tekst", "sta pise na slici")):
        return sel(("ocr", "ocr_text", "media", "vision"))
    if any(w in t for w in ("zapamti", "zapisi", "zabiljezi", "memorisi", "zapamti mi", "sjeti se")):
        return sel(("memory_write", "memory_search", "memory_read"))
    if "sandbox" in t or "izolovan" in t or "izolirano" in t:
        return sel(("sandbox", "run", "shell"))
    if any(w in t for w in ("rabat", "popust", "marž", "marz", "markup", "pdv", "izracunaj", "izračunaj", "kalkul", "koliko je")):
        return sel(("kalkul", "sql", "gama_ask"))
    if any(w in t for w in ("ponud", "predracun")):
        _exp = any(w in t for w in ("workstation", "workstation", "na racunar", "na računar", "export", "prebaci", "desktop"))
        _pn = ("ponuda", "sql", "memory_search", "doc")
        if _exp:
            _pn = _pn + ("send_file",)
        return sel(_pn)
    _docish = any(w in t for w in ("ponud", "predracun", "dokument", "izvjest", "izvješt", "tabel", "word", "excel", "docx", "xlsx"))
    if (any(w in t for w in ("slik", "sliku", "slika", "naslikaj", "nacrtaj", "crtež", "crtez", "foto", "image", "generisi sliku", "generiši sliku")) and not _docish):
        return sel(("image", "media", "doc"))
    if "pdf" in t and any(w in t for w in ("napravi", "generisi", "generiši", "kreiraj", "izvjest", "izvješt", "u pdf")):
        return sel(("make_pdf", "doc", "make_doc"))
    if any(w in t for w in ("prepisi audio", "transkribuj", "stt", "prevedi govor", "audio u tekst")):
        return sel(("transcribe", "media"))
    if any(w in t for w in ("napravi video", "generisi video", "generiši video", "video:", "animacij")):
        return sel(("video", "media"))
    if any(w in t for w in ("word", "excel", "dokument", "izvjest", "tabel", "docx", "xlsx", "pdf")):
        _exp = any(w in t for w in ("workstation", "workstation", "na racunar", "na računar", "export", "prebaci", "desktop"))
        return sel(("doc", "make_doc", "media", "send_file") if _exp else ("doc", "make_doc", "media"))
    if any(w in t for w in ("screenshot", "skrin", "skrin", "ekran", "prozor", "otvori", "pokreni", "klikni", "ukucaj", "slikaj", "poslikaj")):
        return sel(("hc", "fleet", "run", "shell", "open_app_smart", "type_text", "screenshot", "windows", "read_text", "send_file"))
    if any(w in t for w in ("kod", "funkcij", "skript", "refaktor", "debug", "python", "program")):
        return sel(("repomap", "graph_query", "opencode", "code", "read_file", "write_file", "bash", "sandbox", "ssh"))
    return sel(("gama_ask", "memory_search", "memory_read", "sql", "web_search", "free_api", "machine_info",
                "fleet_status", "repomap", "graph_query", "send_file", "doc", "media", "sandbox", "checkpoint", "run", "browser", "web_fetch"))


