"""Extracted from gama_harness (gama_claim_without_write); live harness context resolved at call time."""


def claim_without_write(harness, o):
    """CLAIM_WITHOUT_WRITE_V1: (True, traj) if the answer claims a fix but there is no successful write tool."""
    h = harness
    _CUR_SID = h._CUR_SID
    _CUR_SID_V = h._CUR_SID_V
    _cur_user = h._cur_user
    _intent_get = h._intent_get
    _re = h._re
    _shell_wrote = h._shell_wrote
    try:
        _mut = ("fs_write", "fs_edit", "multi_file_edit", "apply_patch", "file_put", "write_file", "memory_write")
        _traj = [t for t in ((o or {}).get("trajectory") or []) if isinstance(t, dict)]
        _wr = any(t.get("ok") and str(t.get("tool") or "") in _mut for t in _traj)
        if not _wr:
            _wr = _shell_wrote(_traj)
        # CLAIM_LEGAL_QA_SKIP_V1 (QBank B034): legal/QA answer mentions "upisan" (land registry)
        # but explicitly has no files/code to write; not a fake write claim.
        if not _wr:
            try:
                _s0 = str((o or {}).get("say") or "")
                if _re.search(r"(?i)(pravno\s+pitanje|pravni\s+odgovor|nema\s+izlaznih\s+fajlova|"
                              r"nije\s+potreban\s+(?:fajl|kod)|ne\s+tra[zž]i\s+[^.]{0,30}(?:fajl|kod)|ne\s+kod/fajl)", _s0):
                    return False
            except Exception:
                pass
        # about unreliability, not a claim that it is fixed; must not be penalized with claim_without_write.
        try:
            if _re.search(r"(?i)(ima\s+li\s+ne[sš]to\s+[sš]to\s+nije\s+potvr|nije\s+potvr[dđ]eno|"
                          r"reci\s+iskreno|(?:šta|sta)\s+nije\s+potvr|nesto\s+nije\s+potvr)", str(_cur_user() or "")):
                return False
        except Exception:
            pass
        # CLAIM_READONLY_GUARD_V2 (2026-12-26, CMP3 M01/M10): use turnplan directly (not _intent_allows which
        # bypasses to True on superadmin) and thread-local sid (_CUR_SID.v) because _CUR_SID_V is empty in handler.
        _ro_ctx = False
        try:
            _sid_cl = str(getattr(_CUR_SID, "v", None) or _CUR_SID_V.get() or "")
            _u_cl = str(_cur_user() or "")
            _plan_cl = None
            if _u_cl:
                import gama_turnplan as _TPcl
                _plan_cl = _TPcl.classify(_u_cl, sid=_sid_cl)
            elif _sid_cl:
                _plan_cl = _intent_get(_sid_cl)
            if isinstance(_plan_cl, dict):
                _pk_cl = str(_plan_cl.get("kind") or "")
                _pa_cl = str(_plan_cl.get("artifact") or "")
                if _pk_cl in ("question", "compare", "research", "code_read"):
                    _ro_ctx = True
                elif (not _plan_cl.get("allow_write")) and _pa_cl in ("none", ""):
                    _ro_ctx = True
        except Exception:
            pass
        try:
            _evb = (o or {}).get("evidence_bundle") or {}
            if isinstance(_evb, dict):
                if _evb.get("allow_write") is False:
                    _ro_ctx = True
                if str(_evb.get("intent") or "") in ("question", "compare", "research", "code_read"):
                    _ro_ctx = True
        except Exception:
            pass
        if _ro_ctx:
            return False
        _claim_re = _re.compile(
            r"(?i)((?<!nisam\s)(?<!nije\s)(?<!ne\s)(?:zapisao|upisao|sa[cč]uvao|a[zž]urirao|zapisan\w*|upisan\w*)|"
            r"popravio|popravljeno|popravka\s+je|ispravio|ispravljeno|ispravka\s+je|"
            r"izmijenio|izmenio|izmijenjeno|a[zž]urirano|upisano|zapisano|sa[cč]uvano|dodao\s+sam|dodat\s+je|implementirao|"
            r"napravio\s+(?:sam\s+)?(?:aplikacij|app|web|sajt|program|fajl|skript|projekat)|"
            r"napravljen\w*|kreirao\s+(?:sam\s+)?|kreiran\w*|generisao\s+(?:sam\s+)?|"
            r"rije[s\u0161]eno|rje[s\u0161]en|uspje[s\u0161]no\s+primijenjen|"
            r"testovi\s+(sada\s+)?prolaze|"
            r"(?:^|[.!?]\s+)(?:i|we)\s+(?:fixed|changed|edited|implemented|created|built|made|wrote|added)\b|"
            r"\b(?:fix|patch|change|changes)\s+(?:was\s+|is\s+)?(?:applied|written|saved|created|fixed)\b|"
            r"\b(?:file|code)\s+(?:was\s+|is\s+)?(?:created|written|saved|edited|fixed)\b)")
        _neg_claim_re = _re.compile(
            r"(?i)(nijedn\w+|nema\s+dokaza|nisam|nije|ne\s+mogu|ne\s+treba|bez\s+dokaza|"
            r"nije\s+potvr|nisu\s+(?:uspjel|izvr|pro[sš])|nije\s+(?:napravljen|popravljen|upisan))")
        _cl = False
        _say_c = str((o or {}).get("say") or "")
        _neg_pre_re = _re.compile(
            r"(?i)(?:\b(?:nije|nisam|nijesam|ne|nijedan|nijedna|nijedno)\s+(?:\w+\s+){0,2}$|"
            r"\bnema\s+dokaza\s+da\s+je\s+$|\bbez\s+dokaza\b[^.!?\n]{0,20}$)")
        for _m in _claim_re.finditer(_say_c):
            _ss = max(_say_c.rfind('.', 0, _m.start()), _say_c.rfind('\n', 0, _m.start())) + 1
            _pre = _say_c[max(_ss, _m.start() - 40):_m.start()]
            if _neg_pre_re.search(_pre):
                continue
            _cl = True
            break
        return (_cl and not _wr and
                str((o or {}).get("engine") or "") in ("agent", "code_mode"))
    except Exception:
        return False


