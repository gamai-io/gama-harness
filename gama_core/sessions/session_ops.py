"""Extracted from gama_harness (gama_session_ops); live harness context resolved at call time."""
import threading as _threading

from gama_core.sessions.compact_policy import (
    cooldown_from_env as _cooldown_env,
    decide_compact as _decide_compact,
    inflight_ttl_from_env as _inflight_ttl_env,
    min_new_msgs_from_env as _min_new_env,
    pct_trigger_from_env as _pct_trigger_env,
)

_COMPACT_GUARD_LOCK = _threading.RLock()


def _guard_state(h):
    try:
        with _COMPACT_GUARD_LOCK:
            inf = getattr(h, "_COMPACT_INFLIGHT", None)
            if not isinstance(inf, dict):
                inf = {}
                setattr(h, "_COMPACT_INFLIGHT", inf)
            last = getattr(h, "_COMPACT_LAST", None)
            if not isinstance(last, dict):
                last = {}
                setattr(h, "_COMPACT_LAST", last)
            return inf, last
    except Exception:
        return None, None


def sess_compact(harness, sid, force=False):
    """AUTO_COMPACT_V1: >N messages or >=80% context pressure -> SUMMARY + last 20 messages."""
    h = harness
    CONFIG = h.CONFIG
    HIST_MAX = h.HIST_MAX
    SESSIONS = h.SESSIONS
    SESSIONS_LOCK = h.SESSIONS_LOCK
    SESS_META = h.SESS_META
    _PUBMEM = h._PUBMEM
    _compact_active_work = h._compact_active_work
    _compact_after = h._compact_after
    _compact_archive_add = h._compact_archive_add
    _compact_summary_text = h._compact_summary_text
    _compact_tokens = h._compact_tokens
    _context_window = h._context_window
    _ctx_pressure = h._ctx_pressure
    _cwd_effective = h._cwd_effective
    _external_profile = h._external_profile
    _hard_facts = h._hard_facts
    _hist_tokens = h._hist_tokens
    _re = h._re
    _sess_deque = h._sess_deque
    _sess_model_get = h._sess_model_get
    _sess_persist = h._sess_persist
    _working_set = h._working_set
    deque = h.deque
    emit_event = h.emit_event
    json = h.json
    log = h.log
    os = h.os
    time = h.time
    _owned = False
    try:
        _d = _sess_deque(sid)
        _msgs = list(_d)
        _n, _m = _compact_after(), _compact_tokens(sid)
        _toks = _hist_tokens(_msgs)
        _cpr = {}
        try:
            _cpr = _ctx_pressure(sid)
            _toks = max(_toks, int(_cpr.get("tokens") or 0))
        except Exception:
            _cpr = {}
        _win = int(_cpr.get("window") or _context_window(_sess_model_get(sid) or str(CONFIG.get("model") or "")) or 0)
        _pct = float(_cpr.get("pct") or (100.0 * _toks / _win if _win else 0.0))
        try:
            _ptrg = _pct_trigger_env(os.environ)
        except Exception:
            _ptrg = 80.0
        _dec = _decide_compact(len(_msgs), _toks, _pct, _n, _m, force=force,
                               keep_last=20, min_messages=21, pct_trigger=_ptrg)
        if not _dec.get("should_compact"):
            if _dec.get("reason") == "too_few":
                return {"ok": True, "compacted": False, "before": len(_msgs), "after": len(_msgs),
                        "tokens": _toks, "pct": round(_pct, 1), "threshold": _m, "window": _win,
                        "reason": "too few messages to summarize"}
            return {"ok": True, "compacted": False, "before": len(_msgs),
                    "after": len(_msgs), "tokens": _toks, "pct": round(_pct, 1), "threshold": _m, "window": _win}
        _sid_key = str(sid or "default")
        _inflight, _last_map = _guard_state(h)
        if not force and _last_map is not None:
            _last = _last_map.get(_sid_key)
            if isinstance(_last, dict):
                try:
                    _cd = _cooldown_env(os.environ)
                except Exception:
                    _cd = 60.0
                _el = time.time() - float(_last.get("ts") or 0)
                if _cd > 0 and _el < _cd:
                    return {"ok": True, "compacted": False, "skipped": True, "reason": "cooldown",
                            "before": len(_msgs), "after": len(_msgs), "tokens": _toks,
                            "pct": round(_pct, 1), "threshold": _m, "window": _win}
                try:
                    _mn = _min_new_env(os.environ)
                except Exception:
                    _mn = 2
                if _mn > 0 and (len(_msgs) - int(_last.get("after_count") or 0)) < _mn:
                    return {"ok": True, "compacted": False, "skipped": True,
                            "reason": "min_new_messages", "before": len(_msgs),
                            "after": len(_msgs), "tokens": _toks, "pct": round(_pct, 1),
                            "threshold": _m, "window": _win}
        if _inflight is not None:
            with _COMPACT_GUARD_LOCK:
                if _sid_key in _inflight:
                    try:
                        _ittl = _inflight_ttl_env(os.environ)
                    except Exception:
                        _ittl = 120.0
                    _age = time.time() - float(_inflight.get(_sid_key) or 0)
                    if _ittl <= 0 or _age < _ittl:
                        return {"ok": True, "compacted": False, "skipped": True, "reason": "in_flight",
                                "before": len(_msgs), "after": len(_msgs), "tokens": _toks,
                                "pct": round(_pct, 1), "threshold": _m, "window": _win}
                _inflight[_sid_key] = time.time()
                _owned = True
        _keep_n = int(_dec.get("keep_last", 20) or 0)
        _keep = _msgs[-_keep_n:] if _keep_n > 0 else []
        _old = _msgs[:len(_msgs) - len(_keep)] if _keep else list(_msgs)
        _summary, _how = _compact_summary_text(_old)
        try:
            _oldtxt = "\n".join(str(m.get("content") or "") for m in _old if isinstance(m, dict))
            _fx = sorted(set(_re.findall(r"\b\d{1,2}\.\d{1,2}\.?(?:\d{4})?(?:\s*u\s*\d{1,2}[:.]\d{2})?|"
                                       r"\b\d[\d.]*\s*(?:EUR|KM|BAM|%)", _oldtxt)))
            _nm = sorted(set(_re.findall(r"\b[A-Z\u0160\u0110\u010c\u0106\u017d][a-z\u0161\u0111\u010d\u0107\u017e]{2,}(?:\s+[A-Z\u0160\u0110\u010c\u0106\u017d][a-z\u0161\u0111\u010d\u0107\u017e]{2,})?", _oldtxt)))
            _fx = [x for x in _fx if len(x) >= 3][:40]
            if _fx or _nm:
                _summary = _summary + "\n\nCINJENICE (auto): " +                     "; ".join((_fx[:25] + [n for n in _nm[:15] if n not in ("User","Assistant","System")]))
        except Exception:
            pass
        try:
            _ws_c = _working_set(sid)
        except Exception:
            _ws_c = ""
        try:
            _compact_archive_add(sid, _old)
        except Exception:
            pass
        try:
            _hf_c = _hard_facts(sid)
        except Exception:
            _hf_c = ""
        try:
            _actw_c = _compact_active_work(sid)
        except Exception:
            _actw_c = {"subagents": [], "jobs": [], "processes": []}
        _rehy = ""
        try:
            _files_seen = []
            for _m0 in reversed(_msgs):
                _c0 = str(_m0.get("content") or "")
                for _f0 in _re.findall(r"(/[\w./+-]{3,}\.(?:py|js|ts|tsx|go|rs|java|sql|sh|md))", _c0):
                    if _f0 not in _files_seen and os.path.isfile(_f0):
                        _files_seen.append(_f0)
                    if len(_files_seen) >= 5:
                        break
                if len(_files_seen) >= 5:
                    break
            if _files_seen:
                _rehy += "\n\nFAJLOVI NA KOJIMA SE RADILO (vrati se na njih, ne lutaj):\n" + "\n".join(
                    "- " + _f0 for _f0 in _files_seen)
        except Exception:
            pass
        try:
            _plan0 = ""
            try:
                _plan0 = str((SESS_META.get(str(sid)) or {}).get("plan") or "")[:1200]
            except Exception:
                _plan0 = ""
            if _plan0:
                _rehy += "\n\nPLAN:\n" + _plan0
        except Exception:
            pass
        _ts_c = int(time.time())
        _new = [{"role": "system",
                 "content": "SAZETAK (auto-compact, %d poruka):\n%s%s%s%s" % (
                     len(_old), _summary,
                     ("\n\nRADNI SET:\n" + _ws_c) if _ws_c else "",
                     ("\n\nTVRDI PODACI:\n" + _hf_c) if _hf_c else "",
                     _rehy)}] + _keep
        try:
            _new[0]["compact"] = True
            _new[0]["compact_info"] = {"before": len(_msgs), "after": len(_new), "removed": len(_old),
                                      "how": _how, "tokens_before": _toks, "threshold": _m,
                                      "window": _win, "pct": round(_pct, 1), "ts": _ts_c,
                                      "active": _actw_c}
        except Exception:
            pass
        with SESSIONS_LOCK:
            # summary was being created (async compact was doing replace with an old snapshot).
            _cur_cp = list(SESSIONS.get(str(sid or "default")) or [])
            _extra_cp = []
            if len(_cur_cp) >= len(_msgs) and _cur_cp[:len(_msgs)] == _msgs:
                _extra_cp = _cur_cp[len(_msgs):]
            elif _cur_cp != _msgs:
                _seen_cp = {json.dumps(x, ensure_ascii=False, sort_keys=True, default=str) for x in _new}
                _extra_cp = [x for x in _cur_cp[-20:] if json.dumps(x, ensure_ascii=False, sort_keys=True, default=str) not in _seen_cp]
            _final_cp = _new + _extra_cp
            SESSIONS[str(sid or "default")] = deque(_final_cp, maxlen=HIST_MAX)
        try:
            _sess_persist()
        except Exception:
            pass
        try:  # COMPACT_DURABLE_V1: summary/facts must survive session prune and new sessions
            _sum_durable = ("Compact summary [%s]: %s" % (str(sid)[:60], str(_summary)[:3000])).strip()
            if _external_profile() and _PUBMEM is not None:
                try:
                    _proj_c = _cwd_effective() or os.getcwd()
                    _PUBMEM.write("lesson", _sum_durable, scope="project", scope_id=_proj_c,
                                  key="compact:" + str(sid)[:80], source="compaction", confidence=0.8, max_len=4500)
                except Exception:
                    pass
            else:
                try:
                    import gama_memory as _GMc
                    _GMc.remember(_sum_durable[:4000], kind="fact", topic="compact-summary", source="compaction")
                except Exception:
                    pass
        except Exception:
            pass
        try:
            log("AUTO_COMPACT_V1 sid=%s %d -> %d (%s, toks=%d, pct=%.1f%%)"
                % (str(sid)[:40], len(_msgs), len(_new), _how, _toks, _pct))
        except Exception:
            pass
        try:
            emit_event({"type": "compaction", "before": len(_msgs), "after": len(_new),
                        "removed": len(_old), "how": _how, "tokens_before": _toks,
                        "threshold": _m, "window": _win, "pct": round(_pct, 1), "ts": _ts_c,
                        "active": _actw_c})
        except Exception:
            pass
        if _inflight is not None and _owned:
            with _COMPACT_GUARD_LOCK:
                _inflight.pop(_sid_key, None)
        if _last_map is not None:
            _last_map[_sid_key] = {"ts": time.time(), "after_count": len(_new),
                                   "tokens": _toks, "pct": _pct}
        return {"ok": True, "compacted": True, "before": len(_msgs), "after": len(_new),
                "removed": len(_old), "how": _how, "tokens_before": _toks,
                "threshold": _m, "window": _win, "pct": round(_pct, 1)}
    except Exception as _e:
        try:
            if _owned and "_inflight" in locals() and _inflight is not None and "_sid_key" in locals():
                with _COMPACT_GUARD_LOCK:
                    _inflight.pop(_sid_key, None)
        except Exception:
            pass
        return {"ok": False, "err": "compact: %s" % str(_e)[:160]}


def undo_turn(harness, sid, max_bytes=None):
    """UNDO_TURN_V1 (2026-12-04): revert ALL file changes made since the last user
    message to the state before it (does not touch message history, does not touch other sids).

    Source of truth: CHANGES index (change per tool/shell command, keeps a 'before' copy).
    Guard: _EDIT_JOURNAL (inline fs_write/fs_edit without ts) - used if recent.
    Returns {ok, sid, turn_ts, reverted:[path], skipped:[{path,reason}], undo_token}.
    File that doesn't exist / is >8 MB -> skipped with reason; nothing crashes.
    """
    h = harness
    SESS_OWNERS = h.SESS_OWNERS
    SESS_OWNERS_LOCK = h.SESS_OWNERS_LOCK
    _EDIT_JOURNAL = h._EDIT_JOURNAL
    _ct_index_flush = h._ct_index_flush
    _ct_index_load = h._ct_index_load
    _ct_max_bytes = h._ct_max_bytes
    _ct_shutil = h._ct_shutil
    _fs_ok = h._fs_ok
    _rewind_cur_ts = h._rewind_cur_ts
    _sha256_file = h._sha256_file
    hashlib = h.hashlib
    log = h.log
    os = h.os
    time = h.time
    _sid = str(sid or "")
    if not _sid:
        return {"ok": False, "err": "sid is required for undo_turn", "reverted": [], "skipped": []}
    if max_bytes is None:
        max_bytes = _ct_max_bytes()
    try:
        max_bytes = int(max_bytes)
    except Exception:
        max_bytes = 8 * 1024 * 1024
    try:
        _ct_index_flush()
    except Exception:
        pass
    _t0 = _rewind_cur_ts(_sid)
    _now = time.time()
    _reverted, _skipped, _seen = [], [], set()

    def _skip(p, why):
        for _x in _skipped:
            if _x.get("path") == p:
                return
        _skipped.append({"path": p, "reason": why})

    _items = []
    try:
        _all = _ct_index_load()
    except Exception:
        _all = []
    _mine = [it for it in _all if str(it.get("sid") or "") == _sid]
    if not _mine:
        try:
            with SESS_OWNERS_LOCK:
                _own = str((SESS_OWNERS.get(_sid) or {}).get("h") or "")
        except Exception:
            _own = ""
        if not _own:
            return {"ok": False, "sid": _sid, "err": "no changes for this session to undo (sid without owner)",
                    "reverted": [], "skipped": []}
        _mine = [it for it in _all
                 if not str(it.get("sid") or "") and str(it.get("owner") or "") == _own
                 and float(it.get("ts") or 0) >= _t0 - 0.001]
    for _it in _mine:
        try:
            if float(_it.get("ts") or 0) < _t0 - 0.001:
                continue
        except Exception:
            continue
        _items.append({"ts": float(_it.get("ts") or 0), "files": list(_it.get("files") or [])})
    # inline journal (fs_write/fs_edit record directly; ts exists in newer records)
    try:
        with _EDIT_JOURNAL.lock:
            _jitems = [dict(x) for x in (_EDIT_JOURNAL.items or [])
                       if str(x.get("sid") or "") == _sid
                       and float(x.get("ts") or 0) >= _t0 - 0.001]
    except Exception:
        _jitems = []
    for _it in _jitems:
        _items.append({"ts": float(_it.get("ts") or 0),
                       "files": [{"path": _it.get("path"), "existed": True,
                                  "before_text": _it.get("before"), "after_text": _it.get("after")}]})
    _items.sort(key=lambda x: x["ts"])

    def _sha(p):
        try:
            return _sha256_file(p) or ""
        except Exception:
            return ""

    for _it in reversed(_items):   # most recent change first
        for _f in reversed(_it.get("files") or []):
            if not isinstance(_f, dict):
                continue
            _p = str(_f.get("path") or "")
            if not _p or _p in _seen:
                continue
            _seen.add(_p)
            try:
                if not _fs_ok(_p, create=True):
                    _skip(_p, "putanja nije dozvoljena")
                    continue
                if _f.get("too_big") or (_f.get("before_error") and not _f.get("before_path")):
                    _skip(_p, "prevelik (>%d MB) - snimak 'prije' nije sacuvan" % int(max_bytes // (1024 * 1024)))
                    continue
                _aft_sha = str(_f.get("after_sha") or "")
                if not _aft_sha and _f.get("after_text") is not None:
                    _aft_sha = hashlib.sha256(str(_f.get("after_text")).encode("utf-8", "replace")).hexdigest()
                _bp = str(_f.get("before_path") or "")
                _btxt = _f.get("before_text")
                if not _bp and _btxt is None:
                    _skip(_p, "nema snimka 'prije'")
                    continue
                if _btxt is None and not os.path.isfile(_bp):
                    _skip(_p, "snimak 'prije' ne postoji")
                    continue
                _size_before = int(_f.get("size_before") or 0)
                if _size_before > max_bytes or (_bp and os.path.isfile(_bp) and os.path.getsize(_bp) > max_bytes):
                    _skip(_p, "prevelik (>%d MB)" % int(max_bytes // (1024 * 1024)))
                    continue
                _cur_sha = _sha(_p) if os.path.isfile(_p) else ""
                _force = bool(_f.get("force"))
                if _cur_sha and _aft_sha and _cur_sha != _aft_sha and not _force:
                    _skip(_p, "fajl je mijenjan poslije ture (sha se ne poklapa)")
                    continue
                if os.path.isfile(_p):
                    try:
                        import shutil as _shu
                        _shu.copy2(_p, _p + ".bak_undoturn_%d" % int(_now))
                    except Exception:
                        pass
                if _btxt is not None:
                    with open(_p, "w", encoding="utf-8") as _fh:
                        _fh.write(str(_btxt))
                else:
                    os.makedirs(os.path.dirname(_p) or ".", exist_ok=True)
                    _ct_shutil.copyfile(_bp, _p)
                _reverted.append(_p)
            except Exception as _ue:
                _skip(_p, "greska: %s" % str(_ue)[:100])
    if _jitems:
        try:
            with _EDIT_JOURNAL.lock:
                _EDIT_JOURNAL.items = [x for x in (_EDIT_JOURNAL.items or []) if x not in _jitems]
        except Exception:
            pass
    _token = "ut_%s_%s" % (time.strftime("%Y%m%d_%H%M%S"), os.urandom(3).hex())
    try:
        log("UNDO_TURN_V1 sid=%s t0=%.3f reverted=%d skipped=%d" % (
            _sid[:40], _t0, len(_reverted), len(_skipped)))
    except Exception:
        pass
    return {"ok": bool(_reverted), "sid": _sid, "turn_ts": round(_t0, 3),
            "reverted": _reverted, "skipped": _skipped, "undo_token": _token}


