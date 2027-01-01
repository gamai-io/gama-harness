"""Extracted from gama_harness (_sessions_rows) into gama_core.sessions.sessions_rows; live harness context resolved at call time."""


def _sessions_rows(harness, is_loopback, token):
    """UX_API_V1: single source for GET /sessions and /sessions/search (same format as before)."""
    h = harness
    SESSIONS = h.SESSIONS
    SESSIONS_LOCK = h.SESSIONS_LOCK
    SESS_META = h.SESS_META
    _bench_sid_is = h._bench_sid_is
    _looks_bench_sid = h._looks_bench_sid
    _redact_secrets = h._redact_secrets
    _sess_can_access = h._sess_can_access
    out = []
    with SESSIONS_LOCK:
        for _k, _v in SESSIONS.items():
            try:
                if str(_k).startswith("sub-"):
                    continue  # SUBAGENT_SESSIONS_HIDDEN_V1: subagent sub-prompt sessions are internal, not sidebar items
                if not _sess_can_access(_k, token, is_loopback):
                    continue
                _m = SESS_META.get(_k) or {}
                _title = ""
                for _msg in _v:
                    if _msg.get("role") == "user":
                        _title = str(_msg.get("content") or "")[:70]
                        break
                _last = str(_v[-1].get("content") or "")[:90] if len(_v) else ""
                out.append({"sid": _k, "ts": int(_m.get("ts") or 0), "n": len(_v),
                            "title": _redact_secrets(_title), "last": _redact_secrets(_last),
                            "bench": bool(_bench_sid_is(_k) or _looks_bench_sid(_k, _title)),
                            "name": _redact_secrets(str(_m.get("name") or "")[:120])})
            except Exception:
                continue
    out.sort(key=lambda x: x.get("ts") or 0, reverse=True)
    return out

