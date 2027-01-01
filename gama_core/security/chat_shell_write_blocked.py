"""Extracted from gama_harness (_chat_shell_write_blocked) into gama_core.security.chat_shell_write_blocked; live harness context resolved at call time."""


def _chat_shell_write_blocked(harness, cmd):
    """CHAT_NO_SHELL_WRITE_V2 (2026-12-15, live audit): read-only chat/agent must not write through shell.
    Use intent (allow_write/write_force), not the bare word 'pdf' from a URL."""
    h = harness
    _CUR_SID_V = h._CUR_SID_V
    _EFFECTIVE_TEXT = h._EFFECTIVE_TEXT
    _cur_user = h._cur_user
    _exec_plan_fresh = h._exec_plan_fresh
    _intent_allows = h._intent_allows
    _no_limit = h._no_limit
    _product_desktop = h._product_desktop
    _re = h._re
    _shell_cmd_writes = h._shell_cmd_writes
    _superadmin = h._superadmin
    _unwrap_bwrap_cmd = h._unwrap_bwrap_cmd
    log = h.log
    try:
        if _product_desktop():
            return {"blocked": False}  # DESKTOP_OPEN_V1: no regex intent gate; permission mode decides
        if _no_limit() or _superadmin(str(_CUR_SID_V.get() or "")):
            return {"blocked": False}  # SUPERADMIN_FULL_SHELL_V1: superadmin = full access like opencode
        _rc = _unwrap_bwrap_cmd(cmd)
        if not _shell_cmd_writes(_rc):
            return {"blocked": False}
        _sidsv = str(_CUR_SID_V.get() or "")
        _ucsv = str(_cur_user() or "")
        try:
            if _EFFECTIVE_TEXT[0]:
                _ucsv = str(_EFFECTIVE_TEXT[0])
        except Exception:
            pass
        if _sidsv.startswith(("swe-", "swebench-")):
            return {"blocked": False}
        try:
            _allow_w = bool(_intent_allows("write_force", text=_ucsv, sid=_sidsv))
        except Exception:
            _allow_w = True
        _strong_no = bool(_re.search(
            r"(?i)(bez\s+(?:ikakvih?\s+)?(?:novih\s+)?(?:pisanja|upisa|izmjena|promjena|mijenjanja|dodirivanja)|"
            r"ne\s+(?:pisi|pi\u0161i|pisati|mijenjaj|diraj)|nemoj\s+(?:pisati|pisati\s+kod|mijenjati|dodavati|kreirati|upisivati(?!\s+globalno)|upisati(?!\s+globalno))|"
            r"without\s+(?:writing|changing|editing)|do\s+not\s+(?:write|modify|edit)|no\s+(?:new\s+)?(?:writes?|code\s+changes?))", _ucsv))
        _explicit_w = bool(_re.search(
            r"(?i)\b(?:napi[sš]i|sa[cč]uvaj|spremi|upi[sš]i|kreiraj|napravi|izvezi|preuzmi|download|skini|snimi|"
            r"generi[sš]i|popravi|ispravi|fix|patch|izmijeni|dodaj|instaliraj|install|deploy|build|compile|kompajliraj|"
            # EN/FR: write intent must survive non-Bosnian requests
            r"create|write|save|make|generate|edit|modify|add|execute|run|test|"
            r"obri[sš]i|izbri[sš]i|ukloni|preimenuj|premjesti|premesti|delete|remove|rename|move|"
            r"cr[ée]e?[rz]?|cr[ée]ez|[ée]cri[rv]e?[sz]?|enregistr\w*|sauvegard\w*|modifi\w*|"
            r"ajout\w*|ex[ée]cut\w*|lance[rz]?|lancer|g[ée]n[ée]r\w*|"
            r"erstell\w*|erzeug\w*|schreib\w*|anleg\w*|bau\w*|"
            r"cre[ae]r\w*|escrib\w*|ejecut\w*|gener[ae]r\w*|a[ñn]ad\w*|"
            r"scriv\w*|esegu\w*|aggiung\w*|"
            r"criar\w*|escrev\w*|execut\w*|adicion\w*)\b", _ucsv))
        if (_strong_no or ((not _allow_w) and not _explicit_w)) and not _exec_plan_fresh():
            log("CHAT_NO_SHELL_WRITE_V1: blokiran shell upis u read-only chatu: %s" % _rc[:100], "warn")
            return {"blocked": True, "gated": "chat_no_file", "tool": "run",
                    "err": "CHAT_NO_SHELL_WRITE_V1: user did not request writes — do not write through shell in read-only chat."}
    except Exception:
        pass
    return {"blocked": False}

