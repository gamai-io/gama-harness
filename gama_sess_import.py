"""Extracted from gama_harness (gama_sess_import); live harness context resolved at call time."""


def sess_import(harness, sid, messages, token="", append=False, meta=None):
    h = harness
    HIST_MAX = h.HIST_MAX
    CONFIG = h.CONFIG
    HIST_MAX = h.HIST_MAX
    HIST_REASON_MAX = h.HIST_REASON_MAX
    SESSIONS = h.SESSIONS
    SESSIONS_LOCK = h.SESSIONS_LOCK
    SESS_META = h.SESS_META
    _hist_steps_compact = h._hist_steps_compact
    _re = h._re
    _redact_secrets = h._redact_secrets
    _sess_deque = h._sess_deque
    _sess_meta_touch = h._sess_meta_touch
    _sess_owner_claim = h._sess_owner_claim
    _sess_owner_ok = h._sess_owner_ok
    _sess_persist = h._sess_persist
    json = h.json
    os = h.os
    time = h.time
    _roles = ("user", "assistant", "system", "tool")
    if not isinstance(messages, list) or not messages:
        return {"ok": False, "err": "messages must be a non-empty list"}
    try:
        _max_msgs = max(1, int(HIST_MAX or 1000))
    except Exception:
        _max_msgs = 1000
    if len(messages) > _max_msgs:
        return {"ok": False, "err": "too many messages (max %d)" % _max_msgs}
    try:
        _payload_sz = len(json.dumps(messages, ensure_ascii=False, default=str).encode("utf-8"))
    except Exception:
        _payload_sz = 0
    try:
        _max_payload = int(os.environ.get("GAMA_SESSION_IMPORT_MAX_BYTES", "2000000") or 2000000)
    except Exception:
        _max_payload = 2000000
    if _payload_sz > _max_payload:
        return {"ok": False, "err": "payload too large (max %d bytes)" % _max_payload}

    def _safe_json(v, max_items, max_chars):
        try:
            if not isinstance(v, (list, dict)):
                return None
            _blob = json.dumps(v[:max_items] if isinstance(v, list) else v,
                               ensure_ascii=False, default=str)
            _blob = _redact_secrets(_blob)
            if len(_blob) > max_chars:
                return None
            return json.loads(_blob)
        except Exception:
            return None

    _clean = []
    for _i, _m in enumerate(messages):
        if not isinstance(_m, dict):
            return {"ok": False, "err": "message %d is not an object" % _i}
        _r = str(_m.get("role") or "")
        if _r not in _roles:
            return {"ok": False, "err": "message %d: invalid role %r" % (_i, _r[:20])}
        _c = _m.get("content")
        if isinstance(_c, (dict, list)):
            try:
                _c = json.dumps(_c, ensure_ascii=False)
            except Exception:
                _c = str(_c)
        if not isinstance(_c, str):
            return {"ok": False, "err": "message %d: content is not text" % _i}
        if len(_c) > 200000:
            return {"ok": False, "err": "message %d: content too long" % _i}
        _nm = {"role": _r, "content": _redact_secrets(_c)}
        if "ts" in _m:
            try:
                _nm["ts"] = int(_m.get("ts"))
            except Exception:
                pass
        if isinstance(_m.get("reasoning"), str):
            _nm["reasoning"] = _redact_secrets(_m["reasoning"])[:HIST_REASON_MAX]
        if isinstance(_m.get("model"), str):
            _nm["model"] = _redact_secrets(_m["model"])[:120]
        if isinstance(_m.get("notes"), str):
            _nm["notes"] = _redact_secrets(_m["notes"])[:4000]
        if isinstance(_m.get("compact"), str):
            _nm["compact"] = _redact_secrets(_m["compact"])[:4000]
        if isinstance(_m.get("compact_info"), (dict, list)):
            _ci = _safe_json(_m.get("compact_info"), 20, 8192)
            if _ci is not None:
                _nm["compact_info"] = _ci
        if isinstance(_m.get("steer"), bool):
            _nm["steer"] = bool(_m["steer"])
        if isinstance(_m.get("steer_id"), str):
            _nm["steer_id"] = _redact_secrets(_m["steer_id"])[:120]
        if isinstance(_m.get("steps"), list):
            try:
                _st = _hist_steps_compact(_m.get("steps"))
                if _st:
                    _nm["steps"] = _st
            except Exception:
                pass
        if isinstance(_m.get("receipts"), list):
            _rc = _safe_json(_m.get("receipts"), 60, 65536)
            if _rc is not None:
                _nm["receipts"] = _rc
        if isinstance(_m.get("attachments"), list):
            _att = []
            for _a in _m.get("attachments")[:8]:
                if isinstance(_a, dict) and _a.get("filename"):
                    _att.append({"filename": _redact_secrets(str(_a.get("filename")))[:200],
                                 "is_image": bool(_a.get("is_image")),
                                 "is_audio": bool(_a.get("is_audio")),
                                 "mime": str(_a.get("mime") or "")[:100]})
            if _att:
                _nm["attachments"] = _att
        _clean.append(_nm)

    _allowed_meta = {}
    if isinstance(meta, dict):
        try:
            if isinstance(meta.get("name"), str) and meta["name"].strip():
                _allowed_meta["name"] = _redact_secrets(" ".join(meta["name"].split()))[:120]
            if isinstance(meta.get("title"), str) and meta["title"].strip():
                _allowed_meta["title"] = _redact_secrets(" ".join(meta["title"].split()))[:120]
            if isinstance(meta.get("plan"), str):
                _allowed_meta["plan"] = _redact_secrets(meta["plan"])[:1200]
            if isinstance(meta.get("parent_sid"), str):
                _ps = str(meta["parent_sid"]).strip()
                if _re.match(r"^[A-Za-z0-9_.:@|-]{1,200}$", _ps):
                    _allowed_meta["parent_sid"] = _ps
            if isinstance(meta.get("fork_at"), (int, float)) and not isinstance(meta.get("fork_at"), bool):
                _allowed_meta["fork_at"] = int(meta["fork_at"])
        except Exception:
            pass

    sid = str(sid or "").strip() or ("import-%s" % os.urandom(4).hex())
    if len(sid) > 200 or not _re.match(r"^[A-Za-z0-9_.:@|-]{1,200}$", sid):
        return {"ok": False, "err": "invalid sid"}
    # P1-01 (function-level, vazi i za direktne pozive): tudji sid se NE smije prepisati/appendovati.
    _itok = token or str(CONFIG.get("token") or "")
    _iown = _sess_owner_ok(sid, _itok)
    if _iown is False:
        return {"ok": False, "err": "sid pripada drugom vlasniku", "sid": sid}
    if _iown is None:
        with SESSIONS_LOCK:
            _iexists = bool(SESSIONS.get(sid))
        if _iexists:
            return {"ok": False, "err": "sid has no owner", "sid": sid}
    _d = _sess_deque(sid)
    if not append:
        _d.clear()
    _sent = _clean[-HIST_MAX:]
    for _m in _sent:
        _d.append(_m)
    try:
        _sess_owner_claim(sid, _itok)
    except Exception:
        pass
    try:
        with SESSIONS_LOCK:
            _old_meta = dict(SESS_META.get(sid) or {})
            _extra_meta = {}
            for _k, _v in _allowed_meta.items():
                if append and _old_meta.get(_k) not in (None, ""):
                    continue
                _extra_meta[_k] = _v
            _sess_meta_touch(sid, ts=int(time.time()), n=len(list(_d)), extra=_extra_meta)
    except Exception:
        pass
    _sess_persist()
    return {"ok": True, "sid": sid, "count": len(_sent), "messages": len(_sent),
            "append": bool(append), "v": 2, "redacted": True}


