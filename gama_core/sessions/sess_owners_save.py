"""Extracted from gama_harness (_sess_owners_save) into gama_core.sessions.sess_owners_save; live harness context resolved at call time."""


def _sess_owners_save(harness):
    h = harness
    SESS_OWNERS = h.SESS_OWNERS
    SESS_OWNERS_FILE = h.SESS_OWNERS_FILE
    SESS_OWNERS_LOCK = h.SESS_OWNERS_LOCK
    json = h.json
    log = h.log
    os = h.os
    threading = h.threading
    try:
        with SESS_OWNERS_LOCK:
            _d = dict(SESS_OWNERS)
            _tmp = "%s.%d.%d.tmp" % (SESS_OWNERS_FILE, os.getpid(), threading.get_ident())
            with open(_tmp, "w", encoding="utf-8") as _f:
                json.dump(_d, _f, ensure_ascii=False)
            try:
                os.chmod(_tmp, 0o600)
            except Exception:
                pass
            os.replace(_tmp, SESS_OWNERS_FILE)
    except Exception as _e:
        log("OWNERS_SAVE_FAIL: %s" % str(_e)[:160], "error")

