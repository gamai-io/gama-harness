"""Extracted from gama_harness (gama_sess_load); live harness context resolved at call time."""


def sess_load(harness):
    h = harness
    HIST_MAX = h.HIST_MAX
    SESSIONS = h.SESSIONS
    SESSION_FILE = h.SESSION_FILE
    _SESS_DELETED = h._SESS_DELETED
    _prune_state = h._prune_state
    _sess_prune = h._sess_prune
    _sess_store_mod = h._sess_store_mod
    _shares_load = h._shares_load
    deque = h.deque
    json = h.json
    log = h.log
    os = h.os
    time = h.time
    try:  # SESSION_TOMBSTONES_V1 (batch193)
        from gama_core.sessions.sess_tombstones import load_tombstones as _load_tombstones
        _load_tombstones(h)
    except Exception:
        pass
    try:
        _ss = _sess_store_mod()
        _store_on = False
        if _ss is not None:
            try:
                _store_on = bool(_ss.store_enabled() if hasattr(_ss, "store_enabled") else _ss.dir_enabled())
            except Exception:
                _store_on = False
        if _store_on:
            data = {}
            try:
                data = _ss.load_all()
                if not data and os.path.isfile(SESSION_FILE):
                    _mig = _ss.migrate_from_monolith(SESSION_FILE)
                    log("SESSION_DIR_STORE_V1 migrated=%s failed=%s%s" % (
                        _mig.get("saved"), _mig.get("failed"),
                        " already=1" if _mig.get("already") else ""), "info")
                    data = _ss.load_all()
            except Exception as _dse:
                log("SESSION_DIR_STORE_V1 load greska: %s" % str(_dse)[:120], "warn")
            for _dk in list(_SESS_DELETED):
                data.pop(_dk, None)
            for sid, msgs in (data or {}).items():
                d = deque(maxlen=HIST_MAX)
                for m in (msgs or [])[-HIST_MAX:]:
                    if isinstance(m, dict) and "role" in m:
                        d.append(m)
                if d:
                    SESSIONS[sid] = d
            log("SESSION_DIR_STORE_V1 ucitao %d sesija" % len(SESSIONS))
        elif os.path.exists(SESSION_FILE):
            try:
                data = json.load(open(SESSION_FILE, encoding="utf-8"))
            except Exception as _se:
                try:
                    os.replace(SESSION_FILE, SESSION_FILE + ".corrupt.%d" % int(time.time()))
                    log("SESSION_LOAD_CORRUPT_V1: renamed corrupt session file", "warn")
                except Exception:
                    pass
                return
            for _dk in list(_SESS_DELETED):
                if isinstance(data, dict):
                    data.pop(_dk, None)
            for sid, msgs in (data or {}).items():
                d = deque(maxlen=HIST_MAX)
                for m in (msgs or [])[-HIST_MAX:]:
                    if isinstance(m, dict) and "role" in m:
                        d.append(m)
                SESSIONS[sid] = d
            log("SESSION_PERSIST_V1 ucitao %d sesija" % len(SESSIONS))
    except Exception as e:
        log("sess_load greska: %s" % str(e)[:120], "error")
    _prune_state()
    try:
        _pd = _sess_prune()
        if _pd:
            log("SESS_PRUNE_V1: odbaceno %d starih sesija" % _pd)
    except Exception:
        pass
    _shares_load()


