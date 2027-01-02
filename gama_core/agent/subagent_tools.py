"""Extracted from gama_harness (gama_subagent_tools); live harness context resolved at call time."""
import threading as _cthreading

_BG_QUEUE = {}
_BG_QUEUE_LOCK = _cthreading.RLock()
_BG_QSEQ = [0]

_JOB_SPEC_FIELDS = (
    "task", "description", "max_steps", "tools_allow", "tools_deny",
    "sandbox", "isolation", "kind", "agent", "model", "auto_merge",
    "keep", "repo", "persistent",
)


def _bg_spec_safe(v, _depth=0):
    """Return a JSON-serializable, secret-free value for persisted job specs."""
    if v is None or isinstance(v, (bool, int, float)):
        return v
    if isinstance(v, str):
        return v[:8000]
    if _depth >= 4:
        return None
    if isinstance(v, (list, tuple)):
        try:
            return [_bg_spec_safe(x, _depth + 1) for x in list(v)[:200]]
        except Exception:
            return []
    if isinstance(v, dict):
        try:
            return {str(k)[:100]: _bg_spec_safe(x, _depth + 1)
                    for k, x in list(v.items())[:100]}
        except Exception:
            return {}
    return None


def _next_queue_seq(min_seq=0):
    with _BG_QUEUE_LOCK:
        try:
            _floor = int(min_seq or 0)
        except Exception:
            _floor = 0
        _BG_QSEQ[0] = max(_BG_QSEQ[0], _floor) + 1
        return _BG_QSEQ[0]


def _cancel_token_sid(sid, reason="cancelled"):
    try:
        from gama_core.agent.cancel_token import cancel_sid as _cs
        _cs(sid, reason)
    except Exception:
        pass


_QS_SECRET_PARTS = ("tok", "secret", "passw", "credential", "api_key", "apikey",
                    "authorization", "cookie")
_QS_MAX_STR = 500
_QS_STR_LIMITS = {
    "task": 20000, "description": 160, "desc": 160, "sandbox": 100, "isolation": 100,
    "kind": 100, "agent": 100, "model_arg": 200, "repo": 1000, "parent_sid": 200,
    "parent_spec": 2000, "tools_allow": 200, "tools_deny": 200,
}


def _qs_is_secret_key(key):
    _kl = str(key or "").lower()
    return any(_p in _kl for _p in _QS_SECRET_PARTS)


def _qs_json_safe(val, key=None, depth=0):
    """Convert arbitrary input to JSON-safe primitives/lists/dicts; drop secret-ish keys."""
    if depth > 5:
        return None
    if val is None or isinstance(val, bool):
        return val
    if isinstance(val, (int, float)):
        try:
            if isinstance(val, float) and (val != val or val in (float("inf"), float("-inf"))):
                return None
        except Exception:
            return None
        return val
    if isinstance(val, str):
        _lim = _QS_STR_LIMITS.get(str(key or ""), _QS_MAX_STR)
        return val.strip()[:_lim]
    if isinstance(val, (list, tuple)):
        _out = []
        for _it in val[:200]:
            _sv = _qs_json_safe(_it, key=key if key in ("tools_allow", "tools_deny") else None,
                                depth=depth + 1)
            if _sv is not None:
                _out.append(_sv)
        return _out
    if isinstance(val, dict):
        _out = {}
        for _k, _v in list(val.items())[:100]:
            if _qs_is_secret_key(_k):
                continue
            _sk = str(_k)[:80]
            _sv = _qs_json_safe(_v, key=_sk, depth=depth + 1)
            if _sv is None and _v is not None:
                continue
            _out[_sk] = _sv
        return _out
    try:
        return str(val).strip()[:_QS_STR_LIMITS.get(str(key or ""), _QS_MAX_STR)]
    except Exception:
        return None


def _qs_tools_safe(val):
    """Normalize tools_allow/tools_deny into a list of tool names without silent truncation."""
    if val is None:
        return None
    if isinstance(val, str):
        items = [x.strip() for x in val.split(",") if x.strip()]
    elif isinstance(val, (list, tuple)):
        items = []
        for x in val:
            if isinstance(x, str):
                if x.strip():
                    items.append(x.strip())
            elif x is not None:
                sv = _qs_json_safe(x, key=None, depth=1)
                if isinstance(sv, dict) or sv is not None:
                    items.append(sv)
    else:
        raise ValueError("tools list must be string or list")
    if len(items) > 2000 or sum(len(str(x)) for x in items) > 100000:
        raise ValueError("tools list too large to persist safely")
    return items


def _make_queue_spec(payload, queued_ts, missing=None):
    """Sanitized, JSON-safe relaunch spec for a queued bg subagent (never includes tokens/secrets)."""
    _raw = {
        "task": payload.get("task"),
        "description": payload.get("desc"),
        "max_steps": payload.get("max_steps"),
        "tools_allow": payload.get("tools_allow"),
        "tools_deny": payload.get("tools_deny"),
        "sandbox": payload.get("sandbox"),
        "isolation": payload.get("isolation"),
        "kind": payload.get("kind"),
        "agent": payload.get("agent"),
        "model_arg": payload.get("model_arg"),
        "auto_merge": bool(payload.get("auto_merge")),
        "keep": bool(payload.get("keep")),
        "repo": payload.get("repo"),
        "persistent": bool(payload.get("persistent")),
        "parent_sid": payload.get("parent_sid"),
        "queued_ts": queued_ts,
        "ts": queued_ts,
        "parent_depth": payload.get("parent_depth"),
    }
    _ps = payload.get("parent_spec")
    if _ps is not None and _ps is not missing and isinstance(_ps, (dict, list, str, int, float, bool)):
        _raw["parent_spec"] = _ps
    _spec = _qs_json_safe(_raw, key=None)
    if not isinstance(_spec, dict):
        _spec = {}
    for _req in ("task", "description", "max_steps", "sandbox", "isolation", "kind", "agent",
                 "auto_merge", "keep", "persistent", "parent_sid", "queued_ts"):
        if _req not in _spec:
            _spec[_req] = _raw.get(_req)
    _spec["tools_allow"] = _qs_tools_safe(_raw.get("tools_allow"))
    _spec["tools_deny"] = _qs_tools_safe(_raw.get("tools_deny"))
    _spec["model_arg"] = _raw.get("model_arg") if isinstance(_raw.get("model_arg"), (str, type(None))) else _qs_json_safe(_raw.get("model_arg"), key="model_arg")
    _spec["repo"] = _raw.get("repo") if isinstance(_raw.get("repo"), (str, type(None))) else _qs_json_safe(_raw.get("repo"), key="repo")
    _spec["auto_merge"] = bool(_raw.get("auto_merge"))
    _spec["keep"] = bool(_raw.get("keep"))
    _spec["persistent"] = bool(_raw.get("persistent"))
    # final safety pass: never allow key names containing tok/secret/etc.
    return {k: v for k, v in _spec.items() if not _qs_is_secret_key(k)}


def _launch_bg_payload(harness, pl):
    h = harness
    _BG_SUBS = h._BG_SUBS
    _BG_SUBS_LOCK = h._BG_SUBS_LOCK
    _CUR_SID_V = h._CUR_SID_V
    _CUR_TOKEN_V = h._CUR_TOKEN_V
    _CUR_USER_V = h._CUR_USER_V
    _PLAN_MODE_V = h._PLAN_MODE_V
    _PROFILE_V = h._PROFILE_V
    _TOOLSPEC_TLS = h._TOOLSPEC_TLS
    _bg_subs_notify = h._bg_subs_notify
    _bg_subs_save = h._bg_subs_save
    _model_override_set = h._model_override_set
    _plan_mode_set = h._plan_mode_set
    _profile = h._profile
    _push_notify_async = h._push_notify_async
    _set_cur_sid = h._set_cur_sid
    _set_profile = h._set_profile
    _threading = h._threading
    emit_event = h.emit_event
    log = h.log
    time = h.time
    tool_subagent = h.tool_subagent
    _jid = pl.get("id")

    def _run_inner():
        _t0 = time.time()
        try:
            try:  # SUBAGENT_BG_CTX_V1
                _CUR_SID_V.set(pl.get("parent_sid") or "")
                _CUR_TOKEN_V.set(pl.get("parent_tok") or "")
                _set_cur_sid(pl.get("parent_sid") or "")
                _set_profile(pl.get("prof") or _profile() or "external")
                _CUR_USER_V.set(pl.get("user") or "")
                if pl.get("model_override"):
                    _model_override_set(pl.get("model_override"))
                if pl.get("plan_mode"):
                    _plan_mode_set(pl.get("plan_mode"))
                try:
                    if pl.get("has_pspec_live"):
                        _TOOLSPEC_TLS.raw = pl.get("pspec_live")
                except Exception:
                    pass
            except Exception:
                pass
            try:
                log("SUBAGENT_BG: start %s" % _jid)
            except Exception:
                pass
            with _BG_SUBS_LOCK:
                _pre_cancelled = bool((_BG_SUBS.get(_jid) or {}).get("status") == "cancelled")
            if _pre_cancelled:
                _r = {"ok": False, "cancelled": True, "err": "cancelled"}
            else:
                try:
                    _r = tool_subagent(pl.get("task") or "", max_steps=pl.get("max_steps"),
                                       tools_allow=pl.get("tools_allow"), tools_deny=pl.get("tools_deny"),
                                       sandbox=pl.get("sandbox") or "auto",
                                       isolation=pl.get("isolation") or "none",
                                       kind=pl.get("kind") or "", agent=pl.get("agent") or "",
                                       model=pl.get("model_arg"),
                                       auto_merge=bool(pl.get("auto_merge")),
                                       keep=bool(pl.get("keep")), repo=pl.get("repo"),
                                       _parent_spec=pl.get("parent_spec"),
                                       _parent_depth=pl.get("parent_depth") or 0,
                                       description=pl.get("desc") or "", _bg_id=_jid)
                except Exception as _e:
                    _r = {"ok": False, "err": str(_e)[:200]}
            if not isinstance(_r, dict):
                _r = {"ok": False, "err": str(_r)[:200]}
            try:
                log("SUBAGENT_BG: done %s ok=%s" % (_jid, bool(_r.get("ok"))))
            except Exception:
                pass
            with _BG_SUBS_LOCK:
                if _jid in _BG_SUBS:
                    if _BG_SUBS[_jid].get("status") == "cancelled" or _r.get("cancelled"):
                        _BG_SUBS[_jid].update({"status": "cancelled", "ok": False, "cancelled": True,
                                               "say": str(_r.get("say") or "")[:4000],
                                               "steps": _r.get("steps"), "ms": int((time.time() - _t0) * 1000),
                                               "err": "cancelled"})
                    else:
                        _BG_SUBS[_jid].update({"status": "done", "ok": bool(_r.get("ok")),
                                               "say": str(_r.get("say") or "")[:4000],
                                               "steps": _r.get("steps"), "ms": int((time.time() - _t0) * 1000),
                                               "err": str(_r.get("err") or "")[:300],
                                               "usage": _r.get("usage"), "model": _r.get("model"),
                                               "learnings": _r.get("learnings"),
                                               "tools_restricted": _r.get("tools_restricted"),
                                               "sub_sid": _r.get("sub_sid"), "engine": _r.get("engine")})
            try:
                _bg_subs_save()
            except Exception:
                pass
            try:
                with _BG_SUBS_LOCK:
                    _bg_rec = dict(_BG_SUBS.get(_jid) or {})
                _bg_subs_notify(_bg_rec.get("parent_sid") or _r.get("parent_sid"), _jid, _bg_rec or _r)
            except Exception:
                pass
            try:
                emit_event({"type": "subagent_done", "sid": str(_r.get("parent_sid") or ""),
                            "id": _jid, "sub_sid": _r.get("sub_sid") or "",
                            "ok": bool(_r.get("ok")), "say": str(_r.get("say") or "")[:500]})
            except Exception:
                pass
            try:  # WEBPUSH_SUBAGENT_DONE_V1
                _push_notify_async("GAMACODE — subagent finished", str((_r or {}).get("say") or "")[:140],
                                   tag="sub-" + str(_jid),
                                   url="/ui?sid=" + str((_r or {}).get("parent_sid") or ""))
            except Exception:
                pass
        finally:
            try:
                _drain_bg_queue(h)
            except Exception:
                pass

    def _run():
        _tok_bg = None
        try:
            import gama_permission_profiles as _PPm
            if isinstance(pl.get("child_prof"), dict):
                _tok_bg = _PPm.set_active_profile(pl.get("child_prof"))
        except Exception:
            _tok_bg = None
        try:
            return _run_inner()
        finally:
            try:
                if _tok_bg is not None:
                    import gama_permission_profiles as _PPm2
                    _PPm2.reset_active_profile(_tok_bg)
            except Exception:
                pass

    _threading.Thread(target=_run, daemon=True, name="subagent-bg").start()
    return True


def _drain_bg_queue(harness):
    h = harness
    _BG_SUBS = h._BG_SUBS
    _BG_SUBS_LOCK = h._BG_SUBS_LOCK
    _SUBAGENT_BG_MAX = h._SUBAGENT_BG_MAX
    _bg_subs_save = h._bg_subs_save
    log = h.log
    time = h.time
    try:
        while True:
            _payload_q = None
            _pick = None
            with _BG_SUBS_LOCK:
                with _BG_QUEUE_LOCK:
                    for _qk in list(_BG_QUEUE.keys()):
                        _qv = _BG_SUBS.get(_qk)
                        if not isinstance(_qv, dict) or str(_qv.get("status")) in ("cancelled", "done", "failed", "interrupted"):
                            _BG_QUEUE.pop(_qk, None)
                _rn = sum(1 for _v in _BG_SUBS.values()
                          if isinstance(_v, dict) and str(_v.get("status")) == "running")
                if _rn >= _SUBAGENT_BG_MAX:
                    break
                _cands = []
                with _BG_QUEUE_LOCK:
                    for _qk, _qv in list(_BG_SUBS.items()):
                        if not isinstance(_qv, dict) or str(_qv.get("status")) != "queued":
                            continue
                        if _qk not in _BG_QUEUE:
                            continue
                        try:
                            _sq = float(_qv.get("queue_seq") or 0)
                        except Exception:
                            _sq = 0.0
                        try:
                            _ts = float(_qv.get("ts") or 0)
                        except Exception:
                            _ts = 0.0
                        _cands.append((_sq, _ts, _qk))
                    if not _cands:
                        break
                    _cands.sort()
                    _pick = _cands[0][2]
                    _payload_q = _BG_QUEUE.pop(_pick, None)
                if not isinstance(_payload_q, dict):
                    break
                _rec = _BG_SUBS.get(_pick)
                if not isinstance(_rec, dict) or str(_rec.get("status")) != "queued":
                    continue
                _rec.update({"status": "running", "started_ts": time.time()})
                try:
                    _rec.pop("queue_spec", None)
                    _rec.pop("resumable", None)
                except Exception:
                    pass
            try:
                _launch_bg_payload(h, _payload_q)
            except Exception as _le:
                try:
                    log("SUBAGENT_BG: drain launch fail %s" % str(_le)[:120])
                except Exception:
                    pass
                _lid = str(_payload_q.get("id") or "")
                try:
                    with _BG_SUBS_LOCK:
                        if _lid in _BG_SUBS and _BG_SUBS[_lid].get("status") == "running":
                            _BG_SUBS[_lid].update({"status": "done", "ok": False, "err": "launch failed"})
                except Exception:
                    pass
                try:
                    _bg_subs_save()
                except Exception:
                    pass
                continue
            try:
                _bg_subs_save()
            except Exception:
                pass
    except Exception:
        pass


def _resume_payload(harness, jid, spec, rec, target_sid, cur_tok):
    h = harness
    _CUR_USER_V = h._CUR_USER_V
    _MISSING = h._MISSING
    _PLAN_MODE_V = h._PLAN_MODE_V
    _PROFILE_V = h._PROFILE_V
    _SUBAGENT_MAX_STEPS = h._SUBAGENT_MAX_STEPS
    _SUB_DEPTH = h._SUB_DEPTH
    _TOOLSPEC_TLS = h._TOOLSPEC_TLS
    _model_override_get = h._model_override_get
    _profile = h._profile
    try:
        _prof = getattr(_PROFILE_V, "val", None) or _profile()
        _user = str(_CUR_USER_V.get() or "")
        _model_override = _model_override_get()
        _plan_mode = str(_PLAN_MODE_V.get() or "")
        _pspec_live = getattr(_TOOLSPEC_TLS, "raw", _MISSING)
    except Exception:
        _prof, _user, _model_override, _plan_mode, _pspec_live = None, "", None, "", _MISSING
    _active_prof = None
    try:
        import gama_permission_profiles as _PPm
        _active_prof = _PPm.get_active_profile()
    except Exception:
        _active_prof = None
    _child_prof = _active_prof
    try:
        import gama_permission_modes as _PMm
        _child_prof = _PMm.child_profile_for_sid(target_sid, parent_profile=_active_prof, kind="subagent")
    except Exception:
        _child_prof = _active_prof
    _parent_spec = spec.get("parent_spec")
    if _parent_spec is None:
        _parent_spec = _pspec_live if _pspec_live is not _MISSING else _MISSING
    else:
        _parent_spec = _qs_json_safe(_parent_spec, key="parent_spec")
    try:
        _pdep = spec.get("parent_depth")
        _parent_depth = int(_pdep) if _pdep is not None else int(getattr(_SUB_DEPTH, "d", 0) or 0)
    except Exception:
        _parent_depth = 0
    try:
        _max_steps = max(1, min(int(_SUBAGENT_MAX_STEPS),
                                int(spec.get("max_steps") or _SUBAGENT_MAX_STEPS)))
    except Exception:
        _max_steps = 1
    _ta = spec.get("tools_allow")
    _td = spec.get("tools_deny")
    _model_arg = spec.get("model_arg")
    _repo = spec.get("repo")
    return {
        "id": jid,
        "task": str(spec.get("task") or ""),
        "desc": str(spec.get("description") or rec.get("description") or "")[:160],
        "max_steps": _max_steps,
        "tools_allow": _qs_tools_safe(_ta),
        "tools_deny": _qs_tools_safe(_td),
        "sandbox": str(spec.get("sandbox") or "auto")[:80],
        "isolation": str(spec.get("isolation") or "none")[:80],
        "kind": str(spec.get("kind") or "")[:100],
        "agent": str(spec.get("agent") or "")[:100],
        "model_arg": _model_arg if isinstance(_model_arg, (str, type(None))) else _qs_json_safe(_model_arg, key="model_arg"),
        "auto_merge": bool(spec.get("auto_merge")),
        "keep": bool(spec.get("keep")),
        "repo": _repo if isinstance(_repo, (str, type(None))) else _qs_json_safe(_repo, key="repo"),
        "parent_sid": target_sid,
        "parent_tok": cur_tok,
        "prof": _prof,
        "user": _user,
        "model_override": _model_override,
        "plan_mode": _plan_mode,
        "pspec_live": _pspec_live,
        "has_pspec_live": bool(_pspec_live is not _MISSING),
        "parent_spec": _parent_spec,
        "parent_depth": _parent_depth,
        "child_prof": _child_prof,
        "persistent": bool(spec.get("persistent")),
    }


def resume_queued_bg(harness, sid=None, token=None, limit=None, max_jobs=None, parent_sid=None):
    """Resume durable queued background subagents in the current context (same ids, fail-open)."""
    h = harness

    def _ret(ok, resumed, skipped, total, err=None):
        out = {"ok": bool(ok), "resumed": list(resumed), "skipped": list(skipped),
               "total_queued": int(total)}
        if err:
            out["err"] = str(err)[:200]
        return out

    try:
        if h is None:
            return _ret(False, [], [], 0, "no active session token/context")
        try:
            _ensure = getattr(h, "_bg_subs_ensure_loaded", None)
            if callable(_ensure):
                _ensure()
        except Exception:
            pass
        _BG_SUBS = getattr(h, "_BG_SUBS", None)
        if not isinstance(_BG_SUBS, dict):
            return _ret(False, [], [], 0, "no background subagent store")
        _lock = getattr(h, "_BG_SUBS_LOCK", None)
        if _lock is None:
            _lock = _cthreading.RLock()

        _cur_sid = ""
        _cur_tok = ""
        if sid is not None:
            _cur_sid = str(sid or "").strip()
        else:
            try:
                _sv0 = getattr(h, "_CUR_SID_V", None)
                if _sv0 is not None:
                    _cur_sid = str(_sv0.get() or "").strip()
            except Exception:
                _cur_sid = ""
        if token is not None:
            _cur_tok = str(token or "").strip()
        else:
            try:
                _tv0 = getattr(h, "_CUR_TOKEN_V", None)
                if _tv0 is not None:
                    _cur_tok = str(_tv0.get() or "").strip()
            except Exception:
                _cur_tok = ""

        with _lock:
            _snapshot = []
            for _k, _v in list(_BG_SUBS.items()):
                if isinstance(_v, dict) and str(_v.get("status") or "") == "queued":
                    _snapshot.append((str(_k), dict(_v)))
        _cands = []
        for _k, _v in _snapshot:
            _spec = _v.get("queue_spec")
            if not isinstance(_spec, dict) or not _spec:
                # legacy records without durable spec are ignored (not resumable)
                continue
            _cands.append((_k, _v, _spec))
        _total = len(_cands)
        _cands.sort(key=lambda it: (
            float(it[1].get("queue_seq") or 0),
            float(it[1].get("ts") or it[1].get("queued_ts") or 0),
            it[0]))

        if not _cur_tok:
            _sk = [{"id": k, "reason": "no_token"} for k, _v, _s in _cands]
            return _ret(False, [], _sk, _total, "no active session token/context")
        if not _cur_sid:
            _sk = [{"id": k, "reason": "no_sid"} for k, _v, _s in _cands]
            return _ret(False, [], _sk, _total, "no active session token/context")

        if limit is not None:
            _max_n = limit
        elif max_jobs is not None:
            _max_n = max_jobs
        else:
            try:
                _os = getattr(h, "os", None)
                if _os is not None and hasattr(_os, "environ"):
                    _max_n = int(_os.environ.get("GAMA_BG_QUEUE_RESUME_MAX", "8") or "8")
                else:
                    import os as _os_mod
                    _max_n = int(_os_mod.environ.get("GAMA_BG_QUEUE_RESUME_MAX", "8") or "8")
            except Exception:
                _max_n = 8
        try:
            _max_n = max(0, int(_max_n))
        except Exception:
            _max_n = 8

        _resumed = []
        _skipped = []
        _launched = 0
        for _old_id, _rec, _spec in _cands:
            _task = str(_spec.get("task") or "")
            if not _task.strip():
                _skipped.append({"id": _old_id, "reason": "missing_task"})
                continue
            _rec_ps = str(_rec.get("parent_sid") or _spec.get("parent_sid") or "")
            if _rec_ps != _cur_sid:
                _skipped.append({"id": _old_id, "reason": "parent_mismatch"})
                continue
            _target_sid = _cur_sid
            if _launched >= _max_n:
                _skipped.append({"id": _old_id, "reason": "limit"})
                continue
            try:
                _payload = _resume_payload(h, _old_id, _spec, _rec, _target_sid, _cur_tok)
            except Exception as _pe:
                _skipped.append({"id": _old_id, "reason": "error"})
                continue
            try:
                _max_bg = int(getattr(h, "_SUBAGENT_BG_MAX", 1) or 1)
            except Exception:
                _max_bg = 1
            if _max_bg < 1:
                _max_bg = 1
            with _lock:
                _cur_rec = _BG_SUBS.get(_old_id)
                if not isinstance(_cur_rec, dict):
                    _skipped.append({"id": _old_id, "reason": "missing"})
                    continue
                if str(_cur_rec.get("status") or "") != "queued":
                    _skipped.append({"id": _old_id, "reason": "not_queued"})
                    continue
                _run_n = sum(1 for _vv in _BG_SUBS.values()
                             if isinstance(_vv, dict) and str(_vv.get("status") or "") == "running")
                if _run_n >= _max_bg:
                    with _BG_QUEUE_LOCK:
                        _BG_QUEUE[_old_id] = _payload
                    _skipped.append({"id": _old_id, "reason": "max_running"})
                    continue
                _cur_rec.update({"status": "running", "started_ts": __import__("time").time(),
                                 "ok": None, "err": ""})
                for _popk in ("queue_spec", "resumable", "recovered_after_restart", "job_spec"):
                    try:
                        _cur_rec.pop(_popk, None)
                    except Exception:
                        pass
            with _BG_QUEUE_LOCK:
                _BG_QUEUE.pop(_old_id, None)
            try:
                _launch_bg_payload(h, _payload)
            except Exception as _le:
                with _lock:
                    _cr = _BG_SUBS.get(_old_id)
                    if isinstance(_cr, dict):
                        _cr.update({"status": "queued", "ok": None, "err": ""})
                        _cr["queue_spec"] = _spec
                        _cr["resumable"] = True
                _skipped.append({"id": _old_id, "reason": "launch_failed"})
                continue
            _launched += 1
            _resumed.append(_old_id)

        try:
            _save = getattr(h, "_bg_subs_save", None)
            if callable(_save):
                _save()
        except Exception:
            pass
        _ok = bool(_resumed) or _total == 0
        return _ret(_ok, _resumed, _skipped, _total)
    except Exception as _e:
        return _ret(False, [], [], 0, "resume_queued_bg: %s" % str(_e)[:200])

def tool_subagent_bg(harness, args):
    """SUBAGENT_BG_V1: start sub-agent in background, return id immediately (queue when over limit)."""
    h = harness
    _BG_SUBS = h._BG_SUBS
    _BG_SUBS_LOCK = h._BG_SUBS_LOCK
    _CUR_SID_V = h._CUR_SID_V
    _CUR_TOKEN_V = h._CUR_TOKEN_V
    _CUR_USER_V = h._CUR_USER_V
    _MISSING = h._MISSING
    _PLAN_MODE_V = h._PLAN_MODE_V
    _PROFILE_V = h._PROFILE_V
    _SUBAGENT_BG_MAX = h._SUBAGENT_BG_MAX
    _SUBAGENT_MAX_DEPTH = h._SUBAGENT_MAX_DEPTH
    _SUBAGENT_MAX_STEPS = h._SUBAGENT_MAX_STEPS
    _SUB_DEPTH = h._SUB_DEPTH
    _TOOLSPEC_TLS = h._TOOLSPEC_TLS
    _bg_subs_ensure_loaded = h._bg_subs_ensure_loaded
    _bg_subs_notify = h._bg_subs_notify
    _bg_subs_save = h._bg_subs_save
    _external_profile = h._external_profile
    _model_override_get = h._model_override_get
    _model_override_set = h._model_override_set
    _no_limit = h._no_limit
    _plan_mode_set = h._plan_mode_set
    _profile = h._profile
    _push_notify_async = h._push_notify_async
    _set_cur_sid = h._set_cur_sid
    _set_profile = h._set_profile
    _superadmin = h._superadmin
    _threading = h._threading
    _token_admin_ok = h._token_admin_ok
    emit_event = h.emit_event
    log = h.log
    time = h.time
    tool_subagent = h.tool_subagent
    try:
        _bg_subs_ensure_loaded()
        _a = args if isinstance(args, dict) else {}
        if _a.get("resume") or str(_a.get("action") or "") == "resume":
            _mj = _a.get("max_jobs") if _a.get("max_jobs") is not None else _a.get("limit")
            return resume_queued_bg(h, limit=_mj)
        _desc_bg = str(_a.get("description") or "").strip()[:160]
        _bt0 = str(_a.get("task") or "").strip()
        _bp0 = str(_a.get("prompt") or "").strip()
        _t = _bt0
        if _bp0 and _bp0 not in _t:
            _t = (_t + "\n\n" + _bp0).strip() if _t else _bp0
        if not _t:
            return {"ok": False, "err": "task/prompt je obavezan"}
        try:
            _ext_bg = bool(_external_profile())
            _pf_bg0 = False if _ext_bg else bool(_superadmin(str(_CUR_SID_V.get() or "")) or _no_limit() or _token_admin_ok())
            _md_bg0 = _SUBAGENT_MAX_DEPTH if _ext_bg else (max(_SUBAGENT_MAX_DEPTH, 2) if _pf_bg0 else _SUBAGENT_MAX_DEPTH)
            _d_bg = int(getattr(_SUB_DEPTH, "d", 0) or 0)
            if str(_CUR_SID_V.get() or "").startswith("sub-"):
                _d_bg = max(_d_bg, 1)
            if _d_bg >= _md_bg0:
                return {"ok": False, "guard": "recursion", "err": "subagent_bg max depth %d dostignut" % _md_bg0}
        except Exception:
            pass
        _ms = max(1, min(_SUBAGENT_MAX_STEPS, int(_a.get("max_steps") or _SUBAGENT_MAX_STEPS)))
        try:
            _pdepth_bg = int(getattr(_SUB_DEPTH, "d", 0) or 0)
        except Exception:
            _pdepth_bg = 0
        try:
            _pspec_bg = getattr(_TOOLSPEC_TLS, "raw", _MISSING)
        except Exception:
            _pspec_bg = _MISSING
        _bg_ta = _a.get("tools_allow")
        _bg_td = _a.get("tools_deny")
        _bg_sb = str(_a.get("sandbox") or "auto")
        _bg_iso = str(_a.get("isolation") or "none")
        _id = "bg_%d_%s" % (int(time.time() * 1000), __import__("uuid").uuid4().hex[:8])
        _PPbg0 = None
        _bg_active_prof = None
        try:
            _bg_sid = str(_CUR_SID_V.get() or "")
            _bg_tok = str(_CUR_TOKEN_V.get() or "")
            _bg_prof = getattr(_PROFILE_V, "val", None) or _profile()
            _bg_user = str(_CUR_USER_V.get() or "")
            _bg_model = _model_override_get()
            _bg_planmode = str(_PLAN_MODE_V.get() or "")
            _bg_pspec_live = getattr(_TOOLSPEC_TLS, "raw", _MISSING)
        except Exception:
            _bg_sid, _bg_tok, _bg_prof, _bg_user = "", "", None, ""
            _bg_model, _bg_planmode = None, ""
            _bg_pspec_live = _MISSING
        try:
            import gama_permission_profiles as _PPbg0
            _bg_active_prof = _PPbg0.get_active_profile()
        except Exception:
            _PPbg0 = None
        _bg_child_prof = None
        try:
            import gama_permission_modes as _PMbg2
            _bg_child_prof = _PMbg2.child_profile_for_sid(_bg_sid, parent_profile=_bg_active_prof, kind="subagent")
        except Exception:
            _bg_child_prof = _bg_active_prof
        _payload = {
            "id": _id, "task": _t, "desc": _desc_bg, "max_steps": _ms,
            "tools_allow": _bg_ta, "tools_deny": _bg_td, "sandbox": _bg_sb, "isolation": _bg_iso,
            "kind": str(_a.get("kind") or ""), "agent": str(_a.get("agent") or ""),
            "model_arg": _a.get("model"), "auto_merge": bool(_a.get("auto_merge")),
            "keep": bool(_a.get("keep")), "repo": _a.get("repo"),
            "parent_sid": _bg_sid, "parent_tok": _bg_tok, "prof": _bg_prof,
            "user": _bg_user, "model_override": _bg_model, "plan_mode": _bg_planmode,
            "pspec_live": _bg_pspec_live, "has_pspec_live": bool(_bg_pspec_live is not _MISSING),
            "parent_spec": _pspec_bg, "parent_depth": _pdepth_bg,
            "child_prof": _bg_child_prof, "persistent": bool(_a.get("persistent")),
        }
        _is_queued = False
        _qpos = 0
        with _BG_SUBS_LOCK:
            _run_n = sum(1 for v in _BG_SUBS.values()
                         if isinstance(v, dict) and str(v.get("status")) == "running")
            if _run_n >= _SUBAGENT_BG_MAX:
                _is_queued = True
                _now_q = time.time()
                with _BG_QUEUE_LOCK:
                    _max_js = 0
                    for _rv in _BG_SUBS.values():
                        if isinstance(_rv, dict) and str(_rv.get("status")) == "queued":
                            try:
                                _max_js = max(_max_js, int(float(_rv.get("queue_seq") or 0)))
                            except Exception:
                                pass
                    _qseq = _next_queue_seq(_max_js)
                _queue_spec = _make_queue_spec(_payload, _now_q, _MISSING)
                _job_spec = {
                    "task": _t[:8000],
                    "description": _desc_bg,
                    "max_steps": _ms,
                    "tools_allow": _qs_tools_safe(_bg_ta),
                    "tools_deny": _qs_tools_safe(_bg_td),
                    "sandbox": _bg_sb,
                    "isolation": _bg_iso,
                    "kind": str(_a.get("kind") or ""),
                    "agent": str(_a.get("agent") or ""),
                    "model": _bg_spec_safe(_a.get("model")),
                    "auto_merge": bool(_a.get("auto_merge")),
                    "keep": bool(_a.get("keep")),
                    "repo": _bg_spec_safe(_a.get("repo")),
                    "persistent": bool(_a.get("persistent")),
                }
                _BG_SUBS[_id] = {"id": _id, "task": _t[:300], "description": _desc_bg,
                                 "status": "queued", "ts": _now_q, "parent_sid": _bg_sid,
                                 "ok": None, "say": "", "steps": None,
                                 "persistent": bool(_a.get("persistent")),
                                 "queue_seq": _qseq, "queued_ts": _now_q,
                                 "queue_spec": _queue_spec, "resumable": True,
                                 "job_spec": _job_spec}
                with _BG_QUEUE_LOCK:
                    _BG_QUEUE[_id] = _payload
                try:
                    _qpos = sum(1 for v in _BG_SUBS.values()
                                if isinstance(v, dict) and str(v.get("status")) == "queued"
                                and float(v.get("queue_seq") or 0) <= float(_qseq))
                except Exception:
                    _qpos = 1
            else:
                _BG_SUBS[_id] = {"id": _id, "task": _t[:300], "description": _desc_bg,
                                 "status": "running", "ts": time.time(),
                                 "parent_sid": _bg_sid, "ok": None, "say": "", "steps": None,
                                 "persistent": bool(_a.get("persistent"))}
        _bg_subs_save()

        if _is_queued:
            return {"ok": True, "id": _id, "status": "queued",
                    "queue_position": int(_qpos or 1),
                    "hint": "Queued (position %d); provjeri sa subagent_status id=%s" % (int(_qpos or 1), _id)}
        _launch_bg_payload(h, _payload)
        return {"ok": True, "id": _id, "status": "running",
                "hint": "Provjeri sa subagent_status id=%s" % _id}
    except Exception as e:
        return {"ok": False, "err": "subagent_bg: %s" % str(e)[:200]}


def tool_subagent_batch(harness, args):
    """SUBAGENT_BATCH_V1: multiple sub-agents in parallel (default concurrency 8, env GAMA_SUBAGENT_BATCH_MAX up to 16; queue up to GAMA_SUBAGENT_BATCH_QUEUE_MAX default 64)."""
    h = harness
    _ACTIVE_SUBS = h._ACTIVE_SUBS
    _ACTIVE_SUBS_LOCK = h._ACTIVE_SUBS_LOCK
    _CUR_SID_V = h._CUR_SID_V
    _CUR_TOKEN_V = h._CUR_TOKEN_V
    _CUR_USER_V = h._CUR_USER_V
    _MISSING = h._MISSING
    _PLAN_MODE_V = h._PLAN_MODE_V
    _PROFILE_V = h._PROFILE_V
    _SUBAGENT_MAX_DEPTH = h._SUBAGENT_MAX_DEPTH
    _SUBAGENT_MAX_STEPS = h._SUBAGENT_MAX_STEPS
    _SUB_DEPTH = h._SUB_DEPTH
    _TOOLSPEC_TLS = h._TOOLSPEC_TLS
    _deadline_mark = h._deadline_mark
    _external_profile = h._external_profile
    _model_override_get = h._model_override_get
    _model_override_set = h._model_override_set
    _no_limit = h._no_limit
    _plan_mode_set = h._plan_mode_set
    _profile = h._profile
    _set_cur_sid = h._set_cur_sid
    _set_profile = h._set_profile
    _stop_flag_set = h._stop_flag_set
    _superadmin = h._superadmin
    _token_admin_ok = h._token_admin_ok
    os = h.os
    time = h.time
    tool_subagent = h.tool_subagent
    try:
        _a = args if isinstance(args, dict) else {}
        try:
            _batch_max = max(2, min(16, int(os.environ.get("GAMA_SUBAGENT_BATCH_MAX", "8") or "8")))
        except Exception:
            _batch_max = 8
        try:
            _qenv = int(os.environ.get("GAMA_SUBAGENT_BATCH_QUEUE_MAX", "64") or "64")
        except Exception:
            _qenv = 64
        _queue_max = max(_batch_max, min(512, _qenv))
        _tasks = _a.get("tasks")
        if not isinstance(_tasks, list) or not _tasks:
            return {"ok": False,
                    "err": "tasks must be a non-empty list (max %d parallel (queue up to %d))" % (
                        _batch_max, _queue_max)}
        _requested_n = len(_tasks)
        try:
            _cur_is_sub = str(_CUR_SID_V.get() or "").startswith("sub-")
        except Exception:
            _cur_is_sub = False
        if _cur_is_sub:
            _batch_max = min(_batch_max, 2)  # child fanout concurrency cap (no task truncation)
            _queue_max = max(_batch_max, min(512, _qenv))
        _truncated_n = max(0, _requested_n - _queue_max)
        _tasks = _tasks[:_queue_max]
        try:
            _depth = int(getattr(_SUB_DEPTH, "d", 0) or 0)
        except Exception:
            _depth = 0
        if _cur_is_sub:
            _depth = max(_depth, 1)
        try:
            _ext_bt = bool(_external_profile())
            _pf_b = False if _ext_bt else bool(_superadmin(str(_CUR_SID_V.get() or "")) or _no_limit() or _token_admin_ok())
        except Exception:
            _ext_bt = bool(_external_profile())
            _pf_b = False
        _maxd_b = _SUBAGENT_MAX_DEPTH if _ext_bt else (max(_SUBAGENT_MAX_DEPTH, 2) if _pf_b else _SUBAGENT_MAX_DEPTH)
        if _depth >= _maxd_b:
            return {"ok": False, "guard": "recursion",
                    "err": "SUBAGENT_BATCH max depth %d dostignut" % _maxd_b}
        _def_ms = max(2, min(_SUBAGENT_MAX_STEPS, int(_a.get("max_steps") or 12)))
        try:
            _pdepth_b = int(getattr(_SUB_DEPTH, "d", 0) or 0)
        except Exception:
            _pdepth_b = 0
        try:
            _pspec_b = getattr(_TOOLSPEC_TLS, "raw", _MISSING)
        except Exception:
            _pspec_b = _MISSING
        try:
            _batch_tmo = float(os.environ.get("GAMA_SUBAGENT_BATCH_TIMEOUT") or 1800)
        except Exception:
            _batch_tmo = 1800.0
        _batch_deadline = time.time() + _batch_tmo
        try:
            _pb_sid = str(_CUR_SID_V.get() or "")
            _pb_tok = str(_CUR_TOKEN_V.get() or "")
            _pb_prof = getattr(_PROFILE_V, "val", None) or _profile()
            _pb_user = str(_CUR_USER_V.get() or "")
            _pb_model = _model_override_get()
            _pb_planmode = str(_PLAN_MODE_V.get() or "")
        except Exception:
            _pb_sid, _pb_tok, _pb_prof, _pb_user = "", "", None, ""
            _pb_model, _pb_planmode = None, ""
        try:
            import gama_permission_profiles as _PPb0
            _pb_active_prof = _PPb0.get_active_profile()
        except Exception:
            _PPb0 = None
            _pb_active_prof = None
        try:
            import gama_permission_modes as _PMb1
            _pb_child_prof = _PMb1.child_profile_for_sid(_pb_sid, parent_profile=_pb_active_prof, kind="subagent")
        except Exception:
            _pb_child_prof = _pb_active_prof

        def _one_inner(_it):
            try:  # SUBAGENT_BATCH_CTX_V1 (20.12.2026): ThreadPoolExecutor cuva contextvars
                _CUR_SID_V.set(_pb_sid)
                _CUR_TOKEN_V.set(_pb_tok)
                _set_cur_sid(_pb_sid)
                _set_profile(_pb_prof or _profile() or "external")
                _CUR_USER_V.set(_pb_user)
                if _pb_model:
                    _model_override_set(_pb_model)
                if _pb_planmode:
                    _plan_mode_set(_pb_planmode)
            except Exception:
                pass
            if isinstance(_it, str):
                _t, _ms = _it, _def_ms
            elif isinstance(_it, dict):
                _t, _ms = str(_it.get("task") or ""), max(2, min(_SUBAGENT_MAX_STEPS, int(_it.get("max_steps") or _def_ms)))
            else:
                _t, _ms = str(_it), _def_ms
            _t0 = time.time()
            _allow = None
            _deny = None
            _sbx = "auto"
            _iso = "none"
            _am = False
            _kp = False
            _rp = None
            _bkind = ""
            _bagent = ""
            _bmodel = None
            if isinstance(_it, dict):
                if "tools_allow" in _it and _it.get("tools_allow") is not None:
                    _allow = _it.get("tools_allow")
                if _it.get("tools_deny") is not None:
                    _deny = _it.get("tools_deny")
                _sbx = str(_it.get("sandbox") or "auto")
                if str(_it.get("isolation") or "") == "worktree":
                    _iso = "worktree"
                _am = bool(_it.get("auto_merge"))
                _kp = bool(_it.get("keep"))
                _rp = _it.get("repo")
                _bkind = str(_it.get("kind") or "")
                _bagent = str(_it.get("agent") or "")
                _bmodel = _it.get("model")
                if _it.get("max_steps"):
                    _ms = max(2, min(12, int(_it.get("max_steps"))))
            try:
                _r = tool_subagent(_t, max_steps=_ms, tools_allow=_allow, tools_deny=_deny,
                                   sandbox=_sbx, isolation=_iso, auto_merge=_am, keep=_kp, repo=_rp,
                                   kind=_bkind, agent=_bagent, model=_bmodel,
                                   _parent_spec=_pspec_b, _parent_depth=_pdepth_b,
                                   _deadline_ts=_batch_deadline)
            except Exception as _e:
                _r = {"ok": False, "err": str(_e)[:200]}
            return {"task": _t[:200], "ok": bool(_r.get("ok")), "say": str(_r.get("say") or "")[:2200],
                    "err": str(_r.get("err") or "")[:300], "sub_sid": _r.get("sub_sid"),
                    "full_access": _r.get("full_access"), "tools_restricted": _r.get("tools_restricted"),
                    "learnings": _r.get("learnings"),
                    "steps": _r.get("steps"), "engine": _r.get("engine"),
                    "usage": _r.get("usage"), "ms": int((time.time() - _t0) * 1000)}

        def _one(_it):
            _tok_b = None
            try:
                if _PPb0 is not None and isinstance(_pb_child_prof, dict):
                    _tok_b = _PPb0.set_active_profile(_pb_child_prof)
            except Exception:
                _tok_b = None
            try:
                return _one_inner(_it)
            finally:
                try:
                    if _PPb0 is not None and _tok_b is not None:
                        _PPb0.reset_active_profile(_tok_b)
                except Exception:
                    pass
        import concurrent.futures as _cfb
        _t0 = time.time()
        _tout = _batch_tmo
        _res = []
        _ex = _cfb.ThreadPoolExecutor(max_workers=min(_batch_max, len(_tasks)))
        try:
            _fut_order = []
            for _t in _tasks:
                try:
                    _fut_order.append((_ex.submit(_one, _t), _t))
                except Exception as _se:
                    _fut_order.append((None, _t))
            _futs = {_f: _t for _f, _t in _fut_order if _f is not None}
            _done, _notdone = _cfb.wait(list(_futs.keys()), timeout=_tout)
            for _f, _t in _fut_order:
                if _f is None:
                    _res.append({"task": str(_t)[:200], "ok": False, "err": "submit failed", "say": ""})
                elif _f in _done:
                    try:
                        _res.append(_f.result())
                    except Exception as _e:
                        _res.append({"task": str(_t)[:200], "ok": False, "err": str(_e)[:120], "say": ""})
                else:
                    _res.append({"task": str(_t)[:200], "ok": False, "err": "timeout %ss" % int(_tout),
                                 "say": "", "steps": None})
            try:  # BATCH_TIMEOUT_CHILD_STOP_V1: stop still-running children
                _psid_b = str(_CUR_SID_V.get() or "")
                with _ACTIVE_SUBS_LOCK:
                    _kids_b = [k for k, v in _ACTIVE_SUBS.items()
                               if str(v.get("status") or "") == "running" and str(v.get("parent_sid") or "") == _psid_b]
                for _kb in _kids_b:
                    try:
                        _stop_flag_set(_kb)
                        _deadline_mark(_kb)
                    except Exception:
                        pass
                    try:
                        _cancel_token_sid(_kb, "cancelled")
                    except Exception:
                        pass
            except Exception:
                pass
        finally:
            try:
                _ex.shutdown(wait=False, cancel_futures=True)
            except Exception:
                pass
        _out_b = {"ok": any(x.get("ok") for x in _res), "count": len(_res),
                  "requested": _requested_n, "parallel": len(_tasks) > 1,
                  "queued": max(0, len(_tasks) - _batch_max),
                  "max_parallel": min(_batch_max, len(_tasks)),
                  "wall_ms": int((time.time() - _t0) * 1000), "results": _res}
        if _truncated_n:
            _out_b["truncated"] = _truncated_n
            _out_b["max_tasks"] = _queue_max
        return _out_b
    except Exception as e:
        return {"ok": False, "err": "subagent_batch: %s" % str(e)[:200]}


def subagent_wait_background(harness, sub_sid, start_ts=None, timeout_s=None, poll_s=0.25):
    """OPENCODE_27_WAIT_BG_V1: subagent waits for non-persistent background jobs it started before reporting."""
    h = harness
    _BG_JOBS = h._BG_JOBS
    _BG_LOCK = h._BG_LOCK
    _BG_SUBS = h._BG_SUBS
    _BG_SUBS_LOCK = h._BG_SUBS_LOCK
    _PROCS = h._PROCS
    _PROCS_LOCK = h._PROCS_LOCK
    _nt_proc_state = h._nt_proc_state
    _stop_flagged = h._stop_flagged
    job_list = h.job_list
    log = h.log
    os = h.os
    stop_requested = h.stop_requested
    time = h.time
    _sid = str(sub_sid or "")
    _since = float(start_ts or 0.0) - 0.05

    def _active():
        act = {"processes": [], "subagents": [], "jobs": []}
        try:
            with _PROCS_LOCK:
                for _pid, _r in list(_PROCS.items()):
                    if str(_r.get("sid") or "") != _sid:
                        continue
                    if float(_r.get("t0") or 0) < _since or _r.get("persistent"):
                        continue
                    if _nt_proc_state(_r) == "running":
                        act["processes"].append(int(_pid))
        except Exception:
            pass
        try:
            with _BG_SUBS_LOCK:
                for _k, _v in list(_BG_SUBS.items()):
                    if str(_v.get("parent_sid") or "") != _sid:
                        continue
                    if float(_v.get("ts") or 0) < _since or _v.get("persistent"):
                        continue
                    if str(_v.get("status") or "") in ("running", "queued", "starting"):
                        act["subagents"].append(str(_k))
        except Exception:
            pass
        try:
            with _BG_LOCK:
                for _k, _v in list(_BG_JOBS.items()):
                    if str(_v.get("sid") or "") != _sid:
                        continue
                    if float(_v.get("ts") or 0) < _since:
                        continue
                    if str(_v.get("state") or "") in ("running", "queued"):
                        act["jobs"].append(str(_k))
            for _j in (job_list().get("jobs") or []):
                if (str(_j.get("sid") or "") == _sid
                        and str(_j.get("status") or "") in ("running", "queued")):
                    if str(_j.get("id") or "") not in act["jobs"]:
                        act["jobs"].append(str(_j.get("id") or ""))
        except Exception:
            pass
        return act

    if timeout_s is None:
        try:
            timeout_s = float(os.environ.get("GAMA_SUBAGENT_WAIT_BG_S", "300") or 300)
        except Exception:
            timeout_s = 300.0
    try:
        timeout_s = max(0.0, float(timeout_s))
    except Exception:
        timeout_s = 300.0
    t0 = time.time()
    deadline = t0 + timeout_s
    waited = False
    while True:
        _act = _active()
        if not (_act["processes"] or _act["subagents"] or _act["jobs"]):
            break
        waited = True
        if time.time() >= deadline:
            break
        try:
            if stop_requested(_sid) or _stop_flagged(_sid):
                break
        except Exception:
            pass
        time.sleep(max(0.05, float(poll_s)))
    _pending = _active()
    _out = {"waited_s": round(time.time() - t0, 2), "waited": waited,
            "pending": len(_pending["processes"]) + len(_pending["subagents"]) + len(_pending["jobs"]),
            "items": []}
    _out["timed_out"] = bool(_out["pending"])
    try:
        with _PROCS_LOCK:
            _ps = [dict(_v, pid=_p) for _p, _v in _PROCS.items()
                   if str(_v.get("sid") or "") == _sid and float(_v.get("t0") or 0) >= _since]
        for _r in _ps:
            if _r.get("persistent"):
                _out["items"].append({"kind": "process", "pid": _r.get("pid"), "persistent": True,
                                      "status": "persistent_skipped",
                                      "cmd": str(_r.get("cmd") or "")[:120]})
                continue
            _tail = ""
            try:
                if _r.get("log") and os.path.isfile(str(_r["log"])):
                    with open(str(_r["log"]), encoding="utf-8", errors="replace") as _f:
                        _tail = _f.read()[-240:]
            except Exception:
                _tail = ""
            _out["items"].append({"kind": "process", "pid": _r.get("pid"),
                                  "status": _nt_proc_state(_r), "rc": _r.get("rc"),
                                  "cmd": str(_r.get("cmd") or "")[:120], "tail": _tail})
    except Exception:
        pass
    try:
        with _BG_SUBS_LOCK:
            _bs = [dict(_v, id=_k) for _k, _v in _BG_SUBS.items()
                   if str(_v.get("parent_sid") or "") == _sid and float(_v.get("ts") or 0) >= _since]
        for _r in _bs:
            _out["items"].append({"kind": "subagent", "id": _r.get("id"), "status": _r.get("status"),
                                  "ok": _r.get("ok"), "persistent": bool(_r.get("persistent")),
                                  "say": str(_r.get("say") or "")[:240]})
    except Exception:
        pass
    try:
        with _BG_LOCK:
            _js = [dict(_v, job_id=_k) for _k, _v in _BG_JOBS.items()
                   if str(_v.get("sid") or "") == _sid and float(_v.get("ts") or 0) >= _since]
        for _r in _js:
            _rr = _r.get("result") or {}
            _out["items"].append({"kind": "chat", "id": _r.get("job_id"), "status": _r.get("state"),
                                  "say": str(_rr.get("say") or "")[:240] if isinstance(_rr, dict) else ""})
    except Exception:
        pass
    if waited:
        try:
            log("SUBAGENT_WAIT_BG_V1: sub=%s waited=%.2fs items=%d pending=%d" % (
                _sid[:24], _out["waited_s"], len(_out["items"]), _out["pending"]))
        except Exception:
            pass
    return _out


