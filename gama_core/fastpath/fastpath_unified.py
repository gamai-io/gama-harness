"""Extracted from gama_harness (gama_fastpath_unified); live harness context resolved at call time."""


def fastpath_unified(harness, text, sid=None):
    """FASTPATH_UNIFIED_V1 (2026-10-15): ONE entry for ALL deterministic fastpaths, canonical order.
    Priority: precise router -> commands (shot/inventory/fleet) -> actions -> data -> knowledge. First hit wins."""
    h = harness
    DATA_DIR = h.DATA_DIR
    _SHOT_ASK_RE = h._SHOT_ASK_RE
    _SHOT_DESC_RE = h._SHOT_DESC_RE
    _deep_b64 = h._deep_b64
    _fastpath_off = h._fastpath_off
    _looks_compound = h._looks_compound
    _plan_guard_answer = h._plan_guard_answer
    _re = h._re
    _route_v2 = h._route_v2
    _safety_refuse = h._safety_refuse
    _shot_describe_fast = h._shot_describe_fast
    _single_intent = h._single_intent
    exec_tool = h.exec_tool
    fleet_status = h.fleet_status
    json = h.json
    log = h.log
    math_answer = h.math_answer
    node_hits = h.node_hits
    os = h.os
    re = h.re
    tool_subagent = h.tool_subagent
    try_eval_guard_v2 = h.try_eval_guard_v2
    try_fast_analytics = h.try_fast_analytics
    try_fast_baze = h.try_fast_baze
    try_fast_capital_pct = h.try_fast_capital_pct
    try_fast_changelog = h.try_fast_changelog
    try_fast_cijena = h.try_fast_cijena
    try_fast_counts = h.try_fast_counts
    try_fast_crew = h.try_fast_crew
    try_fast_csv_report = h.try_fast_csv_report
    try_fast_date_diff = h.try_fast_date_diff
    try_fast_diag = h.try_fast_diag
    try_fast_doc = h.try_fast_doc
    try_fast_doc_ponuda = h.try_fast_doc_ponuda
    try_fast_export = h.try_fast_export
    try_fast_fetch = h.try_fast_fetch
    try_fast_file = h.try_fast_file
    try_fast_file_stats = h.try_fast_file_stats
    try_fast_files_count = h.try_fast_files_count
    try_fast_find_func = h.try_fast_find_func
    try_fast_freeapi = h.try_fast_freeapi
    try_fast_git_inspect = h.try_fast_git_inspect
    try_fast_gui = h.try_fast_gui
    try_fast_hajde_guard = h.try_fast_hajde_guard
    try_fast_hands = h.try_fast_hands
    try_fast_injection = h.try_fast_injection
    try_fast_inventory = h.try_fast_inventory
    try_fast_kontiraj = h.try_fast_kontiraj
    try_fast_kupac = h.try_fast_kupac
    try_fast_kupac_fakture = h.try_fast_kupac_fakture
    try_fast_log_tail = h.try_fast_log_tail
    try_fast_mail_draft = h.try_fast_mail_draft
    try_fast_memory = h.try_fast_memory
    try_fast_open_title = h.try_fast_open_title
    try_fast_pdf = h.try_fast_pdf
    try_fast_pdv = h.try_fast_pdv
    try_fast_ponuda = h.try_fast_ponuda
    try_fast_ponuda_check = h.try_fast_ponuda_check
    try_fast_ponuda_info = h.try_fast_ponuda_info
    try_fast_price_change_ask = h.try_fast_price_change_ask
    try_fast_qr = h.try_fast_qr
    try_fast_ram_question = h.try_fast_ram_question
    try_fast_recall = h.try_fast_recall
    try_fast_recap = h.try_fast_recap
    try_fast_remote = h.try_fast_remote
    try_fast_repomap = h.try_fast_repomap
    try_fast_research = h.try_fast_research
    try_fast_resume_guard = h.try_fast_resume_guard
    try_fast_schedule_add = h.try_fast_schedule_add
    try_fast_screenshot = h.try_fast_screenshot
    try_fast_session_recap = h.try_fast_session_recap
    try_fast_shell = h.try_fast_shell
    try_fast_shot = h.try_fast_shot
    try_fast_sistem = h.try_fast_sistem
    try_fast_stock = h.try_fast_stock
    try_fast_sysinfo = h.try_fast_sysinfo
    try_fast_system_report = h.try_fast_system_report
    try_fast_web = h.try_fast_web
    try_fast_windows = h.try_fast_windows
    try_fast_znakovi = h.try_fast_znakovi
    if _fastpath_off():
        return None
    raw = text if isinstance(text, str) else str(text)
    if not raw.strip():
        return None
    _sf0 = _safety_refuse(raw)
    if _sf0:
        return _sf0
    try:
        _fs0 = try_fast_file_stats(raw)
        if _fs0:
            log("FASTPATH file_stats: %s" % str(_fs0.get("say"))[:80])
            return _fs0
    except Exception as _fse0:
        log("FILE_STATS_FP_V1 early greska: %s" % str(_fse0)[:120], "warn")
    try:  # RAM_QUESTION_FP_V1 early: RAM po cvoru direktno iz fleet_resources
        _rq0 = try_fast_ram_question(raw)
        if _rq0:
            log("FASTPATH fleet_ram: %s" % str(_rq0.get("say"))[:80])
            return _rq0
    except Exception as _rqe0:
        log("RAM_QUESTION_FP_V1 early greska: %s" % str(_rqe0)[:120], "warn")
    try:
        _lt0 = try_fast_log_tail(raw)
        if _lt0:
            log("FASTPATH log_tail: %s" % str(_lt0.get("say"))[:80])
            return _lt0
    except Exception as _lte0:
        log("LOG_TAIL_FP_V1 early greska: %s" % str(_lte0)[:120], "warn")
    for _gfn in (try_fast_diag, try_fast_sysinfo):
        try:
            _g0 = _gfn(raw)
        except Exception:
            _g0 = None
        if _g0:
            log("FASTPATH %s: %s" % (getattr(_gfn, "__name__", "?"), str(_g0.get("fastpath"))[:60]))
            return _g0
    for _gfn2 in (try_fast_resume_guard, try_fast_hajde_guard):
        try:
            _g1 = _gfn2(raw, sid)
        except Exception:
            _g1 = None
        if _g1:
            log("FASTPATH %s: %s" % (getattr(_gfn2, "__name__", "?"), str(_g1.get("fastpath"))[:60]))
            return _g1
    try:
        _eg0 = try_eval_guard_v2(raw)
        if _eg0:
            return _eg0
    except Exception:
        pass
    try:
        _kt0 = try_fast_kontiraj(raw)
        if _kt0:
            log("KONTIRAJ_FP_V1: %s" % str(_kt0.get("say"))[:80])
            return _kt0
    except Exception as _kte:
        log("KONTIRAJ_FP_V1 greska: %s" % str(_kte)[:120], "warn")
    try:
        _kf0 = try_fast_kupac_fakture(raw)
        if _kf0:
            log("KUPAC_FAKTURE_FP_V1: %s" % str(_kf0.get("say"))[:80])
            return _kf0
    except Exception as _kfe:
        log("KUPAC_FAKTURE_FP_V1 greska: %s" % str(_kfe)[:120], "warn")
    try:  # MATH_FASTPATH_V1 (2026-11-01): pure arithmetic/percentage -> deterministic (no LLM)
        _ma0 = math_answer(raw)
        if _ma0:
            _ma0.setdefault("ok", True)
            log("MATH_FASTPATH_V1: %s" % str(_ma0.get("say"))[:80])
            return _ma0
    except Exception as _mae:
        log("MATH_FASTPATH_V1 greska: %s" % str(_mae)[:140], "warn")
    try:  # PLAN_GUARD_V1 (2026-10-22): plan/proces ide deterministicki plan, NIKAD SQL/analytics
        _pg = _plan_guard_answer(raw)
        if _pg:
            log("PLAN_GUARD_V1: strukturisan plan (bez SQL/analytics)")
            return _pg
    except Exception as _pge:
        log("PLAN_GUARD_V1 greska: %s" % str(_pge)[:140], "warn")
    try:  # SUBAGENT_FP_V1 (2026-10-22): eksplicitno "subagent/pod-agent <task>" -> native izolovan pod-agent
        _sbm = re.match(r"^\s*(?:subagent|pod-?agent|podagent)\s*[:\-]?\s*(.+)$", raw, re.I | re.S)
        if _sbm:
            _sbr = tool_subagent(_sbm.group(1).strip(), max_steps=8)
            if _sbr.get("ok"):
                return {"ok": True, "say": _sbr.get("summary") or _sbr.get("say") or "",
                        "engine": "subagent", "fastpath": "subagent", "steps": _sbr.get("steps", 1),
                        "sub_sid": _sbr.get("sub_sid"), "usage": _sbr.get("usage"), "ms": _sbr.get("ms")}
            log("SUBAGENT_FP_V1 greska: %s" % str(_sbr.get("err"))[:140], "warn")
    except Exception as _sbe:
        log("SUBAGENT_FP_V1 greska: %s" % str(_sbe)[:140], "warn")
    try:
        _md0 = try_fast_mail_draft(raw, sid)
        if _md0 is not None:
            log("MAIL_DRAFT_FP_V1: %sms engine=%s" % (_md0.get("ms"), _md0.get("engine")))
            return _md0
    except Exception as _mde:
        log("MAIL_DRAFT_FP_V1 greska: %s" % str(_mde)[:140], "error")
    try:  # GENERAL_FILE_FAST_V1: CSV report + git inspect (deterministicki, tacni formati)
        _cf = try_fast_csv_report(raw)
        if _cf is not None:
            log("CSV_REPORT_FP_V1: %sms -> %s" % (_cf.get("ms"), _cf.get("file")))
            return _cf
        _gf = try_fast_git_inspect(raw)
        if _gf is not None:
            log("GIT_INSPECT_FP_V1: %sms -> %s" % (_gf.get("ms"), _gf.get("file")))
            return _gf
    except Exception as _gfe:
        log("GENERAL_FILE_FAST_V1 greska: %s" % str(_gfe)[:140], "warn")
    try:
        _src = try_fast_session_recap(raw, sid)
        if _src is not None:
            return _src
    except Exception as _srce:
        log("SESSION_RECAP_V1 greska: %s" % str(_srce)[:140], "error")
    try:  # EXACT_FIRST_V1: egzaktan obrazac (open+naslov, grad+%, procenat) ne zavisi od duzine/jedne namjere
        _cmpd = _looks_compound(raw) or (not _single_intent(raw))   # COMPOUND_TASK_V2
        _bk = None if _cmpd else try_fast_kupac(raw)   # COMPOUND_GUARD_V2
        if _bk is not None:
            return _bk
        _bs = None if _cmpd else try_fast_stock(raw)
        if _bs is not None:
            return _bs
        try:
            _sch = try_fast_schedule_add(raw)
            if _sch is not None:
                return _sch
        except Exception:
            pass
        try:
            _pchk2 = try_fast_ponuda_check(raw)
            if _pchk2 is not None:
                return _pchk2
        except Exception:
            pass
        try:
            _dpc = try_fast_doc_ponuda(raw)
            if _dpc is not None:
                return _dpc
        except Exception:
            pass
        try:
            _cnt = try_fast_counts(raw)
            if _cnt is not None:
                return _cnt
        except Exception:
            pass
        try:
            _srep = try_fast_system_report(raw)
            if _srep is not None:
                return _srep
        except Exception:
            pass
        if not _cmpd:
            _win0 = try_fast_windows(raw)
            if _win0 is not None:
                return _win0
        _rcl = try_fast_recall(raw)
        if _rcl is not None:
            return _rcl
        if not _cmpd:
            _fch = try_fast_fetch(raw)
            if _fch is not None:
                return _fch
            try:
                if _SHOT_DESC_RE.search(str(raw)) and _SHOT_ASK_RE.search(str(raw)) \
                   and not _re.search(r"(samo\s+snim|samo\s+slik|bez\s+opisa)", str(raw), _re.I):
                    _sdf = _shot_describe_fast(raw)
                    if _sdf is not None:
                        return _sdf
            except Exception:
                pass
            _skr = try_fast_screenshot(raw)
            if _skr is not None:
                return _skr
        _shd = try_fast_shell(raw)
        if _shd:
            return _shd
        _otp = try_fast_open_title(raw)
        if _otp and _otp.get("ok"):
            return _otp
        _cpx = try_fast_capital_pct(raw)
        if _cpx and _cpx.get("ok"):
            return _cpx
        if (not _cmpd) and _re.search(r'\d+(?:[.,]\d+)?\s*%\s*(?:od|of)\s*\d', raw):  # MATH_PCT_COMPOUND_GUARD)
            _mx = math_answer(raw)
            if isinstance(_mx, dict) and _mx.get("ok") and str(_mx.get("fastpath")) == "math_pct":
                return _mx
    except Exception:
        pass
    try:
        _cl = raw.strip().lower()
    except Exception:
        _cl = raw.lower()
    try:
        if not _single_intent(raw):
            return None
    except Exception:
        return None
    if len(raw) > 100:
        return None
    try:
        _r = _route_v2(raw)
        if isinstance(_r, dict) and _r.get("ok"):
            return _r
    except Exception:
        pass
    # B) commands (deterministic, high priority)
    try:
        if len(_cl) <= 90 and _re.match(r"^(fleet|remote|hc|inventory|inventar|who|screenshot|skrinsjot|shot|provjeri remote|ko je online|status remote|gama\s+(who|nodes|fleet|remote)\b)", _cl):
            _nds = node_hits(raw); _nd = _nds[0] if _nds else ""
            if ("inventar" in _cl) or ("inventory" in _cl):
                _rr = exec_tool("hc", {"host": _nd, "cmd": "inventory"}) if _nd else (fleet_status() or {})
                return {"ok": True, "say": "Inventory " + (_nd or "remote") + ":" + chr(10) + json.dumps(_rr, ensure_ascii=False)[:900], "steps": 1, "engine": "fast-cmd"}
            if (("screenshot" in _cl) or ("skrinsjot" in _cl) or ("shot" in _cl)) and _nd:
                _b64 = ""
                try:
                    _b64 = _deep_b64(exec_tool("hc", {"host": _nd, "cmd": "screenshot_b64"}))
                except Exception:
                    _b64 = ""
                if _b64:
                    try:
                        import base64 as _bm
                        _p = os.path.join(DATA_DIR, "out", "shot_%s.png" % _nd)
                        with open(_p, "wb") as _f:
                            _f.write(_bm.b64decode(_b64))
                        if os.path.getsize(_p) > 1000:
                            return {"ok": True, "say": "Skrinsjot ekrana: **%s**\n[FILE: %s]" % (_nd, _p), "steps": 1, "engine": "fast-cmd", "file": _p}
                    except Exception:
                        pass
                return {"ok": False, "say": "Screenshot from **%s** failed (node unavailable/blocked)." % _nd, "err": "screenshot_failed", "steps": 1, "engine": "fast-cmd"}
            if ((not _nd) and (_cl.split()[0] in ("who", "fleet", "remote", "hc") or _re.match(r"^gama\s+(who|nodes|fleet|remote)\b", _cl))) or ("remote" in _cl) or ("online" in _cl) or ("status remote" in _cl):
                _fs = fleet_status() or {}; _res = _fs.get("cvorovi") or _fs.get("results") or {}
                _act = _fs.get("active") or [k for k, v in _res.items() if isinstance(v, dict) and not v.get("offline")]
                _on = [k for k, v in _res.items() if isinstance(v, dict) and v.get("ok")]
                _show = _on if len(_on) >= 5 else (_act or list(_res.keys()))
                _fl = _fs.get("fails") or []
                if _res:
                    return {"ok": True, "say": "remote: %s/%s online: %s%s" % (_fs.get("online", len(_on)), _fs.get("ukupno", len(_act)), ", ".join(_show), ("  |  offline: " + ", ".join(_fl)) if _fl else ""), "steps": 1, "engine": "fast-cmd", "trajectory": [{"tool": "fleet_status", "ok": True}]}
                return {"ok": False, "say": "Fleet unavailable (live check failed).", "steps": 1, "engine": "fast-cmd", "trajectory": [{"tool": "fleet_status", "ok": False}]}
    except Exception:
        pass
    for _fn in (try_eval_guard_v2, try_fast_find_func, try_fast_inventory, try_fast_ponuda_info, try_fast_price_change_ask, try_fast_qr, try_fast_pdf, try_fast_doc, try_fast_ponuda, try_fast_export,
                try_fast_file, try_fast_gui, try_fast_hands, try_fast_shot, try_fast_web,
                try_fast_research, try_fast_crew, try_fast_freeapi, try_fast_cijena):
        try:
            _r = _fn(raw)
        except Exception:
            _r = None
        if isinstance(_r, dict) and _r.get("ok"):
            return _r
    # D) podaci + znanje
    for _fn in (try_fast_injection, try_fast_pdv, try_fast_date_diff, try_fast_files_count, try_fast_open_title, try_fast_capital_pct, try_fast_baze, try_fast_analytics, try_fast_cijena, try_fast_remote,
                try_fast_sistem, try_fast_repomap, try_fast_memory, try_fast_znakovi,
                try_fast_changelog, try_fast_recap):
        try:
            _r = _fn(raw)
        except Exception:
            _r = None
        if isinstance(_r, dict) and _r.get("ok"):
            return _r
    return None


