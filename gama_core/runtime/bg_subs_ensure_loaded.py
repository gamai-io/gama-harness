"""Extracted from gama_harness (_bg_subs_ensure_loaded) into gama_core.runtime.bg_subs_ensure_loaded; live harness context resolved at call time."""

_BG_SECRET_PARTS = ("tok", "secret", "passw", "credential", "api_key", "apikey",
                    "authorization", "cookie")


def _bg_clean_spec(val, depth=0):
    """Drop secret-ish keys from persisted queue_spec (defensive; never keep tokens)."""
    if depth > 5:
        return None
    if val is None or isinstance(val, (bool, int, float, str)):
        return val
    if isinstance(val, (list, tuple)):
        _out = []
        for _it in list(val)[:2000]:
            _sv = _bg_clean_spec(_it, depth + 1)
            if _sv is not None:
                _out.append(_sv)
        return _out
    if isinstance(val, dict):
        _out = {}
        for _k, _v in list(val.items())[:100]:
            _kl = str(_k or "").lower()
            if any(_p in _kl for _p in _BG_SECRET_PARTS):
                continue
            _out[str(_k)[:80]] = _bg_clean_spec(_v, depth + 1)
        return _out
    return None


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
    _preserved = False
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
                    if not isinstance(_v, dict):
                        continue
                    _st = str(_v.get("status") or "")
                    if _st in ("running", "starting"):
                        _v.update({"status": "interrupted", "ok": False,
                                   "err": "server restarted before completion; start a new background subagent to retry",
                                   "interrupted": True})
                    elif _st == "queued":
                        _kept = False
                        _job = _v.get("job_spec")
                        if isinstance(_job, dict):
                            try:
                                _clean_job = _bg_clean_spec(_job)
                            except Exception:
                                _clean_job = None
                            if (isinstance(_clean_job, dict)
                                    and str(_clean_job.get("task") or "").strip()):
                                _v["job_spec"] = _clean_job
                                _kept = True
                        _spec = _v.get("queue_spec")
                        if isinstance(_spec, dict) and _spec:
                            try:
                                _clean = _bg_clean_spec(_spec)
                            except Exception:
                                _clean = None
                            if isinstance(_clean, dict) and _clean:
                                _v["queue_spec"] = _clean
                                _kept = True
                        if _kept:
                            _v["status"] = "queued"
                            _v["interrupted"] = False
                            _v["resumable"] = True
                            _v["recovered_after_restart"] = True
                            _preserved = True
                            continue
                        # legacy queued record without a valid durable job spec
                        _v.update({"status": "interrupted", "ok": False,
                                   "err": "server restarted before completion; start a new background subagent to retry",
                                   "interrupted": True})
        except Exception:
            pass
        finally:
            _BG_SUBS_LOADED[0] = True
    # notify parents outside the lock for interrupted persisted jobs (best effort, one save)
    try:
        _changed = bool(_preserved)
        for _v in list(_BG_SUBS.values()):
            if not isinstance(_v, dict):
                continue
            if _v.get("interrupted") and not _v.get("recovery_notified"):
                _v["recovery_notified"] = True
                _changed = True
                _bg_subs_notify(_v.get("parent_sid"), _v.get("id"), _v)
        if _changed:
            _bg_subs_save()
    except Exception:
        pass
