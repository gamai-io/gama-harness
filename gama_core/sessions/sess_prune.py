"""Extracted from gama_harness (_sess_prune) into gama_core.sessions.sess_prune; live harness context resolved at call time."""
import math
import time as _time_mod


def _env_ttl_s(os_mod):
    env = getattr(os_mod, "environ", {})
    raw = env.get("GAMA_SESSION_TTL_S")
    if raw is None or str(raw).strip() == "":
        raw = env.get("GAMA_SESSION_TTL")
    if raw is None or str(raw).strip() == "":
        days = env.get("GAMA_SESSION_TTL_DAYS")
        if days is None or str(days).strip() == "":
            return 0.0
        try:
            return max(0.0, float(days) * 86400.0)
        except Exception:
            return 0.0
    try:
        v = float(raw)
        return v if v > 0 and math.isfinite(v) else 0.0
    except Exception:
        return 0.0


def _active_sids(h):
    active = set()
    try:
        rs = getattr(h, "_RUNNING_SIDS", None)
        if rs is not None:
            lk = getattr(h, "_RUNNING_LOCK", None)
            if lk is not None:
                with lk:
                    active.update(str(x) for x in list(rs))
            else:
                active.update(str(x) for x in list(rs))
    except Exception:
        pass
    try:
        ag = getattr(h, "_AGENTS", None)
        if isinstance(ag, dict):
            lk = getattr(h, "_AGENTS_LOCK", None)
            items = []
            if lk is not None:
                with lk:
                    items = list(ag.items())
            else:
                items = list(ag.items())
            for k, v in items:
                if isinstance(v, dict) and str(v.get("state") or "").lower() in ("working", "blocked"):
                    active.add(str(k))
    except Exception:
        pass
    for attr, lock_attr in (("_ACTIVE_SUBS", "_ACTIVE_SUBS_LOCK"), ("_BG_SUBS", "_BG_SUBS_LOCK")):
        try:
            subs = getattr(h, attr, None)
            if not isinstance(subs, dict):
                continue
            lk = getattr(h, lock_attr, None)
            items = []
            if lk is not None:
                with lk:
                    items = list(subs.items())
            else:
                items = list(subs.items())
            for k, v in items:
                if attr == "_BG_SUBS":
                    st = str((v or {}).get("status") or "").lower() if isinstance(v, dict) else ""
                    if st not in ("running", "queued"):
                        continue
                active.add(str(k))
                if isinstance(v, dict) and v.get("parent_sid"):
                    active.add(str(v.get("parent_sid")))
        except Exception:
            pass
    return active


def _select_prune_drops(h, maxn, ttl_s, now, active=None):
    SESSIONS = h.SESSIONS
    SESSIONS_LOCK = h.SESSIONS_LOCK
    SESS_META = h.SESS_META
    _SESS_DELETED = h._SESS_DELETED
    if active is None:
        active = _active_sids(h)
    dropped = []
    with SESSIONS_LOCK:
        keys = list(SESSIONS.keys())
        if not keys:
            return []
        meta = SESS_META if isinstance(SESS_META, dict) else {}
        info = {}
        for idx, k in enumerate(keys):
            m = meta.get(k)
            ts = 0.0
            if isinstance(m, dict):
                try:
                    ts = float(m.get("ts") or 0)
                except Exception:
                    ts = 0.0
            if not math.isfinite(ts) or ts <= 0:
                info[k] = (1, 0.0, idx)
            else:
                info[k] = (0, ts, idx)
        non_active = [k for k in keys if str(k) not in active]
        victims = set()
        if ttl_s > 0:
            for k in non_active:
                bucket, ts, _idx = info[k]
                if bucket == 0 and (now - ts) > ttl_s:
                    victims.add(k)
        if maxn > 0 and (len(keys) - len(victims)) > maxn:
            need = (len(keys) - len(victims)) - maxn
            cands = [k for k in non_active if k not in victims]
            cands.sort(key=lambda k: info[k])
            victims.update(cands[:max(0, need)])
        for k in victims:
            SESSIONS.pop(k, None)
            try:
                SESS_META.pop(k, None)
            except Exception:
                pass
            try:
                _SESS_DELETED.add(str(k))
            except Exception:
                pass
            dropped.append(str(k))
    return dropped


def _sess_prune(harness, maxn=None):
    """SESS_PRUNE_V1: cap sessions (GAMA_MAX_SESSIONS=2000) by last ts + optional TTL.

    Active/running sessions are never dropped; ts<=0/new sessions are treated as
    newest (never TTL-expired, dropped last by cap). Tombstones are persisted and
    store/artifact cleanup runs outside SESSIONS_LOCK."""
    h = harness
    os = h.os
    try:
        _mn = int(maxn if maxn is not None else (os.environ.get("GAMA_MAX_SESSIONS") or 2000))
    except Exception:
        _mn = 2000
    _ttl = _env_ttl_s(os)
    if _mn <= 0 and _ttl <= 0:
        return 0
    try:
        htime = getattr(h, "time", None)
        now = htime.time() if htime is not None and hasattr(htime, "time") else _time_mod.time()
    except Exception:
        now = _time_mod.time()
    active = _active_sids(h)
    try:
        dropped = _select_prune_drops(h, _mn, _ttl, now, active=active)
    except Exception:
        dropped = []
    if dropped:
        _prune_side_effects(h, dropped)
    try:  # COMPACT_ARCHIVE_GC_V1 (batch194): throttled, outside SESSIONS_LOCK
        root = getattr(h, "_CK_ARCH", None)
        if not (isinstance(root, str) and root.strip()):
            dd = getattr(h, "DATA_DIR", None)
            if isinstance(dd, str) and dd.strip():
                root = os.path.join(dd, "_compact_archive")
        if isinstance(root, str) and root.strip():
            from gama_core.runtime.compact_archive_gc import gc_maybe_throttled, protect_hashes_for_sids
            _live = set(active)
            try:
                _lk = getattr(h, "SESSIONS_LOCK", None)
                if _lk is not None:
                    with _lk:
                        _live.update(str(x) for x in list(h.SESSIONS.keys()))
                        _live.update(str(x) for x in list((h.SESS_META or {}).keys()))
                else:
                    _live.update(str(x) for x in list(h.SESSIONS.keys()))
                    _live.update(str(x) for x in list((h.SESS_META or {}).keys()))
            except Exception:
                pass
            gc_maybe_throttled(root, protect_hashes=protect_hashes_for_sids(_live))
    except Exception:
        pass
    return len(dropped)


def _prune_side_effects(harness, dropped):
    """Best-effort cleanup outside the main sessions lock."""
    if not dropped:
        return
    h = harness
    try:
        owners = getattr(h, "SESS_OWNERS", None)
        lock = getattr(h, "SESS_OWNERS_LOCK", None)
        if isinstance(owners, dict):
            if lock is not None:
                with lock:
                    for s in dropped:
                        owners.pop(s, None)
            else:
                for s in dropped:
                    owners.pop(s, None)
            fn = getattr(h, "_sess_owners_save", None)
            if callable(fn):
                try:
                    fn()
                except Exception:
                    pass
    except Exception:
        pass
    for attr, lock_attr in (("_SESS_MODEL", "_SESS_MODEL_LOCK"), ("_AGENTS", "_AGENTS_LOCK"),
                            ("_SESS_ARTIFACTS", None)):
        try:
            d = getattr(h, attr, None)
            if isinstance(d, dict):
                lk = getattr(h, lock_attr, None) if lock_attr else None
                if lk is not None:
                    with lk:
                        for s in dropped:
                            d.pop(s, None)
                else:
                    for s in dropped:
                        d.pop(s, None)
        except Exception:
            pass
    try:
        pe = getattr(h, "_PENDING_EDITS", None)
        if isinstance(pe, dict):
            drop_set = set(dropped)
            for k in [k for k, v in list(pe.items())
                      if isinstance(v, dict) and str(v.get("sid") or "") in drop_set]:
                pe.pop(k, None)
    except Exception:
        pass
    ss = None
    try:
        sm = getattr(h, "_sess_store_mod", None)
        if callable(sm):
            ss = sm()
    except Exception:
        ss = None
    try:
        if ss is not None and callable(getattr(ss, "save_many", None)):
            enabled = False
            try:
                enabled = bool(ss.store_enabled() if hasattr(ss, "store_enabled") else ss.dir_enabled())
            except Exception:
                enabled = False
            if enabled:
                try:
                    ss.save_many({}, deleted=dropped)
                except Exception:
                    pass
    except Exception:
        pass
    try:
        data_root = getattr(h, "DATA_DIR", None)
        if isinstance(data_root, str) and data_root.strip():
            cleanup = getattr(ss, "cleanup_session_artifacts", None) if ss is not None else None
            if not callable(cleanup):
                try:
                    import gama_session_store as _gss
                    cleanup = getattr(_gss, "cleanup_session_artifacts", None)
                except Exception:
                    cleanup = None
            if callable(cleanup):
                for s in dropped:
                    try:
                        cleanup(s, data_root=data_root)
                    except Exception:
                        continue
    except Exception:
        pass
    try:
        from gama_core.sessions.sess_tombstones import save_tombstones as _save_tombstones
        _save_tombstones(h)
    except Exception:
        pass
