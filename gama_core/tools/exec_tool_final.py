"""Extracted from gama_harness (gama_exec_tool_final); live harness context resolved at call time."""

from gama_core.validation.read_before_edit import _rbe_target_paths as _etf_target_paths


def exec_tool_final(harness, name, args):
    """Final wrapper: SIGIL guard -> inner hooks/toolset -> GTL receipt."""
    h = harness
    _CUR_SID_V = h._CUR_SID_V
    _GTL_WRAPPED_EXEC = h._GTL_WRAPPED_EXEC
    _MUTATING = h._MUTATING
    _ORIG_EXEC_TOOL = h._ORIG_EXEC_TOOL
    _ci_status = h._ci_status
    _ct_tool_changes = h._ct_tool_changes
    _cur_sid_any = h._cur_sid_any
    _deadline_hit = h._deadline_hit
    _debug_run = h._debug_run
    _get_cur_decision = h._get_cur_decision
    _gtl_ledger = h._gtl_ledger
    _idem_check = h._idem_check
    _idem_store = h._idem_store
    _jr_append = h._jr_append
    _read_before_edit = h._read_before_edit
    _read_hash_set = h._read_hash_set
    _read_hash_stale = h._read_hash_stale
    _schema_check = h._schema_check
    _superadmin = h._superadmin
    _tool_diff_hunks = h._tool_diff_hunks
    _tool_pty = h._tool_pty
    _tool_watch = h._tool_watch
    _view_gate = h._view_gate
    emit_event = h.emit_event
    log = h.log
    os = h.os
    threading = h.threading
    import time as _t
    _t0 = _t.time()
    try:  # READ_BEFORE_EDIT_V1
        _rbe = _read_before_edit(name, args)
        if _rbe:
            return _rbe
    except Exception:
        pass
    try:  # VIEW_GATE_V1
        _vg = _view_gate(name, args)
        if _vg:
            return _vg
    except Exception:
        pass
    _sg_ctx = None
    try:  # SIGIL_GUARD_V1 (optional, default off; fail-closed only when enabled)
        from gama_sigil_guard import authorize as _sg_authorize
        _sg_sid = ""
        try:
            _sg_sid = _cur_sid_any()
        except Exception:
            pass
        _sg_ctx = _sg_authorize(str(name), args if isinstance(args, dict) else {}, sid=_sg_sid)
        if isinstance(_sg_ctx, dict) and _sg_ctx.get("denied"):
            if _superadmin(_sg_sid):
                log("SUPERADMIN_AUDIT_V1: sigil zaobiđen za %s (%s)" % (str(name), str(_sg_ctx.get("err"))[:120]), "warn")
                _sg_ctx = None
            else:
                return {"ok": False, "blocked": "sigil", "tool": str(name),
                        "err": str(_sg_ctx.get("err") or "SIGIL gate denied")[:300]}
    except Exception as _sge:
        if str(os.environ.get("SIGIL_GUARD_ENFORCE", "0")).strip().lower() in ("1", "true", "yes", "on"):
            return {"ok": False, "blocked": "sigil", "tool": str(name),
                    "err": "SIGIL guard unavailable: %s" % str(_sge)[:200]}
        _sg_ctx = None
    # CHANGES_TOOL_V1 + CANCELLED_AFTER_DEADLINE_V1
    try:
        if str(name) == "changes":
            return _ct_tool_changes(args if isinstance(args, dict) else {})
        if str(name) == "diff_hunks":
            return _tool_diff_hunks(args if isinstance(args, dict) else {})
        if str(name) == "ci_status":
            return _ci_status(args if isinstance(args, dict) else {})
        if str(name) == "debug_run":
            return _debug_run(args if isinstance(args, dict) else {})
        if str(name) == "pty":
            return _tool_pty(args if isinstance(args, dict) else {})
        if str(name) == "watch":
            return _tool_watch(args if isinstance(args, dict) else {})
        if str(name) in _MUTATING and _deadline_hit(str(_CUR_SID_V.get() or "")):
            return {"ok": False, "blocked": "deadline", "tool": str(name),
                    "err": "Deadline exceeded; mutating changes are blocked."}
    except Exception:
        pass
    try:
        # LIVE_SHADOW_V1: observe only, fail-open; the real call runs exactly once.
        _ls_shadow = None
        try:
            if str(os.environ.get("GAMA_LIVE_SHADOW", "0")).strip().lower() in ("1", "true", "yes", "on"):
                _ls_tools = {x.strip() for x in str(os.environ.get("GAMA_LIVE_SHADOW_TOOLS", "")).split(",") if x.strip()}
                if not _ls_tools or str(name) in _ls_tools:
                    from gama_live_shadow import shadow_exec as _ls_shadow
        except Exception:
            _ls_shadow = None
        try:
            # SCHEMA_UNDEF_FIX_V1: here the local variable is `name`, not `_name`
            _sc = _schema_check(str(name), args)
            if _sc:
                log("SCHEMA_ARGS_V1: %s -> %s" % (str(name)[:30], str(_sc.get("err"))[:100]), "warn")
                return _sc
        except Exception as _sce:
            log("SCHEMA_ARGS_V1 skip: %s" % str(_sce)[:90], "warn")
        try:  # STALE_READ_GUARD_V1: ne pregazi tudju izmjenu
            if str(name) in ("fs_write", "write_file", "file_put", "fs_edit",
                             "multi_file_edit", "apply_patch"):
                _sa = args if isinstance(args, dict) else {}
                _sps = _etf_target_paths(str(name), _sa, os, h)
                for _sp0 in _sps:
                    if (_sp0 and os.path.isfile(_sp0) and not _sa.get("force")
                            and _read_hash_stale(_CUR_SID_V.get() or "", _sp0)):
                        # do not overwrite someone else's change; force=true is an explicit override.
                        log("STALE_READ_V1: %s je promijenjen poslije citanja" % os.path.basename(_sp0), "warn")
                        return {"ok": False, "gate": "stale_read", "tool": str(name),
                                "err": "File `%s` changed after you read it. Read it again"
                                       "(fs_read) pa upisi, ili posalji force=true." % os.path.basename(_sp0)}
        except Exception as _srg:
            log("STALE_READ_V1 skip: %s" % str(_srg)[:90], "warn")
        _idem_hit = _idem_check(_CUR_SID_V.get() or "", name, args)
        if _idem_hit is not None:
            r = _idem_hit
        else:
            if _ls_shadow is not None:
                r = _ls_shadow(name, args if isinstance(args, dict) else {},
                               lambda: _GTL_WRAPPED_EXEC(name, args))
            else:
                r = _GTL_WRAPPED_EXEC(name, args)
            _idem_store(_CUR_SID_V.get() or "", name, args, r)
            try:  # STALE_READ_HASH_V1
                if (name in ("fs_read", "fs_write", "write_file", "file_put", "fs_edit",
                             "multi_file_edit", "apply_patch")
                        and isinstance(r, dict) and r.get("ok")):
                    _ha = args if isinstance(args, dict) else {}
                    for _hp0 in _etf_target_paths(str(name), _ha, os, h):
                        if _hp0 and os.path.isfile(_hp0):
                            _read_hash_set(_CUR_SID_V.get() or "", _hp0)
            except Exception:
                pass
        try:
            _jr_append(_CUR_SID_V.get(), name, bool(isinstance(r, dict) and r.get("ok")), args,
                       (r.get("out") or r.get("say") or r.get("err") or "") if isinstance(r, dict) else "")
        except Exception:
            pass
    except Exception as _e:
        r = {"ok": False, "err": "exec_exception:%s" % str(_e)[:200], "tool": name}
    try:
        if isinstance(r, dict) and "_gtl_receipt" not in r:
            _status = "ok" if r.get("ok") else ("blocked" if r.get("blocked") else
                      ("denied" if r.get("denied") else "error"))
            _extra_gtl = {"reason": str(r.get("reason") or r.get("denied") or "")[:120]}
            try:
                _d0_cur = _get_cur_decision()  # GATE3_THREAD_V1: SID/last fallback u worker threadu
                if isinstance(_d0_cur, dict):
                    import gama_decision_l0 as _D0_ev
                    _ev_rec = _D0_ev.verify_evidence(_d0_cur, str(name), r)
                    _extra_gtl["decision_id"] = _d0_cur.get("decision_id") or ""
                    _extra_gtl["decision_hash"] = _d0_cur.get("decision_hash") or ""
                    _extra_gtl["evidence_receipt_hash"] = _ev_rec.get("receipt_hash") or ""
                    _extra_gtl["evidence_verified"] = bool(_ev_rec.get("verified"))
                    if _ev_rec.get("verified") is False and isinstance(r, dict) and r.get("ok"):
                        _why = ",".join(_ev_rec.get("reasons") or []) or "evidence_not_verified"
                        r["ok"] = False
                        r["verified"] = False
                        r["blocked"] = "bh_decision_gate3"
                        r["reason"] = "Gate3: " + _why
                        _status = "blocked"
                        _extra_gtl["reason"] = str(r["reason"])[:120]
                        log("GATE3_ENFORCE_V1: %s oboren (%s)" % (str(name), _why))
            except Exception:
                pass
            try:
                if str(name) in ("fs_edit", "fs_write", "multi_file_edit", "apply_patch", "file_put"):
                    _ap = str((args or {}).get("path") or (args or {}).get("file") or "")
                    if _ap and os.path.isfile(_ap):
                        import hashlib as _hl5
                        _extra_gtl["artifact"] = {"path": _ap, "bytes": os.path.getsize(_ap),
                                                  "sha256": _hl5.sha256(open(_ap, "rb").read()).hexdigest()[:32]}
            except Exception:
                pass
            _rec = _gtl_ledger().record(name, args, r, ok=bool(r.get("ok")), status=_status,
                                        elapsed_ms=(_t.time() - _t0) * 1000.0,
                                        extra=_extra_gtl)
            if _gtl_ledger().require_signature and not ((_rec or {}).get("signature") or {}).get("sig"):
                r = dict(r); r["ok"] = False; r["gtl_error"] = "signing_required"
            if _rec:
                r = dict(r) if not isinstance(r, dict) else r
                r["_gtl_receipt"] = _gtl_ledger().compact(_rec)
    except Exception as _ge:
        log("GTL_RECEIPT_V1 attach greska: %s" % str(_ge)[:160], "error")
    # CLAIM_VERIFY_IN_GTL_V1 (2026-12-05, GAP analiza: "gate-ovi nemaju vrata" — 12 modula,
    try:
        if (isinstance(r, dict) and str(os.environ.get("GAMA_CLAIM_VERIFY_LIVE", "1")).strip().lower()
                not in ("0", "false", "off", "no")
                and str(name) in ("fs_edit", "fs_write", "multi_file_edit", "apply_patch", "run", "shell", "bash", "test_run")):
            try:
                import gama_claim_verify as _GCV
                _cvr = _GCV.verify_claim(
                    [{"tool": str(name), "args": args or {}, "ok": bool(r.get("ok")),
                      "result": r}], ok=bool(r.get("ok")))
                r["_claim"] = {"verified": _cvr.get("verified"), "reason": str(_cvr.get("reason") or "")[:120]}
                log("CLAIM_VERIFY_LIVE: %s -> %s" % (str(name), "verified" if _cvr.get("verified") else "no"))
            except Exception:
                pass
    except Exception:
        pass
    # SIGIL_GUARD_V1 record after a successful effect
    try:
        if _sg_ctx and isinstance(r, dict) and r.get("ok"):
            from gama_sigil_guard import record as _sg_record
            _sg = _sg_record(_sg_ctx, {"ok": True, "result": r.get("result"),
                                       "tool": str(name)}, ok=True)
            if isinstance(_sg, dict):
                _rc = _sg.get("receipt") or {}
                r["_sigil"] = {"receipt_id": _rc.get("receipt_id"),
                               "receipt_hash": _sg.get("receipt_hash") or _rc.get("receipt_hash"),
                               "verified": _sg.get("verified"),
                               "error": _sg.get("error")}
    except Exception as _sgr:
        try:
            r["_sigil_error"] = str(_sgr)[:160]
        except Exception:
            pass
    try:
        if (str(name) in ("fs_write", "fs_edit", "edit", "write", "apply_patch")
                and isinstance(r, dict) and r.get("ok")
                and os.environ.get("GAMA_POSTEDIT_DIAG", "1") != "0"):
            _fp = str((args or {}).get("path") or (args or {}).get("filePath") or (args or {}).get("file") or "")
            if _fp.lower().endswith((".py", ".ts", ".tsx", ".js", ".jsx")):
                # POSTEDIT_ASYNC_V1: diag ne blokira izmjenu (hladan pyright ~20s);
                _dmode = str(os.environ.get("GAMA_POSTEDIT_DIAG_SYNC", "0")).strip().lower()  # LSP_SPEED_V1: default off (auto = +5s)
                try:
                    _fsz = os.path.getsize(_fp) if os.path.isfile(_fp) else 0
                except Exception:
                    _fsz = 0
                _sync = (_dmode in ("1", "true", "on", "yes")) or (_dmode == "auto" and 0 < _fsz <= 120000)
                if _sync:
                    try:
                        _dto = int(os.environ.get("GAMA_POSTEDIT_DIAG_TMO") or (2 if _dmode == "auto" else 20))
                        _dg = _ORIG_EXEC_TOOL("lsp_diagnostics", {"file": _fp, "timeout": _dto})
                    except Exception:
                        _dg = None
                    if isinstance(_dg, dict) and _dg.get("ok"):
                        _cnt = int(_dg.get("count") or 0)
                        r["diag"] = {"count": _cnt, "errors": _dg.get("errors"), "warnings": _dg.get("warnings"),
                                     "items": (_dg.get("items") or [])[:5]}
                        if _cnt:
                            r["hint"] = "LSP: %d problema poslije izmjene (%s)" % (_cnt, _fp)
                else:
                    _sid_d = str(_CUR_SID_V.get() or "")
                    def _diag_bg(_f=_fp, _s=_sid_d):
                        try:
                            _d2 = _ORIG_EXEC_TOOL("lsp_diagnostics", {"file": _f, "timeout": 40})
                            if isinstance(_d2, dict) and _d2.get("ok"):
                                emit_event({"type": "diag", "sid": _s, "file": _f,
                                            "count": int(_d2.get("count") or 0),
                                            "errors": _d2.get("errors"), "warnings": _d2.get("warnings"),
                                            "items": (_d2.get("items") or [])[:5]})
                        except Exception:
                            pass
                    threading.Thread(target=_diag_bg, daemon=True, name="diag-bg").start()
    except Exception:
        pass
    return r


