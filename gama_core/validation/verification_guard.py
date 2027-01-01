# -*- coding: utf-8 -*-
"""Extracted _verification_claim_guard (VER_CLAIM_GATE_V1); harness globals resolved at call time."""


def verification_claim_guard(harness, say, tools, text=None, _inner=False, _rep_state=None):
    """VER_CLAIM_GATE_V1: unproven claims are not accepted as proof.

    Keeps negative/conditional sentences; replaces only the offending sentence.
    """
    _ALIAS_TOOLS = harness._ALIAS_TOOLS
    _VER_CLAIM_SENT_RE = harness._VER_CLAIM_SENT_RE
    _VER_FAKEPROOF_RE = harness._VER_FAKEPROOF_RE
    _claim_content_guard = harness._claim_content_guard
    _delegation_proof = harness._delegation_proof
    _cur_user = harness._cur_user
    _CUR_SID = harness._CUR_SID
    _CUR_SID_V = harness._CUR_SID_V
    os = harness.os
    _re = harness._re
    re = harness.re
    json = harness.json
    if text is not None and not _inner:
        return _claim_content_guard(say, tools, text, lambda *a, **k: verification_claim_guard(harness, *a, **k))
    s = str(say or "")
    if not s:
        return s, False
    try:  # VER_CLAIM_READONLY_SKIP_V1 (CMP3 M07): read-only math/explanation answer with no tools must not get
        # "Nisam potvrdio... nema dokaza iz alata" footer.
        if not tools:
            import gama_turnplan as _TPvg
            _ut_vg = str(text or _cur_user() or "")
            _sid_vg = str(getattr(_CUR_SID, "v", None) or _CUR_SID_V.get() or "")
            _pl_vg = _TPvg.classify(_ut_vg, sid=_sid_vg) if _ut_vg else None
            if isinstance(_pl_vg, dict) and str(_pl_vg.get("kind") or "") in ("question", "compare", "research", "code_read"):
                return s, False
    except Exception:
        pass
    try:
        if _re.search(r"(?i)(koji\s+(?:si\s+)?(?:alat|tool)|koje\s+(?:si\s+)?alate|koji\s+alat|(?:šta|sta)\s+si\s+koristio|(?:šta|sta)\s+si\s+koristila|jesi\s+li\s+(?:ga\s+)?(?:koristio|zvao)|je\s+li\s+uspio|koji\s+je\s+zadnji\s+(?:alat|zapis)|prema\s+trenutnom\s+odgovoru)", str(text or "")):
            return s, False
    except Exception:
        pass
    # HASH_CLAIM_GUARD_V1 (2026-12-15, live human test): 64-hex "sha256" claim must exist
    try:
        _hashes = _re.findall(r"(?<![0-9a-fA-F])[0-9a-fA-F]{64}(?![0-9a-fA-F])", s)
        if _hashes:
            _blob = json.dumps(tools or [], ensure_ascii=False, default=str).lower()
            _badh = [h for h in _hashes if h.lower() not in _blob]
            if _badh:
                for _h in _badh:
                    s = s.replace(_h, "[hash nije provjeren]")
                return s, True
    except Exception:
        pass
    try:
        # FILE_SIZE_CLAIM_GUARD_V1 (2026-12-15, live human test): "4091 bytes" without an actual
        if _re.search(r"(?i)\b\d{2,}\s*(?:bajt|bytes)\b", s):
            _sizes = set()
            def _size_add(_p):
                try:
                    if isinstance(_p, str) and os.path.isfile(_p):
                        _sizes.add(int(os.path.getsize(_p)))
                except Exception:
                    pass
            for _p in _re.findall(r"(/[^\s`\"'<>)]+\.(?:py|txt|md|json|csv|sql|sh|js|ts|yaml|yml|log|pdf|xlsx|xlsm|docx|pptx|zip|png|jpg|jpeg|webp))", s):
                _size_add(_p)
            for _t in (tools or []):
                if not isinstance(_t, dict):
                    continue
                _a = _t.get("args") or {}
                for _k in ("path", "file", "dst"):
                    _size_add(_a.get(_k) if isinstance(_a, dict) else None)
                # shell `stat -c%s /path` / `wc -c /path` / `ls -l /path`
                _cmd = str((_a or {}).get("cmd") or (_a or {}).get("command") or "") if isinstance(_a, dict) else ""
                for _p in _re.findall(r"(/[^\s`\"'<>|;]+)", _cmd):
                    _size_add(_p)
            if _sizes:
                _bad_size = False
                for _m in _re.finditer(r"(?i)(\d{2,})\s*(bajt|bytes)", s):
                    if int(_m.group(1)) not in _sizes:
                        s = s.replace(_m.group(0), "velicina nije provjerena")
                        _bad_size = True
                if _bad_size:
                    return s, True
    except Exception:
        pass
    try:
        if (not tools) and _re.search(r"(?i)(bez\s+(?:ikakvih?\s+)?(?:alata|upisa|izmjena)|"
                                      r"ne\s+(?:koristi|zovi)\s+(?:alata|alate)|nemoj\s+upisivati)", str(text or "")):
            _action_claim = bool(_re.search(r"(?i)(^\s*(a[zž]urirano|upisano|zapisano|sa[cč]uvano)\s*[:\-])|"
                                            r"\b(?:ja\s+)?sam\s+(?:napravio|uradio|upisao|zapisao|sa[cč]uvao|popravio|poslao)\b", s))
            if not _action_claim:
                return s, False
    except Exception:
        pass
    try:  # EVIDENCE_PROVES_CLAIMS_V1: actual bundle (changes/green test) is evidence.
        # EVIDENCE_SID_SCOPE_V1 (2026-12-15, regression): without an active sid DO NOT read the persistent
        # "anon" bundle (old changes from earlier processes falsely proved claims).
        _esid = str(_CUR_SID_V.get() or "").strip()
        if _esid:
            import gama_evidence as _GEvg
            _bvg = _GEvg.get(_esid)
            if _bvg and (_GEvg.has_edits(_bvg) or _GEvg.green_test(_bvg)):
                return s, False
    except Exception:
        pass
    try:
        _task_action = bool(re.search(r"(?i)(fajl|dokument|docx|pdf|xlsx|mail|mejl|sql|baza|kupc|ponud|faktur|"
                                      r"obri[sš]i|izbri[sš]i|napravi|napi[sš]i|kreiraj|posalji|po[sš]alji|"
                                      r"instaliraj|deploy|pokreni|izvr[sš]i|popravi|refaktor|"
                                      r"provjeri|provjer|testiraj|otvori|klikni|skeniraj)", str(text or "")))
        if (not tools) and (not _task_action):
            return s, False
    except Exception:
        pass
    # EXPLAIN_NO_CLAIM_V1 (2026-11-16): pure explanation (without claims about action/check)
    # ne smije dobiti "Nisam potvrdio" footer.
    try:
        _no_claim = not re.search(r"(?i)\b(napravio|napravljen|poslao|poslano|dodao|implementirao|deployao|obrisao|instalirao|popravio|izmijenio|aktivirao|povezao|postavio|sredio|rije[sš]io|omogu[cć]io|zavr[sš]io|provjerio|provjerila|provjereno|potvrdio|potvrdila|potvr[dđ]eno)\b", s)
        if _no_claim and not _re.search(r"(?m)^[ \t]*(?:Dokaz|izlaz|output|komanda|rezultat izvr[sš]avanja)\s*:", s):
            return s, False
    except Exception:
        pass
    def _vn(x):
        _x = str(x or "").lower()
        try:
            _x = str(_ALIAS_TOOLS.get(_x, _x)).lower()
        except Exception:
            pass
        if _x in ("run", "shell", "bash", "exec"):
            return _x
        if _x in ("gamashell", "sandbox_shell"):
            return "shell"
        if _x in ("gama-local_bash", "gama_local_bash", "gama-local-run", "gama_run", "gama-run",
                  "local_bash", "bash_local", "run_shell", "run_shell_command", "shell_run"):
            return "run"
        return _x
    names = set()
    for t in (tools or []):
        if isinstance(t, dict):
            _f = t.get("file")
            if t.get("ok") is True or (_f and os.path.exists(str(_f))):
                names.add(_vn(t.get("tool") or t.get("name") or ""))
        else:
            names.add(_vn(t))
    # DELEGATION_EVIDENCE_V1: delegated executor with ok:true/evidence is valid evidence.
    _deleg = False
    try:
        _deleg = _delegation_proof(tools)
        if _deleg:
            names.add("subagent")
    except Exception:
        _deleg = False
    read_proof = names & {"sql", "sql_schema", "web_search", "web_fetch", "read", "fs_read", "fs_glob",
                          "run", "shell", "bash", "exec", "gamashell", "sandbox_shell",
                          "find", "ocr", "ocr_text", "pdf_read", "xlsx_read", "memory_search", "memory_read",
                          "brain_history", "brain_stats", "fleet_status", "fleet_resources", "hc", "hands",
                          "mcp", "dbx", "graph_query", "vision", "observe", "subagent",
                          "ssh", "pypi_stats", "session_recall", "gama", "code_mode", "models",
                          "calc", "sid_facts", "llm_explain", "llm_prose", "tool_search", "skill_find"}
    action_proof = names & {"fs_write", "fs_edit", "apply_patch", "write_file", "file_put", "multi_file_edit",
                            "make_doc", "make_pdf", "make_xlsx", "ponuda", "mail", "wa_send", "wa_send_file",
                            "send_file", "smb_put", "export", "file_copy", "file_move", "delete_file", "file_delete", "fs_delete", "git", "git_push",
                            "git_pr", "run", "shell", "bash", "exec", "gamashell", "sandbox_shell", "hc", "hands", "fleet", "fleet_status", "fleet_resources",
                            "subagent", "install", "deploy", "tts", "qr", "image", "media", "video"}
    rep = "Nisam potvrdio: u ovom koraku nema izvršene izmjene/provjere (nema dokaza iz alata)."
    action_re = _re.compile(
        r"(?i)\b(napravio|napravljen|napravljeno|poslao|poslano|poslala|dodao|dodano|implementirao|implementirano|"
        r"deployao|deployano|obrisao|obrisano|instalirao|instalirano|popravio|popravljen|popravljeno|"
        r"izmijenio|izmijenjen|izmijenjeno|aktivirao|aktiviran|povezao|povezan|postavio|postavljen|sredio|sredjen|"
        r"rije[sš]io|rije[sš]en|omogu[cć]io|omogu[cć]en|zavr[sš]io|zavr[sš]eno|sve otklju[cč]ano|sada ima|"
        r"sve je povezano|sve je aktivno)\b")
    try:
        _ok_tools = [t for t in (tools or []) if isinstance(t, dict) and t.get("ok") is True]
    except Exception:
        _ok_tools = []
    if (not _ok_tools) and _VER_FAKEPROOF_RE.search(s) \
            and not _re.search(r"(?i)\b(?:ako|ukoliko|kada|kad|bi\s+trebalo|treba\s+provjeriti)\b", s):
        _out2, _infence = [], False
        for _ln2 in s.split("\n"):
            if _ln2.lstrip().startswith("```"):
                _infence = not _infence
                continue
            if _infence:
                continue
            if _VER_FAKEPROOF_RE.match(_ln2):
                continue
            _out2.append(_ln2)
        _scrubbed = "\n".join(_out2).strip()
        if _rep_state is not None:
            _rep_state["used"] = True
        out2 = (_scrubbed + "\n\n" + rep) if _scrubbed else rep
        return out2, True
    need = set()
    low = s.lower()
    if _re.search(r"\b(mail|mejl|email|e-mail)\b", low): need |= {"mail"}
    if _re.search(r"\b(wa|whatsapp|poruk\w*)\b", low): need |= {"wa_send", "wa_send_file"}
    if _re.search(r"\b(fajl|file|dokument|pdf|docx|xlsx|word|excel)\b", low): need |= {"fs_write", "fs_edit", "apply_patch", "make_doc", "make_pdf", "make_xlsx", "ponuda", "send_file", "file_put", "file_copy", "file_move", "smb_put", "tts", "qr", "image", "media", "video", "run", "shell", "bash", "exec"}
    if _re.search(r"\b(obris|izbris|delete)\w*", low): need |= {"delete_file", "file_delete"}
    if _re.search(r"\b(obris|izbris|delete|rm)\w*", low):
        try:
            for _dp in _re.findall(r"(/[^\s`'\"),;:]+|/tmp/[^\s`'\"),;:]+)", str(text or ""))[:5]:
                if _dp and not os.path.exists(_dp):
                    return s, False
        except Exception:
            pass
    if _re.search(r"\b(shell|komand|bash|terminal|deploy|instal)\w*", low): need |= {"run", "shell", "bash", "exec", "deploy", "install"}
    if _re.search(r"\b(hc|flot|masin|screenshot|snimak)\w*", low): need |= {"hc", "hands", "fleet_status"}
    if _re.search(r"\b(sql|baza|kupac|artikl|zalih|promet)\w*", low): need |= {"sql", "sql_schema"}
    if _deleg:
        return s, False
    if need and (names & need):
        return s, False
    # A real read-only verification tool is enough for "provjerio/potvrdio" sentences.
    verify_claim = bool(_VER_CLAIM_SENT_RE.search(s))
    if verify_claim and read_proof:
        return s, False

    def _clean(m):
        sent = m.group(0)
        claims = list(_re.finditer(action_re.pattern + r"|\b(?:provjerio|provjerila|provjereno|potvrdio|potvrdila|potvrđeno|potvrdjeno)\b", sent, _re.I))
        if claims and all(_re.search(r"(?i)\b(?:nisam|nijesam|nije|nisu|nismo|ne)\s+(?:(?:ništa|nista|još|jos|nikad|nikada|to|ga|je|ih)\s+)*$", sent[:claim.start()]) for claim in claims):
            return sent
        if not action_re.search(sent) and _re.fullmatch(r"(?i)\s*(?:potvrđeno|potvrdjeno|potvrdio\s+sam(?:\s+primitak)?|potvrdila\s+sam(?:\s+primitak)?)\s*[:—–-]?\s*(?:primitak\s+)?oznak[aue]\s+[\w-]+(?:\s*[—–-]?\s*(?:samo\s+)?u\s+ovoj\s+sesiji)?[.!]?\s*", sent):
            return sent
        _tt = str(text or "")
        _ids = set(_re.findall(r"\b[A-Z][A-Z0-9_-]{3,}\b", _tt))
        if (_ids and any(i in sent for i in _ids)
                and _re.search(r"(?i)\b(?:samo\s+potvrdi|zapamti|u\s+ovoj\s+sesiji|nemoj\s+.*(?:upisivati|pamtiti))\b", _tt)
                and not action_re.search(sent)
                and not _re.search(r"(?i)\b(?:fajl|file|baza|sql|mail|mejl|poslao|poslala|zakazao|napravio|izvršio|pročitao|provjerio)\b", sent)):
            return sent
        if (not action_re.search(sent)
                and _re.search(r"(?i)\b(?:nema|nemam|nemamo)\b[^.!?\n]{0,60}\b(?:izvor|dokaz|alat|baz|memorij|podatak|potvrd)\w*", sent)):
            return sent
        if _re.search(r"(?i)\b(ako|ukoliko|kada|kad|bi\s+trebalo|treba\s+provjeriti|bih|bismo|ću|ćemo|o[cč]ekivano|predlo[zž]\w*)\b|pytest\.raises|with\s+pytest|u\s+pytest\s+obliku", sent):
            return sent
        if _rep_state is None:
            return rep
        if _rep_state.get("used"):
            return ""
        _rep_state["used"] = True
        return rep

    out = s
    _umap = {}
    def _pm(mm):
        _k = "\x00P%d\x00" % len(_umap)
        _umap[_k] = mm.group(0)
        return _k
    _mout = _re.sub(r"(?i)(?:https?://|www\.)[^\s<>()\"']+|\b[\w.+-]+@[\w.-]+\.\w{2,}\b", _pm, out)
    if action_re.search(_mout) and not (names & need if need else action_proof):
        _mout = _re.sub(r"[^.!?\n]*\b(?:napravio|napravljen|napravljeno|poslao|poslano|poslala|dodao|dodano|implementirao|implementirano|deployao|deployano|obrisao|obrisano|instalirao|instalirano|popravio|popravljen|popravljeno|izmijenio|izmijenjen|izmijenjeno|aktivirao|aktiviran|povezao|povezan|postavio|postavljen|sredio|sredjen|rije[sš]io|rije[sš]en|omogu[cć]io|omogu[cć]en|zavr[sš]io|zavr[sš]eno|sve otklju[cč]ano|sada ima|sve je povezano|sve je aktivno)\b[^.!?\n]*[.!?]?", _clean, _mout, flags=_re.I)
    if verify_claim and not read_proof:
        _mout = _VER_CLAIM_SENT_RE.sub(_clean, _mout)
    out = _mout
    for _k, _v in _umap.items():
        out = out.replace(_k, _v)
    return out, (out != s)
