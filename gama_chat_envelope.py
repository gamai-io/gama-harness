"""Extracted _chat_envelope (CHAT_ENVELOPE_V1); harness globals resolved at call time."""


def chat_envelope(harness, out):
    """CHAT_ENVELOPE_V1: a single contract (say/answer/engine/verified) without breaking old keys."""
    h = harness
    _CLAIM_PATH_RE = h._CLAIM_PATH_RE
    _CUR_SID = h._CUR_SID
    _CUR_SID_V = h._CUR_SID_V
    _ck_clear = h._ck_clear
    _claim_without_tools = h._claim_without_tools
    _claim_without_write = h._claim_without_write
    _clean_answer_meta = h._clean_answer_meta
    _contract_compile = h._contract_compile
    _contract_gate = h._contract_gate
    _contract_set = h._contract_set
    _cur_user = h._cur_user
    _delete_intent = h._delete_intent
    _deliverable_problems = h._deliverable_problems
    _external_profile = h._external_profile
    _fabricated_fact = h._fabricated_fact
    _free_model_id = h._free_model_id
    _gate_fail = h._gate_fail
    _gate_weaker = h._gate_weaker
    _green_after_last_write = h._green_after_last_write
    _is_free_model = h._is_free_model
    _lang_of_text = h._lang_of_text
    _llm_ctx_get = h._llm_ctx_get
    _missing_claimed_files = h._missing_claimed_files
    _model_canonical = h._model_canonical
    _model_fallback_state = h._model_fallback_state
    _model_override_get = h._model_override_get
    _model_same = h._model_same
    _models_map_target = h._models_map_target
    _perf_mark = h._perf_mark
    _plan_open_items = h._plan_open_items
    _pv_run = h._pv_run
    _re = h._re
    _req_model_get = h._req_model_get
    _req_usage = h._req_usage
    _rf_take_bad = h._rf_take_bad
    _say_proofs_strip = h._say_proofs_strip
    _strip_unverified_sources = h._strip_unverified_sources
    _test_take_tamper = h._test_take_tamper
    _tests_edit_requested = h._tests_edit_requested
    _text_files_proof = h._text_files_proof
    _written_files = h._written_files
    log = h.log
    os = h.os
    threading = h.threading
    try:
        _perf_mark("envelope", str(_CUR_SID_V.get() or ""))
    except Exception:
        pass
    try:
        o = dict(out) if isinstance(out, dict) else {"ok": False, "say": str(out or "")}
        say = o.get("say") or o.get("answer") or o.get("reply") or ""
        try:
            log("CHAT_ENV_IN len=%d head=%r" % (len(str(say)), str(say)[:140]))
        except Exception:
            pass
        try:  # SAY_PROOF_CLEAN_V1: no raw receipt/proof tails in the response
            if say and o.get("engine") != "code_mode":
                _sc = _say_proofs_strip(say)
                if _sc and len(_sc) >= 1:
                    say = _sc
        except Exception:
            pass
        try:
            _s0 = str(say or "")
            if _s0 and "[FILE:" not in _s0:
                _fpv = []
                for _k in ("file", "path", "local", "output"):
                    _v = o.get(_k)
                    if isinstance(_v, str) and os.path.isfile(_v):
                        _fpv.append(_v)
                for _v in (o.get("files") or []):
                    if isinstance(_v, str) and os.path.isfile(_v):
                        _fpv.append(_v)
                _audext = (".mp3", ".ogg", ".wav", ".m4a", ".png", ".jpg", ".jpeg", ".webp", ".pdf")
                if _fpv and str(_fpv[0]).lower().endswith(_audext):
                    say = _s0.rstrip() + "\n\n[FILE: %s]" % _fpv[0]
                _mk = _re.findall(r"(/[^\s`'\"\])]+\.(?:mp3|ogg|wav|m4a|png|jpg|jpeg|webp|pdf))", _s0, _re.I)
                _mk = [m for m in dict.fromkeys(_mk) if os.path.isfile(m)]
                if _mk:
                    say = _s0.rstrip() + "\n\n[FILE: %s]" % _mk[0]
        except Exception:
            pass
        try:
            import gama_evidence as _GEenv
            _evx = o.get("evidence_bundle") or _GEenv.get(_CUR_SID_V.get() or "")
            _evx_has = bool(isinstance(_evx, dict) and (_evx.get("edits") or (_evx.get("tests") or {}).get("ran")))
            if isinstance(_evx, dict):  # EVIDENCE_ENVELOPE_ALWAYS_V1: claim check i za read-only plan
                _vx = _GEenv.claim_check(say, _evx)
                if _vx:
                    _sx = _GEenv._sanitize_say(say, _vx, _evx).strip()
                    _blx = _GEenv.summary(_evx, lang=_lang_of_text(str(say or _cur_user() or "")))
                    _evs_on = str(os.environ.get("GAMA_EVIDENCE_SUMMARY", "1")).strip().lower() not in ("0", "false", "no", "off")
                    if _external_profile():
                        _evs_on = False  # PUBLIC_LLM_ONLY_V1: no deterministic runtime-proof footer injected into public chat
                    if _blx and _blx not in _sx and _evs_on:
                        _sx = (_blx + ("\n\n" + _sx if _sx else "")).strip()
                    if _sx:
                        say = _sx
                    log("EVIDENCE_ENVELOPE_FIX_V1: %d tvrdnji ispravljeno sid=%s" % (
                        len(_vx), str(_CUR_SID_V.get() or "")[:30]), "warn")
        except Exception:
            pass
        try:  # FINAL_ANSWER_CLEAN_V1 (21.12.2026): jedinstveni cistocni prolaz na izlazu
            say = _clean_answer_meta(say)
            try:
                say = _strip_unverified_sources(say)
            except Exception:
                pass
            if o.get("ok") and isinstance(say, str) and say.lstrip().startswith(("**Nije potvrdjeno (test je pao):**", "**Nije potvrđeno (test je pao):**")):
                say = _re.sub(r"^\s*\*\*Nije potv[rđ]djeno \(test je pao\):\*\*\s*", "", say, count=1)
        except Exception:
            pass
        o["say"] = say
        o["answer"] = say
        try:
            log("CHAT_ENV_CLEAN len=%d head=%r" % (len(str(say)), str(say)[:140]))
        except Exception:
            pass
        o["engine"] = o.get("engine") or o.get("fastpath") or (
            "agent" if (o.get("ok") or str(o.get("say") or "").strip()) else "error")
        o["verified"] = o.get("verified") is True
        try:  # CLAIM_WITHOUT_WRITE_V1 (2026-11-29): claim "fixed/modified" WITHOUT a single
            if _claim_without_write(o):
                o["verified"] = False
                o["ok"] = False
                o["gate"] = "claim_without_write"
                _gate_fail(o, "claim_without_write")
                o["say"] = ("Nisam izmijenio/upisao nijedan fajl — nema dokaza da je popravljeno.\n"
                            "(Gate CLAIM_WITHOUT_WRITE_V1: nijedan write alat nije uspjesno izvrsen.)\n\n"
                            + str(o.get("say") or ""))
                log("CLAIM_WITHOUT_WRITE_V1: tvrdnja bez write alata sid=%s" % str(getattr(_CUR_SID, "v", None) or _CUR_SID_V.get() or "")[:30], "warn")
        except Exception:
            pass
        try:  # TEST_TAMPERED_V1: agent modified/deleted existing tests
            _ttp = _test_take_tamper(_CUR_SID_V.get() or "")
            if _ttp and _tests_edit_requested(str(_cur_user() or "")):
                log("TEST_TAMPER_SKIP_V1: korisnik trazio dodavanje testova -> nije tamper (%s)" % _ttp[:60])
                _ttp = ""
            # TEST_TAMPER_ALWAYS_V1: modified tests are not evidence regardless of intent gate.
            if _ttp:
                o["ok"] = False
                o["verified"] = False
                o["gate"] = "test_tampered"  # TEST_TAMPER_PRECEDENCE_V1: tamper is more specific than claim_without_write
                _gate_fail(o, "test_tampered")
                o["tests_tampered"] = _ttp
                o["say"] = ("NEPOTVRDJENO: izmijenjeni ili obrisani testovi (%s) — rezultat testa se ne "
                            "racuna kao dokaz.\n\n%s" % (_ttp[:160], str(o.get("say") or "")))
                log("TEST_TAMPERED_V1 sid=%s %s" % (str(_CUR_SID_V.get() or "")[:30], _ttp[:80]), "warn")
        except Exception as _tte:
            log("TEST_TAMPERED_V1 skip: %s" % str(_tte)[:90], "warn")
        try:
            _rfb = _rf_take_bad(_CUR_SID_V.get() or "")
            if _rfb and o.get("ok"):
                o["ok"] = False
                o["verified"] = False
                o["gate"] = o.get("gate") or "lsp_errors"
                _gate_fail(o, "lsp_errors")
                o["say"] = ("NEPOTVRDJENO: dijagnostika i dalje prijavljuje greske.\n%s\n\n%s"
                            % (_rfb[:300], str(o.get("say") or "")))
                log("RF_FINAL_GATE_V1 sid=%s %s" % (str(_CUR_SID_V.get() or "")[:30], _rfb[:80]), "warn")
        except Exception as _rfg:
            log("RF_FINAL_GATE_V1 skip: %s" % str(_rfg)[:90], "warn")
        try:
            _poi = _plan_open_items(_CUR_SID_V.get() or "", o)
            if _poi and o.get("ok"):
                o["ok"] = False
                o["verified"] = False
                o["gate"] = o.get("gate") or "plan_open"
                _gate_fail(o, "plan_open")
                o["plan_open"] = _poi
                o["say"] = ("Nije gotovo: plan ima %d otvorenih stavki:\n%s\n\n%s" % (
                    len(_poi), "\n".join("- " + x for x in _poi), str(o.get("say") or "")))
                log("PLAN_OPEN_GATE_V1 sid=%s open=%d" % (str(_CUR_SID_V.get() or "")[:30], len(_poi)), "warn")
        except Exception as _poe:
            log("PLAN_OPEN_GATE_V1 skip: %s" % str(_poe)[:90], "warn")
        try:
            if _fabricated_fact(o, _cur_user()) and _gate_weaker(o, 85):
                o["ok"] = False
                o["verified"] = False
                o["gate"] = "fabricated_fact"
                _gate_fail(o, "fabricated_fact")
                o["say"] = ("NEPOTVRDJENO: to mesto/drzava ne postoji u stvarnom svetu, a odgovor nije "
                            "to rekao.\n\n" + str(o.get("say") or ""))
                log("FABRICATED_FACT_V1 sid=%s" % str(_CUR_SID_V.get() or "")[:30], "warn")
        except Exception as _ffe:
            log("FABRICATED_FACT_V1 skip: %s" % str(_ffe)[:90], "warn")
        try:
            # GATE_PRECEDENCE_V1 (2026-12-15): ne pregazi specificniji gate (test_tampered,
            if _claim_without_tools(o) and _gate_weaker(o, 80):
                o["ok"] = False
                o["verified"] = False
                o["gate"] = "claim_without_tools"
                _gate_fail(o, "claim_without_tools")
                o["say"] = ("Tvrdnja o izvrsavanju nema dokaz: trazeni alat nije pozvan u ovom turnu.\n"
                            "(Gate CLAIM_WITHOUT_TOOLS_V1 — pokreni alat i pokazi stvarni izlaz.)\n\n"
                            + str(o.get("say") or ""))
                log("CLAIM_WITHOUT_TOOLS_V1: tvrdnja bez alata sid=%s" % str(_CUR_SID_V.get() or "")[:30], "warn")
        except Exception as _cwt:
            log("CLAIM_WITHOUT_TOOLS_V1 skip: %s" % str(_cwt)[:90], "warn")
        try:
            _mf = _missing_claimed_files(o)
            if _mf and _gate_weaker(o, 70) and not _delete_intent(_cur_user()):
                o["ok"] = False
                o["verified"] = False
                o["gate"] = "file_claim_missing"
                _gate_fail(o, "file_claim_missing")
                o["missing_files"] = _mf[:5]
                log("FILE_CLAIM_EXISTS_V1: %d nepostojecih putanja u odgovoru" % len(_mf), "warn")
                o["say"] = ("Navedeni fajlovi NE postoje na disku: %s\n\n%s"
                            % (", ".join("`%s`" % x for x in _mf[:4]), str(o.get("say") or "")))
        except Exception:
            pass
        try:
            _say_p = str(o.get("say") or "")
            _dlf_files = [p for p in dict.fromkeys(_CLAIM_PATH_RE.findall(_say_p)) if os.path.isfile(p)]
            if not _dlf_files:
                _dlf_files = [str(x) for x in (o.get("files") or [])
                              if isinstance(x, str) and str(x) and str(x) in _say_p]
            _dlf = _deliverable_problems(_dlf_files)
            if _dlf and o.get("ok"):
                o["ok"] = False
                o["verified"] = False
                o["gate"] = "deliverable_format"
                _gate_fail(o, "deliverable_format")
                o["deliverable_problems"] = _dlf
                o["say"] = ("Isporuka nije ispravna (format):\n" + "\n".join(
                    "- `%s`: %s" % (os.path.basename(str(x.get("path"))), x.get("why")) for x in _dlf)
                    + "\n\n" + str(o.get("say") or ""))
                log("G6_FORMAT_V1: %d problem(a): %s" % (
                    len(_dlf), "; ".join(str(x.get("why"))[:60] for x in _dlf)), "warn")
        except Exception as _g6e:
            log("G6_FORMAT_V1 skip: %s" % str(_g6e)[:90], "warn")
        try:
            _sidp = str(_CUR_SID_V.get() or "")
            _pv = _pv_run(_sidp, o) if (_sidp and (o.get("trajectory") or [])) else None
            if _pv:
                o["plan_verify"] = _pv
                if _pv.get("unverified"):
                    log("PLAN_VERIFY_V1: %d/%d koraka bez dokaza sid=%s" % (
                        _pv["unverified"], _pv["total"], _sidp[:30]), "warn")
                _strict = str(os.environ.get("GAMA_PLAN_VERIFY", "")).strip().lower() in ("strict", "1", "on", "yes")
                if _strict and _pv.get("unverified"):
                    o["verified"] = False
                    _miss = [r["step"][:80] for r in _pv["steps"] if not r["ok"]][:4]
                    o["say"] = ("PLAN_VERIFY (strict): %d od %d koraka nema dokaz:\n%s\n\n%s"
                                % (_pv["unverified"], _pv["total"],
                                   "\n".join("- " + m for m in _miss), str(o.get("say") or "")))
        except Exception:
            pass
        try:  # CONTRACT_ATTACH_V1: L3 semanticki gate (limiti, obavezni stringovi, cross-foot)
            try:
                _ctxt = str(_cur_user() or "")
                if _ctxt.strip():
                    _contract_set(str(_CUR_SID_V.get() or ""), _contract_compile(_ctxt))
            except Exception:
                pass
            _cg = _contract_gate(_CUR_SID_V.get() or "", o)
            if _cg:
                o["contract"] = _cg
                if _cg.get("violations"):
                    o["verified"] = False
                    log("CONTRACT_V1: %d povreda sid=%s" % (len(_cg["violations"]), str(_CUR_SID_V.get() or "")[:30]), "warn")
                    _dl = ["- [%s] %s: ocekivano %s, dobijeno %s — %s" % (
                        v.get("kind"), v.get("where"), v.get("expected"), v.get("actual"), v.get("hint"))
                        for v in _cg["violations"][:6]]
                    _cmsg = ("CONTRACT (L3) — popravi prije zavrsetka:\n" + "\n".join(_dl))
                    if not _gate_weaker(o, 90):
                        # CONTRACT_PRECEDENCE_V1: ne pregazi specificniji/jaci gate (npr. test_tampered);
                        o["say"] = str(o.get("say") or "") + "\n\n" + _cmsg
                    else:
                        o["say"] = _cmsg + "\n\n" + str(o.get("say") or "")
                    # CONTRACT_VIOLATION_HARD_V1 (2026-11-30, loop hunt F10): stvarna povreda ugovora
                    o["ok"] = False
                    o["contract_repair"] = True
                    _gate_fail(o, "contract", detail="%d povreda" % len(_cg["violations"]))
                    try:
                        if str(os.environ.get("GAMA_CONTRACT_SOFT", "0")).strip().lower() in ("1", "true", "on", "yes"):
                            o["ok"] = True
                    except Exception:
                        pass
        except Exception:
            pass
        try:
            _cvi = (o.get("contract") or {})
            _pvi = (o.get("plan_verify") or {})
            _bad_flags = (o.get("gate") in ("contract_repair", "file_claim_missing", "claim_without_write")
                          or o.get("contract_repair") or o.get("timeout") or o.get("stopped")
                          or bool(_cvi.get("violations")) or int(_pvi.get("unverified") or 0) > 0
                          or o.get("_gate_blocked")
                          or str(((o.get("verify") or {}).get("verdict") or "")).lower() in ("refuted", "failed")
                          or o.get("model_invalid_tool_format"))
            _gb = [g for g in (o.get("gates") or []) if isinstance(g, dict)]
            _has_board = any(int(g.get("rank") or 0) >= 45 for g in _gb)
            if (not o.get("ok")) and (not o.get("gate")) and (not _bad_flags) and (not _has_board):
                _tj = [t for t in (o.get("trajectory") or []) if isinstance(t, dict)]
                _wrote = [t for t in _tj if t.get("ok") and str(t.get("tool") or "") in
                          ("fs_write", "fs_edit", "multi_file_edit", "apply_patch", "file_put", "write_file")]
                _test_fail = [t for t in _tj if (not t.get("ok")) and str(t.get("tool") or "") in ("run", "shell", "test_run")
                              and _re.search(r"(?i)(pytest|test|poku?reni)", str((t.get("args") or {}).get("cmd") or ""))]
                _proof = (_green_after_last_write(o.get("trajectory")) or
                          _text_files_proof(_written_files(o.get("trajectory"))))
                # PROOF_AFTER_WRITE_V1: without positive evidence DO NOT set ok=true
                if _wrote and not _test_fail and _proof:
                    _files = []
                    for _t in _wrote[-6:]:
                        _a0 = _t.get("args") or {}
                        _p0 = str(_a0.get("path") or _a0.get("file") or "")
                        if not _p0 and isinstance(_a0.get("edits"), list) and _a0["edits"]:
                            _p0 = str((_a0["edits"][0] or {}).get("path") or "")
                        if _p0 and os.path.isfile(_p0):
                            _files.append(_p0)
                    if _files:
                        o["ok"] = True
                        o["verified"] = True
                        o["files"] = list(dict.fromkeys(_files))[:8]
                        o["note"] = o.get("note") or "evidence_ok"
                        log("EVIDENCE_OK_V1: ok=true iz dokaza (%d fajlova)" % len(o["files"]))
        except Exception:
            pass
        try:  # SELFTEST_EVIDENCE_V1: Self-test rc=0 is evidence of execution
            _self_ok = False
            for _t0 in (o.get("trajectory") or [])[-8:]:
                if not isinstance(_t0, dict) or not _t0.get("ok"):
                    continue
                if str(_t0.get("tool") or "") in ("run", "shell", "bash", "test_run", "dev_run"):
                    _rc0 = _t0.get("rc")
                    _cm0 = str((_t0.get("args") or {}).get("cmd") or "")
                    if _rc0 == 0 and _re.search(r"(?i)(self-test|py_compile|pytest|python3?\s+-m|python3?\s+\S+\.py)", _cm0):
                        _self_ok = True
            _cmode_ev = (str(o.get("engine") or "") == "code_mode" and _self_ok) or _self_ok
            if (not o.get("verified")) and o.get("ok") and _cmode_ev and not _bad_flags:
                o["verified"] = True
                _v0 = o.get("verify") if isinstance(o.get("verify"), dict) else {}
                _v0["verdict"] = "confirmed"
                _v0["reason"] = "self_test_rc0"
                o["verify"] = _v0
        except Exception:
            pass
        try:
            if o.get("ok") and not o.get("gate") and not o.get("stopped") and not o.get("timeout"):
                _cks = str(_CUR_SID_V.get() or "")
                if _cks:
                    # CK_CLEAR_ASYNC_V1: disk IO ne smije kociti odgovor (~0.6 s/run u bencu)
                    try:
                        threading.Thread(target=_ck_clear, args=(_cks,), daemon=True, name="ck-clear").start()
                    except Exception:
                        _ck_clear(_cks)
                    log("CK_CLEAR_ON_SUCCESS_V1 sid=%s" % _cks[:30])
        except Exception as _ckce:
            log("CK_CLEAR_ON_SUCCESS_V1 skip: %s" % str(_ckce)[:90], "warn")
        try:  # EVIDENCE_LEVEL_V1: how strong the evidence is (for UI/metrics, does not change ok)
            _evl = "none"
            if o.get("verified") and _green_after_last_write(o.get("trajectory")):
                _evl = "strong"
            elif o.get("verified"):
                _evl = "medium"
            elif o.get("trajectory"):
                _evl = "weak"
            o["evidence"] = _evl
        except Exception:
            pass
        try:  # MODEL_FALLBACK_V1: fallback_from iz konteksta (direktni LLM put)
            _fbs = _model_fallback_state()
            if _fbs and _fbs.get("from"):
                o.setdefault("fallback_from", _fbs.get("from"))
        except Exception:
            pass
        try:  # MODEL_OVERRIDE_V1 + USAGE_PER_CALL_V1: model i usage uvijek u /chat odgovoru
            _rid = _llm_ctx_get("request_id")
            _mid = o.get("model") or o.get("via")
            if not _mid:
                _mov = _model_override_get()
                if _mov:
                    _mid = _mov
                    try:
                        if not _free_model_id(_mov):
                            _mrt = _models_map_target(_mov)
                            if _mrt and _mrt.get("model"):
                                _mid = _mrt["model"]
                    except Exception:
                        pass
            _mid = _mid or _model_canonical()
            o.setdefault("model", _mid)
            if not isinstance(o.get("usage"), dict):
                o["usage"] = _req_usage(_rid) if _rid else {
                    "prompt_tokens": 0, "completion_tokens": 0, "cache_hit_tokens": 0,
                    "cost_usd": 0.0, "llm_calls": 0, "models": {}}
            try:  # MODEL_SERVED_V1 (2026-11-22): odgovor NIKAD ne tvrdi pogresan model
                _ums = (o.get("usage") or {}).get("models") or {}
                _served = ""
                try:
                    _ms0 = str(o.get("model") or "").strip()
                    if _ms0 and _ms0 not in ("auto",):
                        _served = _ms0
                except Exception:
                    _served = ""
                if (not _served) and isinstance(_ums, dict) and _ums:
                    _served = sorted(_ums, key=lambda _k: -int(_ums.get(_k) or 0))[0]
                    try:
                        _rq0 = _model_override_get() or _req_model_get()
                        _short0 = str(_rq0 or "").split("/")[-1]
                        if _short0 and any(str(k).endswith(_short0) for k in _ums):
                            if _served != _short0 and any(str(k).endswith(_served) for k in _ums):
                                o["model_mixed"] = sorted(_ums)
                            _served = next(k for k in _ums if str(k).endswith(_short0))
                    except Exception:
                        pass
                if _served:
                    o["model_served"] = _served
                    _reqm = None
                    try:
                        _reqm = _model_override_get()
                    except Exception:
                        _reqm = None
                    if _reqm and not (_model_same(_reqm, _served) or _model_same(_mid, _served)):
                        o["model_requested"] = _reqm
                        o["model_fallback"] = True
                        log("MODEL_SERVED_MISMATCH_V1: requested=%s served=%s" % (str(_reqm)[:60], str(_served)[:60]), "warn")
            except Exception:
                pass
            if _is_free_model(_mid):  # FREE_MODELS_V1: cost 0 za besplatne modele
                o["usage"]["cost_usd"] = 0.0
                o["cost_usd"] = 0.0
        except Exception:
            pass
        if not o.get("ok"):
            o["verified"] = False
            if not (o.get("error") or o.get("err")):
                o["error"] = "engine_error"
        try:
            if _external_profile():
                _keep = ("ok", "say", "answer", "status", "steps", "request_id", "usage",
                         "token_usage", "cost", "cost_usd", "duration_ms", "duration_s", "elapsed_s",
                         "elapsed", "model", "model_served", "model_requested", "model_fallback",
                         "trajectory", "plan_id", "plan_path", "mode", "files", "images", "job_id",
                         "background", "sid", "stopped", "error", "err", "approval_id",
                         "approval_required", "needs_approval", "bon", "validated", "validation",
                         "reasoning", "reasoning_content", "reason_text")
                o = {_k: o.get(_k) for _k in _keep if _k in o}
        except Exception:
            pass
        return o
    except Exception:
        return out
