"""Extracted _sys_prompt_base (monolith slice 7). Harness globals resolved at call time."""


def sys_prompt_base(harness):
    """GAMA_PROFILE_V1: return system prompt for the CURRENT profile (business = existing SYSTEM_PROMPT).

    RULES_V1: in code/general profile add rules from ~/.gama/rules/*.md, <cwd>/AGENTS.md
    and workspace/AGENTS.md (precedence user->project->team, cap 8000).
    """
    h = harness
    os = h.os
    sys = h.sys
    _re = h._re
    _external_profile = h._external_profile
    _cwd_effective = h._cwd_effective
    PRODUCT_SYSTEM_PROMPT = h.PRODUCT_SYSTEM_PROMPT
    _project_rules_for = h._project_rules_for
    _SMALL_MODEL_V = h._SMALL_MODEL_V
    SMALL_SYS_PROMPT = h.SMALL_SYS_PROMPT
    _profile = h._profile
    _cur_user = h._cur_user
    _system_knowledge_bridge = h._system_knowledge_bridge
    _code_like = h._code_like
    _intent_allows = h._intent_allows
    _intent_tool_hint = h._intent_tool_hint
    _business_signal = h._business_signal
    log = h.log
    SYSTEM_PROMPT = h.SYSTEM_PROMPT
    GENERAL_PROFILE_PROMPT = h.GENERAL_PROFILE_PROMPT
    FACT_RULES_V1 = h.FACT_RULES_V1
    GUI_RULE_V1 = h.GUI_RULE_V1
    PROSE_RULE_V1 = h.PROSE_RULE_V1
    LONG_TEXT_RULE_V1 = h.LONG_TEXT_RULE_V1
    CODE_PROFILE_PROMPT = h.CODE_PROFILE_PROMPT
    _rules_block = h._rules_block
    _stable_sys_code = h._stable_sys_code
    _skills_hint = h._skills_hint
    if _external_profile():
        base = PRODUCT_SYSTEM_PROMPT
        _cwd_proj = os.getcwd()
        try:
            _cwd_proj = _cwd_effective() or os.getcwd()
            base += "\nEnvironment: cwd=%s; OS=%s." % (_cwd_proj, sys.platform)
        except Exception:
            pass
        try:  # PUBLIC_RULES_PROJECT_V1: project rules are loaded from project/cwd, not the user message text
            _rn_sys, _rt_sys = _project_rules_for(_cwd_proj, cap=6000)
            if _rt_sys:
                base += "\nPROJECT RULES (%s):\n%s" % (_rn_sys or "rules", _rt_sys[:6000])
        except Exception:
            pass
        try:  # PUBLIC_USER_RULES_V1: global user rules (~/.gama/rules/*.md + ~/.gama/AGENTS.md)
            _ulines = []
            _urdir = os.path.expanduser("~/.gama/rules")
            if os.path.isdir(_urdir):
                for _ufp in sorted(os.listdir(_urdir))[:20]:
                    if _ufp.endswith((".md", ".txt")):
                        try:
                            _ulines.append(open(os.path.join(_urdir, _ufp), encoding="utf-8", errors="replace").read().strip())
                        except Exception:
                            pass
            _uglob = os.path.expanduser("~/.gama/AGENTS.md")
            if os.path.isfile(_uglob):
                try: _ulines.append(open(_uglob, encoding="utf-8", errors="replace").read().strip())
                except Exception: pass
            _utxt = "\n\n".join(x for x in _ulines if x)
            if _utxt.strip():
                base += "\nUSER RULES (~/.gama):\n" + _utxt[:4000]
        except Exception:
            pass
        try:  # PUBLIC_PROJECT_MEMORY_V1
            for _mp_sys in (os.path.join(_cwd_proj, ".gama", "MEMORY.md"),
                            os.path.join(os.getcwd(), ".gama", "MEMORY.md"),
                            os.path.expanduser("~/.gama/MEMORY.md")):
                if os.path.isfile(_mp_sys):
                    _mb_sys = open(_mp_sys, encoding="utf-8", errors="replace").read().strip()
                    if _mb_sys:
                        base += "\nPROJECT MEMORY (.gama/MEMORY.md):\n" + _mb_sys[:2500]
                        break
        except Exception:
            pass
        return base
    if _SMALL_MODEL_V.get() and str(os.environ.get("GAMA_SMALL_MODEL_MODE", "0")).strip().lower() in ("1", "true", "on", "yes"):
        return SMALL_SYS_PROMPT  # SMALL_MODEL_MODE_V1 (eksperimentalno, ukljucuje se env varom)
    p = _profile()
    # SYS_PROMPT_TEXT_V1 (2026-11-30, bug hunt): 'text' was a free variable -> NameError
    try:
        text = _cur_user() or ""
    except Exception:
        text = ""
    _kb = ""
    try:
        _kb = _system_knowledge_bridge()
        # KB_TRIM_V1 (2026-11-22): AGENTS.md was ~20k chars in every prompt.
        try:
            # KB_LEAN_DEFAULT_V1 (2026-12-08, GENERAL_TASKS_AUDIT: sistem-prompt 14.799 znakova
            # same for all 6 task types; the Word document had prompt_tokens=97,930 while
            # db_count() had the correct answer for 647 ms). Fleet/SQL/local blocks are noise for
            # vecinu zadataka -> 8000 postaje 3000, a kod zadaci ostaju na 2000.
            _cap = int(os.environ.get("GAMA_KB_CHARS", "8000"))
            if _code_like(text):
                # KB_CODE_FULL_V1 (2026-12-03): 2 KB was losing repo conventions; opencode sends ~16 KB.
                # PROMPT_DIET_V1: for code/bench tasks, system knowledge about fleet/local is noise
                _cap = int(os.environ.get("GAMA_KB_CODE_CHARS", "2000"))
        except Exception:
            _cap = 8000
        if _kb and len(_kb) > _cap:
            _kb = _kb[:_cap] + "\n...(skraceno; pitaj za detalj)"
    except Exception:
        _kb = ""
    if _code_like(text) and _intent_allows("write_force", text=text):
        _kb = ("NEVER delegate the task to another agent or CLI (opencode/codex/claude/aider). "
               "You solve it yourself with fs_read/fs_grep/fs_edit/run/test_run.\n\n"
               "CODE TASK RULES (follow strictly):\n"
               "1. Restate expected vs actual behavior in 2 lines; extract every code snippet from the issue.\n"
               "2. Reproduce first: run the snippet or the failing test and SEE it fail. No edit before that.\n"
               "3. Find the ROOT CAUSE: trace from the failing line to where the wrong value originates; "
               "fix there, not where the exception surfaces.\n"
               "4. Read the module's existing tests; after your edit run them. Green visible tests + the "
               "issue behavior are the only proof. Never edit tests to make them pass.\n"
               "5. Smallest possible diff; no refactors, no unrelated files, no formatting-only changes.\n"
               "6. If two consecutive attempts fail the same test, change strategy (re-read the issue, "
               "check sibling code) instead of retrying.\n"
               "7. To find files use fs_glob (fast), and fs_grep for content. NEVER run `find ~` or "
               "`find /opt` — that takes 30-60 s; if shell is unavoidable, restrict to one small directory.\n\n") + _kb
    # PROJ_MEMORY_V1 (2026-12-04, Claude Code paritet): .gama/MEMORY.md indeks + faktovi
    try:
        _pm = os.path.join(os.getcwd(), ".gama", "MEMORY.md")
        for _cand2 in (_pm,
                       os.path.join(os.environ.get("GAMA_PROJECT_DIR") or os.getcwd(), ".gama", "MEMORY.md"),
                       os.path.join(os.path.expanduser("~"), ".gama", "MEMORY.md")):
            if os.path.isfile(_cand2):
                _mem = open(_cand2, encoding="utf-8", errors="replace").read()[:2000]
                if _mem.strip():
                    _kb = "PROJEKTNA MEMORIJA (.gama/MEMORY.md):\n" + _mem + "\n\n" + _kb
                    log("PROJ_MEMORY_V1: %d znakova" % len(_mem))
                break
    except Exception:
        pass
    _ctx = ("\nKONTEKST RAZGOVORA: ako je kupac vec naveden u ovoj sesiji (npr. 'ja sam kupac X', "
            "'moje podatke', 'konto ...'), koristi TAJ naziv/konto u alatima ponuda/faktura i ne trazi ga ponovo. "
            "Ako podatak nije u sesiji, tek tada pitaj.\n") if (_business_signal(text) or not _code_like(text)) else ""
    try:
        import gama_turnplan as _TPs
        _idir = _TPs.directive(_TPs.classify(text))
    except Exception:
        _idir = ""
    if p == "business":
        _bz = SYSTEM_PROMPT + _ctx + (_kb or "") + (("\n" + _idir) if _idir else "")
        try:
            _ihb = _intent_tool_hint(text)
            if _ihb:
                _bz = _bz + "\n" + _ihb
        except Exception:
            pass
        return _bz
    if p == "full":
        # GENERAL_FIRST_V1: without a clear business signal -> general (opencode-style) prompt, not business
        _base_prompt = SYSTEM_PROMPT if _business_signal(text) else GENERAL_PROFILE_PROMPT
        base = _base_prompt + _ctx + FACT_RULES_V1 + (GUI_RULE_V1 if _re.search(r"(?i)(word|excel|powerpoint|prozor|klikni|otvori .*na|upisi|upiši|screenshot|ekran)", str(text)) else "") + PROSE_RULE_V1 + LONG_TEXT_RULE_V1 + (
            "\n\nPONASANJE (vazi uvijek): (1) Razumij zahtjev i odmah kreni alatima; "
            "(2) izaberi najbolje alate — ako su koraci NEZAVISNI (vise fajlova/izvora/provjera), pozovi SVE odjednom u istom odgovoru (paralelno); "
            "(3) ako alat padne, procitaj stvarnu gresku i promijeni argumente ili alat; ne ponavljaj isti failing poziv i ne odustaj poslije prve greske; "
            "(4) za slozen ili nesiguran zadatak nastavi dok nije stvarno provjereno (dokazi: izlaz alata, putanja, rc/broj); za obican zadatak budi efikasan; "
            "(5) ne istrazuj kod alata, ne izmisljaj, ne trazi potvrdu za citanje/provjeru/screenshot/fajl. "
            "Odgovor: kratko, konkretno, sa dokazom (putanja/komanda/broj). Ako podatak nije dostupan alatom, reci tacno 'nema podatka' i zasto. "
        )
        try:
            _rb = _rules_block()
            if _rb:
                base = base + "\n" + _rb
        except Exception:
            pass
        if _kb:
            base = base + "\n" + _kb
        try:
            _ih = _intent_tool_hint(text)
            if _ih:
                base = base + "\n" + _ih
        except Exception:
            pass
        try:
            if not _business_signal(text):
                _sh = _skills_hint(text)
                if _sh:
                    base = base + "\n" + _sh
        except Exception:
            pass
        if _idir:
            base = base + "\n" + _idir
        return base
    if p == "code":
        base = _stable_sys_code(CODE_PROFILE_PROMPT) + FACT_RULES_V1 + PROSE_RULE_V1 + LONG_TEXT_RULE_V1 + (
            "\nWRITE_BEFORE_CLAIM_V1: prije nego kazes da je nesto popravljeno/izmijenjeno, MORAS imati "
            "uspjesan write alat (fs_edit/fs_write/multi_file_edit). Ako nisi mijenjao fajlove, reci tacno "
            "'nisam mijenjao fajlove' i sta ti treba.\n"
            "\nFS_FIRST_V1: fajlove pisi alatom fs_write i citaj fs_read/fs_grep (NE preko shell "
            "echo/cat/printf — to kvari quoting i pravi nepotrebne korake). Shell koristi za komande "
            "(pytest, git, python3), ne za kreiranje/izmjenu fajlova.\n"
            "\nTESTS_ARE_CONTRACT_V1: ako u projektu postoje testovi, PROCITAJ ih — oni definisu tacan "
            "ugovor (imena funkcija, kljuceve, TACNE poruke greske, ivicne slucajeve). Ne mijenjaj testove; "
            "implementiraj tako da prolaze. Ako uputstvo i testovi se razilaze, testovi su mjerodavni."
        )
        try:
            _rb = _rules_block()
            if _rb:
                base = base + "\n" + _rb
        except Exception:
            pass
        try:  # PROJECT_RULES_V1: pravila PROJEKTA zadatka (AGENTS.md/CLAUDE.md/.cursorrules)
            _pname, _pbody = _project_rules_for(text)
            if _pbody:
                base = base + "\nPROJECT RULES (%s):\n%s" % (_pname, _pbody)
        except Exception:
            pass
        if _kb:
            base = base + "\n" + _kb
        if _idir:
            base = base + "\n" + _idir
        return base
    base = GENERAL_PROFILE_PROMPT
    # GENERAL_RULES_PROJECT_ONLY_V1: proizvodni general profil ne ubacuje interni user/team rules;
    try:
        _pname2, _pb = _project_rules_for(text, cap=8000)
        if _pb:
            base = base + "\nPROJECT RULES (%s):\n%s" % (_pname2, _pb)
    except Exception:
        pass
    if _kb:
        base = base + "\n" + _kb
    if _idir:
        base = base + "\n" + _idir
    try:
        _ihg = _intent_tool_hint(text)
        if _ihg:
            base = base + "\n" + _ihg
    except Exception:
        pass
    return base
