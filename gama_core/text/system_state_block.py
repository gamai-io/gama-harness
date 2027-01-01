"""Extracted from gama_harness (_system_state_block) into gama_core.text.system_state_block; live harness context resolved at call time."""


def _system_state_block(harness):
    """SYSTEM_STATE_V1: dynamic but day-stable system facts (prompt-cache friendly) + tool discipline."""
    h = harness
    TOOLS = h.TOOLS
    WORKDIR = h.WORKDIR
    _cwd_effective = h._cwd_effective
    _profile = h._profile
    os = h.os
    time = h.time
    try:
        import datetime as _dts, socket as _sks, platform as _plt0
        _now = _dts.datetime.now()
        _wdb = ("ponedjeljak", "utorak", "srijeda", "četvrtak", "petak", "subota", "nedjelja")[_now.weekday()]
        try:
            _tz = time.strftime("%Z")
        except Exception:
            _tz = ""
        try:
            _host = _sks.gethostname()
        except Exception:
            _host = "?"
        try:
            _cwd = _cwd_effective() or os.getcwd()
        except Exception:
            _cwd = WORKDIR
        try:
            _nt = len(TOOLS)
        except Exception:
            _nt = 0
        try:
            _prof = _profile()
        except Exception:
            _prof = "?"
        return ("\n\nSYSTEM_STATE_V1 (trenutno stanje sistema — koristi ovo, ne pogađaj): datum=%s (%s) TZ=%s; host=%s; OS=%s; cwd=%s; profil=%s; alata=%d.\n"
                "TOOL_DISCIPLINE_V1: imena alata i argumente uzmi TACNO iz schema; ako nisi siguran koji alat ili kako se zove, pozovi tool_search/list_tools/help; NIKAD ne izmišljaj ime alata, putanju ni komandu. "
                "Za stanje sistema/fajlove/mrežu/bazu vreme proveri odgovarajućim alatom; za duge poslove stavi args.timeout (do 1800s) ili koristi background/stream; ne ponavljaj isti (alat, args) bez promene pristupa. "
                "Preferiraj fs_read/fs_grep/fs_glob za fajlove, a shell/run za komande; pre nego što tvrdiš da je nešto urađeno, proveri rezultat alatom." % (
                    _now.strftime("%Y-%m-%d"), _wdb, _tz, _host, _plt0.system(), str(_cwd)[:160], str(_prof)[:16], int(_nt)))
    except Exception:
        return ""

