"""Extracted from gama_harness (_bg_subs_ensure_loaded) into gama_core.runtime.bg_subs_ensure_loaded; live harness context resolved at call time."""


def _bg_subs_ensure_loaded(harness):
    """Load persisted background records once; mark running records interrupted after restart."""
    h = harness
    _BG_SUBS = h._BG_SUBS
    _BG_SUBS_FILE = h._BG_SUBS_FILE
    _BG_SUBS_LOADED = h._BG_SUBS_LOADED
    _BG_SUBS_LOCK = h._BG_SUBS_LOCK
    _bg_subs_notify = h._bg_subs_notify
    _bg_subs_save = h._bg_subs_save
    json = h.json
    os = h.os
    if _BG_SUBS_LOADED[0]:
        return
    with _BG_SUBS_LOCK:
        if _BG_SUBS_LOADED[0]:
            return
        try:
            if os.path.isfile(_BG_SUBS_FILE):
                with open(_BG_SUBS_FILE, "r", encoding="utf-8", errors="replace") as _fh:
                    _raw = json.load(_fh) or {}
                if isinstance(_raw, dict):
                    for _k, _v in _raw.items():
                        if isinstance(_v, dict):
                            _BG_SUBS[str(_v.get("id") or _k)] = _v
                for _v in _BG_SUBS.values():
                    if str(_v.get("status") or "") in ("running", "queued", "starting"):
                        _v.update({"status": "interrupted", "ok": False,
                                   "err": "server restarted before completion; start a new background subagent to retry",
                                   "interrupted": True})
        except Exception:
            pass
        finally:
            _BG_SUBS_LOADED[0] = True
    # notify parents outside the lock for interrupted persisted jobs (best effort, one save)
    try:
        _changed = False
        for _v in list(_BG_SUBS.values()):
            if _v.get("interrupted") and not _v.get("recovery_notified"):
                _v["recovery_notified"] = True
                _changed = True
                _bg_subs_notify(_v.get("parent_sid"), _v.get("id"), _v)
        if _changed:
            _bg_subs_save()
    except Exception:
        pass

