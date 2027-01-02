"""Extracted from gama_harness (gama_exec_tool_hooks); live harness context resolved at call time."""

# PLAN_MODE_WRITE_HARDENING_V2: obvious write tools not in PLAN_WRITE_TOOLS
# (kept local so harness_state's frozenset stays byte-identical for batch153).
_PLAN_EXTRA_WRITE_TOOLS = frozenset(("lsp_rename", "quick_file_create", "office_edit"))


def exec_tool_hooks(harness, name, args):
    """HOOKS_V1 + TOOLSET_V1 omotac oko core exec_tool.

    Redoslijed: (1) hooks_admin, (2) toolset allowlist DENY, (3) PreToolUse hook
    (moze blokirati / promijeniti args / dodati kontekst), (4) core (RISK/ACTION
    gatevi se izvrsavaju NEPROMIJENJENI — hook ne moze zaobici), (5) PostToolUse.
    """
    h = harness
    PLAN_WRITE_TOOLS = h.PLAN_WRITE_TOOLS
    _APPROVAL_FIELD = h._APPROVAL_FIELD
    _BATCH_N = h._BATCH_N
    _CUR_SID_V = h._CUR_SID_V
    _EXEC_TOOL_CORE = h._EXEC_TOOL_CORE
    _HOOKS_STATS = h._HOOKS_STATS
    _LOOP_GUARD = h._LOOP_GUARD
    _PLAN_READ_ACTIONS = h._PLAN_READ_ACTIONS
    _PUBLIC_BLOCKED_TOOLS = h._PUBLIC_BLOCKED_TOOLS
    _TIMEOUT_CLEANED = h._TIMEOUT_CLEANED
    _TIMEOUT_CLEANED_LOCK = h._TIMEOUT_CLEANED_LOCK
    _TOOL_CALL_ID_V = h._TOOL_CALL_ID_V
    _approval_has_args = h._approval_has_args
    _approval_record = h._approval_record
    _approval_strip_args = h._approval_strip_args
    _emit_change = h._emit_change
    _external_profile = h._external_profile
    _hooks_admin = h._hooks_admin
    _no_limit = h._no_limit
    _plan_mode_active = h._plan_mode_active
    _policy_ask_result = h._policy_ask_result
    _profile = h._profile
    _run_hooks = h._run_hooks
    _sa_bypass = h._sa_bypass
    _scope_write_check = h._scope_write_check
    _self_admin = h._self_admin
    _superadmin = h._superadmin
    _tool_canon = h._tool_canon
    _toolset_allowed = h._toolset_allowed
    _toolset_current = h._toolset_current
    _truncate = h._truncate
    json = h.json
    log = h.log
    os = h.os
    time = h.time
    if _external_profile() and str(name) in _PUBLIC_BLOCKED_TOOLS:
        return {"ok": False, "err": "This tool is not included in the public GAMACODE distribution."}
    if str(name) == "self_admin":  # OWNER_SELF_ADMIN_V1
        return _self_admin(args)
    try:
        _dt = {x.strip() for x in str(os.environ.get("GAMA_DISABLED_TOOLS") or "").split(",") if x.strip()}
        if str(name) in _dt:
            return {"ok": False, "disabled": True, "err": "tool '%s' is disabled (GAMA_DISABLED_TOOLS)" % name}
    except Exception:
        pass
    if str(name) == "hooks_admin":
        if not _toolset_allowed(name):
            return {"ok": False, "denied": "toolset", "err": "TOOLSET_V1: tool 'hooks_admin' is not allowed for this request"}
        a = args if isinstance(args, dict) else {}
        return _hooks_admin(a.get("action") or "list", a.get("name") or "", a)
    if not isinstance(args, dict):
        args = {}
    # FULL_PROFILE_UNLOCK_V1: skip toolset/plan/hook wrappers for the owner's full profile.
    _sid = ""
    try:
        _sid = str(_CUR_SID_V.get() or "")
    except Exception:
        _sid = ""
    if not _sid:
        # Worker threads can lose the ContextVar; fall back to current sid helper.
        try:
            _csn_f = getattr(h, "_cur_sid_now", None)
            if callable(_csn_f):
                _sid = str(_csn_f() or "")
        except Exception:
            pass
    # (2) TOOLSET_V1: allowlist per request (model does not see the schema, and execution is blocked)
    if not _toolset_allowed(name):
        try:
            _ts = sorted(list(_toolset_current() or []))
        except Exception:
            _ts = []
        log("TOOLSET_V1: blokiran %s (allowlist: %s)" % (name, ",".join(_ts[:12])))
        return {"ok": False, "denied": "toolset",
                "err": "TOOLSET_V1: tool '%s' is not allowed for this request (X-Gama-Tools/tools)."
                       "Dozvoljeno: %s." % (name, ", ".join(_ts[:20]) or "-"),
                "allowed": _ts}
    _cn = _tool_canon(name)
    # (2a) WRITE_SCOPE_V1: zadatak imenuje fajlove -> ne mijenjaj DRUGE postojece fajlove.
    _sc = _scope_write_check(_cn, args, _sid)
    if _sc:
        return _sc
    _plan_active = False
    try:
        _plan_active = bool(_plan_mode_active())
    except Exception:
        _plan_active = False
    if not _plan_active:
        # PLAN_MODE_STORED_V2: worker threads can lose the ContextVar; fall back to
        # the persisted per-sid mode only when the ContextVar is empty.
        try:
            _pmode_v = getattr(h, "_PLAN_MODE_V", None)
            _pmode_ctx = str(_pmode_v.get() or "") if _pmode_v is not None else ""
            if not _pmode_ctx:
                _psm = getattr(h, "_plan_sid_mode", None)
                if callable(_psm):
                    _plan_active = str(_psm(_sid or "") or "").strip().lower() == "plan"
        except Exception:
            pass
    if _plan_active and not (_superadmin() or _no_limit()):
        _pa = args if isinstance(args, dict) else {}
        _act_l = str(_pa.get("action") or ("list" if _cn == "schedule" else "")).strip().lower()
        _read_ok = (_cn in ("schedule", "git") and _act_l in _PLAN_READ_ACTIONS)
        if _cn == "plan_mode":  # update only touches the current session plan artifact
            _read_ok = True
        _dev_write = (_cn == "dev_run" and
                      (_act_l in ("format", "fix") or bool(_pa.get("fix"))))
        _plan_writes = set(PLAN_WRITE_TOOLS or ()) | set(_PLAN_EXTRA_WRITE_TOOLS)
        _is_plan_write = (_cn in _plan_writes) or _dev_write
        if _is_plan_write and not _read_ok:
            log("PLAN_MODE_V1: blokiran %s (plan mode)" % _cn)
            return {"ok": False, "denied": "plan_mode",
                    "err": "PLAN_MODE_V1: tool '%s' is not allowed in plan mode. Plan mode only reads/analyzes;"
                           "za izvrsenje odobri plan: POST /plan/<id>/build {sid}." % _cn,
                    "mode": "plan"}
    # (3) PreToolUse
    _pre = {}
    try:
        # APPROVAL_CTX_V1: `_appr_in`/`_confirmed` live in core exec_tool (another wrapper), not here
        _appr = (_approval_has_args(args) or bool(getattr(h, "_APPROVAL_PENDING", False))
                 or bool((args or {}).get("_appr_confirmed")))
        try:
            if _appr and isinstance(args, dict) and not args.get(_APPROVAL_FIELD):
                args = dict(args)
                args[_APPROVAL_FIELD] = True
        except Exception:
            pass
        _pre = _run_hooks("PreToolUse", {"event": "PreToolUse", "tool": _cn,
                                         "confirm_destructive": _appr,
                                         "args": args,
                                         "sid": _sid, "cwd": os.getcwd(),
                                         "profile": _profile()}, tool=_cn)
        _HOOKS_STATS["pre"] += 1
        _HOOKS_STATS["last"] = {"event": "PreToolUse", "tool": _cn, "ts": int(time.time()),
                                "blocked": bool(_pre.get("blocked"))}
    except Exception as _he:
        log("HOOKS_V1: PreToolUse greska: %s" % str(_he)[:160], "error")
        _pre = {"blocked": False, "args": None, "context": [], "reason": "", "ran": 0, "errors": []}
    if not _pre.get("blocked"):
        try:
            args = _approval_strip_args(args)
        except Exception:
            pass
    if _pre.get("blocked"):
        _HOOKS_STATS["blocked"] += 1
        log("HOOKS_V1: BLOKIRANO %s (%s)" % (_cn, str(_pre.get("reason"))[:160]))
        try:
            _emit_change("hook:block %s" % _cn, where="harness", topic="hook")
        except Exception:
            pass
        if not _sa_bypass("hook(hooks_v1)", _cn, _pre.get("reason")):
            return {"ok": False, "err": "hook", "blocked": "hook", "tool": _cn,
                    "reason": str(_pre.get("reason") or "blocked by hook")[:400],
                    "hook_errors": _pre.get("errors") or []}
    if isinstance(_pre.get("args"), dict):
        args = _pre["args"]
        log("HOOKS_V1: args promijenjeni za %s -> %s" % (_cn, _truncate(json.dumps(args, ensure_ascii=False), 160)))
    # (3b) PERMISSION_RULES_V1: glob allow/ask/deny pravila (opencode/Codex stil; poslednje pravilo pobjedjuje)
    try:
        import gama_permissions as _GPMR
        _pm = _GPMR.check(name, args, sid=_sid)
        _GPMODE = None
        try:  # PERMISSION_MODES_V1: plan/ask/acceptEdits/yolo preseti (deny se ne ublazava)
            import gama_permission_modes as _GPMODE
        except Exception:
            _GPMODE = None
        if _GPMODE is not None:
            try:
                _pm = _GPMODE.apply_mode(_GPMODE.current_mode(_sid), name, args, _pm)
            except Exception:
                pass
        try:  # PERMISSION_PROFILES_EVERYWHERE_V1: declarative profile gate for every tool call
            if _GPMODE is not None:
                _ppd = _GPMODE.apply_profile_gate(_sid, _cn, args)
                if isinstance(_ppd, dict):
                    _effp = str(_ppd.get("effect") or "")
                    _eff0 = str(_pm.get("effect") or "allow")
                    if _effp == "deny" and _eff0 != "deny":
                        _pm = dict(_pm, effect="deny", profile=_ppd,
                                   err="PROFILE_DENY: %s" % _ppd.get("reason"))
                    elif _effp == "ask" and _eff0 == "allow":
                        _pm = dict(_pm, effect="ask", profile=_ppd, reason=_ppd.get("reason"))
        except Exception:
            pass
        if _pm.get("effect") in ("ask", "deny"):
            _appr_p = False
            try:
                if _pm.get("effect") == "ask":
                    _appr_p = bool(getattr(h, "_APPROVAL_PENDING", False) or _approval_has_args(args))
            except Exception:
                _appr_p = False
            if not _appr_p:
                _pe = str(_pm.get("effect"))
                log("PERMISSION_RULES_V1: %s %s %s=%s rule=%s" % (
                    _pe, _cn, _pm.get("action"), str(_pm.get("resource"))[:80],
                    json.dumps(_pm.get("rule") or {}, ensure_ascii=False)[:120]), "warn")
                if _pe == "ask":
                    try:
                        _rule_meta = _pm.get("rule") or {}
                        if not _rule_meta and isinstance(_pm.get("profile"), dict):
                            _rule_meta = {"profile": _pm.get("profile")}
                        _rec_p = _approval_record(_cn, args, _sid, rule=json.dumps(_rule_meta, ensure_ascii=False)[:300])
                        if isinstance(_rec_p, dict) and _rec_p.get("id"):
                            return _policy_ask_result(_cn, "permission_rules", rec=_rec_p, args=args)
                    except Exception:
                        pass
                _pp_d = _pm.get("profile") if isinstance(_pm.get("profile"), dict) else None
                _err_msg = ("PERMISSION_RULES_V1 (%s): tool '%s' (action=%s, resource=%s) requires %s by rule %s" % (
                    _pe, _cn, _pm.get("action"), str(_pm.get("resource"))[:120], _pe,
                    json.dumps(_pm.get("rule") or {}, ensure_ascii=False)[:160])
                    if not _pp_d else
                    "PERMISSION_PROFILE (%s): tool '%s' requires %s by profile (%s)" % (
                        _pe, _cn, _pe, _pp_d.get("reason")))
                return {"ok": False, "denied": "permission_rules", "gated": "permission_rules", "tool": _cn,
                        "action": _pm.get("action"), "effect": _pe,
                        "resource": _pm.get("resource"), "rule": _pm.get("rule"),
                        "profile": _pp_d, "needs_confirm": (_pe == "ask"),
                        "err": _err_msg}
    except Exception:
        pass
    # (4) core (svi gatevi ostaju)
    try:
        result = _EXEC_TOOL_CORE(name, args)
    except Exception as e:
        result = {"ok": False, "err": "exec_tool error: %s" % e}
    try:  # LOOP_GUARD_DIFF_VARS_V1: define write target for content-hash loop guard
        _lg_wr = str(_cn) in ("fs_write", "write_file", "file_put", "fs_edit", "apply_patch", "multi_file_edit")
        _lg_path = str((args or {}).get("path") or (args or {}).get("file") or "") if _lg_wr else ""
    except Exception:
        _lg_wr, _lg_path = False, ""
    try:
        if (_lg_wr and isinstance(result, dict) and result.get("ok") and _lg_path and os.path.isfile(_lg_path)):
            import hashlib as _hl3
            _lg_st2 = _LOOP_GUARD.get(str(_CUR_SID_V.get() or "default"))
            if _lg_st2 is not None:
                _ds = _hl3.sha256(open(_lg_path, "rb").read()).hexdigest()[:16]
                if _ds == _lg_st2.get("write_sig"):
                    _lg_st2["write_same"] = int(_lg_st2.get("write_same") or 0) + 1
                    _n_need = int(os.environ.get("GAMA_LOOP_DIFF_N", "3") or 3)
                    if _lg_st2["write_same"] >= _n_need:
                        _lg_st2["write_same"] = 0
                        result["loop_guard"] = ("sadrzaj se %dx ne mijenja — ponasanje se NE popravlja; "
                                                "ispravi UZROK" % _n_need)
                        log("LOOP_GUARD_DIFF_CORE_V1: isti sadrzaj %dx" % _n_need)
                else:
                    _lg_st2["write_sig"] = _ds
                    _lg_st2["write_same"] = 0
    except Exception:
        pass
    try:
        if (str(os.environ.get("GAMA_LOOP_GUARD", "1")).strip().lower() not in ("0", "false", "off", "no")
                and isinstance(result, dict) and result.get("ok")
                and str(_cn or "") in ("fs_edit", "fs_write", "multi_file_edit", "apply_patch", "file_put", "write_file")):
            _lg2 = _LOOP_GUARD.get(str(_sid or "default"))
            if _lg2 is not None:
                import hashlib as _hl2
                _wpath = str((args or {}).get("path") or (args or {}).get("file") or "")
                _dsig = ""
                if _wpath and os.path.isfile(_wpath):
                    try:
                        _dsig = _hl2.sha256(open(_wpath, "rb").read()).hexdigest()[:16]
                    except OSError:
                        _dsig = ""
                if _dsig and _dsig == _lg2.get("write_sig"):
                    _lg2["write_same"] = int(_lg2.get("write_same") or 0) + 1
                    if _lg2["write_same"] >= int(os.environ.get("GAMA_LOOP_DIFF_N", "3") or 3):
                        _lg2["write_same"] = 0
                        result["loop_guard"] = ("sadrzaj fajla se N puta ne mijenja — ponasanje se NE popravlja. "
                                                "Ispravi UZROK, ne ponavljaj istu izmjenu.")
                        log("LOOP_GUARD_DIFF_V1: isti sadrzaj %dx -> nudge" % int(os.environ.get("GAMA_LOOP_DIFF_N", "3") or 3))
                else:
                    _lg2["write_sig"] = _dsig
                    _lg2["write_same"] = 0
    except Exception:
        pass
    # POST_TOOL_BATCH_V1 (2026-12-04, jaz iz Claude Code analize): osim pojedinacnog PostToolUse,
    try:
        _mut = ("fs_write", "fs_edit", "multi_file_edit", "apply_patch", "file_put", "write_file", "bash", "run")
        if str(_cn or "") in _mut:
            _bkey = str(_sid or "") + "|batch"
            _BATCH_N[_bkey] = int(_BATCH_N.get(_bkey, 0)) + 1
            if _BATCH_N[_bkey] >= int(os.environ.get("GAMA_HOOK_BATCH_N", "3") or 3):
                _BATCH_N[_bkey] = 0
                _rb = _run_hooks("PostToolBatch", {"event": "PostToolBatch", "tool": _cn, "sid": _sid,
                                                   "cwd": os.getcwd()}, tool=_cn)
                if _rb.get("context") and isinstance(result, dict):
                    result["hook_context"] = (str(result.get("hook_context") or "") + " | " +
                                              " | ".join(_rb["context"])[:1500]).strip(" |")
    except Exception:
        pass
    # (5) PostToolUse
    try:
        _cid_h = ""
        try:
            _cid_h = str(_TOOL_CALL_ID_V.get() or "")
        except Exception:
            _cid_h = ""
        _skip_post_h = False
        if _cid_h:
            with _TIMEOUT_CLEANED_LOCK:
                _skip_post_h = _cid_h in _TIMEOUT_CLEANED
        if not _skip_post_h:   # TOOL_TIMEOUT_CLEANUP_V1: timeout path already emitted PostToolUse
            _post = _run_hooks("PostToolUse", {"event": "PostToolUse", "tool": _cn, "args": args,
                                               "sid": _sid, "result": result,
                                               "cwd": os.getcwd()}, tool=_cn)
        else:
            _post = {}
        _HOOKS_STATS["post"] += 1
        if isinstance(result, dict):
            if _pre.get("context"):
                result.setdefault("hook_context", " | ".join(_pre["context"])[:2000])
            if _post.get("context"):
                _pc = " | ".join(_post["context"])[:2000]
                result["hook_context"] = (str(result.get("hook_context") or "") + " | " + _pc).strip(" |")
            if _post.get("blocked"):
                result["hook_post_blocked"] = str(_post.get("reason") or "")[:300]
            if _post.get("errors"):
                result["hook_post_errors"] = _post["errors"]
    except Exception as _he2:
        log("HOOKS_V1: PostToolUse greska: %s" % str(_he2)[:160], "error")
    if isinstance(result, dict) and _pre.get("context") and "hook_context" not in result:
        result["hook_context"] = " | ".join(_pre["context"])[:2000]
    return result


