"""Extracted from gama_harness (_sess_owners_load) into gama_core.sessions.sess_owners_load; live harness context resolved at call time."""


def _sess_owners_load(harness):
    h = harness
    SESS_OWNERS = h.SESS_OWNERS
    SESS_OWNERS_FILE = h.SESS_OWNERS_FILE
    SESS_OWNERS_LOCK = h.SESS_OWNERS_LOCK
    json = h.json
    log = h.log
    os = h.os
    try:
        if os.path.exists(SESS_OWNERS_FILE):
            with open(SESS_OWNERS_FILE, encoding="utf-8") as _f:
                _d = json.load(_f) or {}
            if isinstance(_d, dict):
                with SESS_OWNERS_LOCK:
                    SESS_OWNERS.update({str(k): v for k, v in _d.items() if isinstance(v, dict)})
    except Exception as _e:
        log("OWNERS_LOAD_FAIL: %s" % str(_e)[:160], "error")

