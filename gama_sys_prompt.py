"""Extracted from gama_harness (gama_sys_prompt); live harness context resolved at call time."""


def sys_prompt(harness):
    """System prompt + LANGUAGE_LOCK (user language) + app workspace hint when building an app."""
    h = harness
    OPENCODE_TOOL_FIRST_V1 = h.OPENCODE_TOOL_FIRST_V1
    PRODUCT_SYSTEM_PROMPT = h.PRODUCT_SYSTEM_PROMPT
    SYSTEM_PROMPT = h.SYSTEM_PROMPT
    _CUR_SID_V = h._CUR_SID_V
    _GAMA_AGENTS_DIR = h._GAMA_AGENTS_DIR
    _app_workspace_ensure = h._app_workspace_ensure
    _cur_user = h._cur_user
    _external_profile = h._external_profile
    _re = h._re
    _sys_prompt_base = h._sys_prompt_base
    _system_state_block = h._system_state_block
    os = h.os
    try:
        base = _sys_prompt_base()
    except Exception:
        base = h.PRODUCT_SYSTEM_PROMPT if _external_profile() else h.SYSTEM_PROMPT
    if _external_profile():
        return base + "\nAlways respond in the user's language (use English if the user's language is unclear)." + _system_state_block() + h.OPENCODE_TOOL_FIRST_V1
    try:
        _t = ""
        try:
            _t = str(_cur_user() or "")
        except Exception:
            _t = ""
        _sid = ""
        try:
            _sid = str(_CUR_SID_V.get() or "")
        except Exception:
            _sid = ""
        import gama_lang as _GLw
        _lg = _GLw.detect(_t, sid=_sid).get("lang") or "bs"
        base = base + "\n" + _GLw.lock(_lg)
        try:
            import gama_turnplan as _TPw
            _pl = _TPw.classify(_t, sid=_sid) if _t else None
            if _pl and _pl.get("allow_write") and str(_pl.get("artifact") or "") == "app":
                _ws = _app_workspace_ensure(_t, _sid)
                if _ws:
                    base = base + ("\nAPP_WORKSPACE: Work ONLY inside `%s` (create the app files there; never write into workspace). "
                                   "Create a runnable entrypoint + needed files, run a syntax/smoke test, and report exact paths and output." % _ws)
        except Exception:
            pass
        # PROFILE_MEMORY_INJECT_V1 (21.12.2026): trajne cinjenice o korisniku (ime, firma, projekti)
        # uvijek u system promptu, u svakom tabu/sesiji — ne zavisi od brain indeksa/gatewaya.
        try:
            import glob as _gpm
            _plines = []
            _seen_pl = set()
            _roots_pl = ["workspace/.agents/memory/gama", h._GAMA_AGENTS_DIR + "/memory/gama"]
            _cand_pl = []
            for _rp in _roots_pl:
                for _pat in ("korisnik-*.md", "*projekti*.md", "*preferenc*.md"):
                    for _fp in _gpm.glob(os.path.join(_rp, _pat)):
                        try: _cand_pl.append((os.path.getmtime(_fp), _fp))
                        except Exception: pass
            for _mt, _fp in sorted(set(_cand_pl), reverse=True)[:8]:
                try:
                    _txt = open(_fp, "r", encoding="utf-8", errors="replace").read()
                except Exception:
                    continue
                for _ln in _txt.splitlines():
                    _ls = _ln.strip()
                    if not _ls or _ls.startswith(("#", "---", "tags:", "updated:", "status:")):
                        continue
                    _ls = _re.sub(r"^-\s*\[[^\]]*\]\s*(\[[^\]]*\]\s*)*", "", _ls)
                    _ls = _re.sub(r"\s*\[GAMA-MEM sha256:[a-f0-9]+\]", "", _ls).strip()
                    if len(_ls) < 6:
                        continue
                    if _re.search(r"(?i)(radim u|zovem se|korisnik:|projektu)", _ls) and _ls not in _seen_pl:
                        _seen_pl.add(_ls)
                        _plines.append(_ls[:240])
                    if len(_plines) >= 8:
                        break
                if len(_plines) >= 8:
                    break
            if _plines:
                base = base + "\nTRAJNE CINJENICE O KORISNIKU (PROFILE_MEMORY_V1; koristi ih bez ponovnog trazenja):\n" + "\n".join("- " + _x for _x in _plines[:8])
        except Exception:
            pass
    except Exception:
        pass
    return base + _system_state_block() + h.OPENCODE_TOOL_FIRST_V1


