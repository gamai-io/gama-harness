"""Extracted from gama_harness (gama_intent_tool_hint); live harness context resolved at call time."""


def intent_tool_hint(harness, text):
    """INTENT_TOOL_HINT_V1: tell the model which tool to use first (less wandering)."""
    h = harness
    _re = h._re
    node_hits = h.node_hits
    try:
        t = str(text or "").lower()
        _h = []
        _nodes = []
        try:
            _nodes = node_hits(t)
        except Exception:
            _nodes = []
        _node = _nodes[0] if _nodes else ""
        _explicit_machine = bool(_re.search(
            r"(?i)(\bna\s+ma[sš]in\w*|\bna\s+[cč]voru\b|\bna\s+cvoru\b|"
            r"\bna\s+kompjuteru\b|\bna\s+ra[cč]unaru\b|\bna\s+ra[cč]unar\b|\bna\s+laptopu\b)", t))
        _node_action = bool(_re.search(
            r"(?i)(\botvori\w*|\botvor\w*|\bklikni\b|\bukucaj\b|\bupi[sš]i\b|"
            r"\bscreenshot\b|\bsnimak ekrana\b|\bdisplej\b|\bslik\w*\s+ekrana\b)", t))
        _open_file = bool(_re.search(
            r"(?i)\botvori\w*\s+(fajl|file|datotek\w*|folder|direktorij|url|link|https?://|/|~/)", t))
        _machine_verb = _explicit_machine or (_node_action and not _open_file)
        _node_status = bool(_re.search(
            r"(?i)\b(stanje|status|inventar\w*|inventory|who|windows|prozor\w*|radi\s+li|online|"
            r"ukljucen\w*|uklju[cč]en\w*|otvoren\w*|desktop)\b", t))
        _ram_q = bool(_re.search(r"(?i)(\bram\w*|slobodn\w*\s+memor)", t))
        # BRAIN_local_HINT_V1 (20.12.2026): mozak/brain -> memory_search (ne web/Gamma Knife, ne agentmem);
        # local -> memory_search + remote1 ~/local.sh (ne nodecs/gateway :18090).
        if not _ram_q and _re.search(r"(?i)(\bmozak\b|\bbrain\b|\bmemory_search\b|memorij\w*|sve ti je tamo|pretrazi\s+(?:gama\s+)?mozak)", t):
            _h.append("memorija/mozak -> memory_search(query=<tema>, k=5); NE web_search za 'gama mozak' (nije Gamma Knife) i NE agentmem")
        if _re.search(r"(?i)\blocal\b|cluster", t):
            _h.append("local -> memory_search(query='local remote1 local.sh pristup status', k=5); zatim ssh(host='remote1', cmd=\"~/local.sh 'hostname; uptime'\") (remote1 ~/local.sh, EFP cert); NE nodecs, NE gateway :18090, NE hc shell (remote1 hc2d nema shell)")
        if _re.search(r"(?i)(pypi|phypi|pypistats|download\w*|skidan\w*|preuzimanj\w*)", t):
            _h.append("PyPI download statistika nasih paketa -> pypi_stats(days=5) (svi gamai paketi, pypistats.org bez mirrora, token nije potreban); pypi_stats izlaz je kompletan — nakon njega ODMAH odgovori tabelom; NE zovi shell/fs_read/run/ssh, ne provjeravaj tokene/API ponovo, ne ponavljaj memory_search; NE research/web_search")
        if _re.search(r"(?i)(huggingface|hf[_ ]?token|hf[_ ]?kljuc|nas\s+kljuc|nase\s+kljuceve|api\s+kljuc|gamacode_keys|hagin)", t):
            _h.append("nasi kljucevi -> lokalno workspace/.gamacode_keys.env nije citljiv (gama uid) -> ODMAH ssh(host='remote1', cmd=\"grep -E '^(HUGGINGFACE|HF_|PYPI_|OPENROUTER_|DEEPSEEK_)' ~/.gamacode_keys.env | sed -E 's/=.*/=<postavljeno>/'\") (remote1 ~/.gamacode_keys.env); NE rekurzivni grep -r/find po ~, /opt, /var/lib/gama; ne ispisuj punu vrijednost kljuca bez izricitog zahtjeva")
        if _re.search(r"(?i)(screenshot|snimak ekrana|displej|slika ekrana)", t):
            _h.append("screenshot -> hc(host,'shot_region 0 0 1280 720') ili see; vrati [FILE:]")
        _bare_node = bool(_node and _re.match(r"(?i)^\s*" + _re.escape(str(_node)) + r"\s*[.!?]*\s*$", t))
        if _ram_q:
            _h.append("RAM -> fleet_resources (ne hc po cvoru)")
        elif _node and (_machine_verb or _node_status or _bare_node):
            _cmd = "cmd=windows (ili who/screenshot)"
            if _bare_node and not (_machine_verb or _node_status):
                _cmd = "cmd=who + inventory"
            if _re.search(r"(?i)(screenshot|snimak ekrana|displej|slik\w*\s+ekrana)", t):
                _cmd = "cmd=screenshot"
            elif _re.search(r"(?i)\b(stanje|status|inventar\w*|inventory)\b", t) and not _node_action:
                _cmd = "cmd=who + inventory"
            else:
                _m_app = _re.search(r"(?i)\botvori\w*\s+(?:program\s+|app\s+)?([a-z0-9_.\-]+)", t)
                _app = _m_app.group(1) if _m_app else ""
                if (_app and not node_hits(_app)
                        and _app not in ("prozor", "windows", "desktop", "fajl", "folder",
                                         "program", "aplikacija", "aplikaciju", "app")):
                    _cmd = 'cmd="run %s"' % _app
            _h.append("masina/cvor -> hc host=%s %s" % (_node, _cmd))
        elif _machine_verb and not _node:
            _h.append("masina/cvor nije naveden -> fleet_status (lista cvorova), pa hc host=<node> ...")
        if _re.search(r"(?i)(\b(sta|šta)\s+(sve\s+)?ima[šs]|\bkoje\s+alate\b|\bkoji\s+alat\w*\b|"
                      r"\bkoje\s+toolove\b|\b(sta|šta)\s+moze[šs]\b|\b(sta|šta)\s+umije[šs]\b)", t):
            _h.append("alati -> objasni iz registrovanih alata (all_tools/TOOLS) i pozovi tool_search za pretragu; ne izmisljaj imena")
        if _re.search(r"(?i)(glasovn\w* poruk|voice poruk|\btts\b|izgovori)", t):
            _h.append("glas -> tts(text); odgovor sadrzi [FILE:]")
        if _re.search(r"(?i)\bnotion\b", t):
            _h.append("notion -> notion_search/notion_read/notion_append")
        if _re.search(r"(?i)(flot\w*|ko je online|status cvorova)", t):
            _h.append("remote -> fleet_status")
        _machine_ctx = bool(_node and _machine_verb)
        if not _machine_ctx and _re.search(r"(?i)(pdf\b|napravi pdf|u pdf)", t):
            _h.append("PDF -> make_pdf i [FILE:]")
        if not _machine_ctx and _re.search(r"(?i)(excel|xlsx|tabela)", t):
            _h.append("tabela -> make_xlsx/make_doc")
        if not _machine_ctx and _re.search(r"(?i)(word|docx|dokument)", t):
            _h.append("dokument -> make_doc")
        if _re.search(r"(?i)(generisi sliku|nacrtaj|fotografij)", t):
            _h.append("slika -> image(prompt)")
        if _re.search(r"(?i)(video|snimak videa)", t):
            _h.append("video -> video(prompt)")
        if not _machine_verb and _re.search(r"(?i)(otvori|klikni|ukucaj|pokreni .* na)", t):
            _h.append("GUI -> node_agent(host, zadatak) ili hc + verify_screen")
        if _h:
            return "PRVI ALAT ZA OVAJ ZAHTJEV: " + "; ".join(_h[:4])
    except Exception:
        return ""
    return ""


