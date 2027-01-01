"""Extracted from gama_harness (_push_subs_set) into gama_core.integrations.push_subs_set; live harness context resolved at call time."""


def _push_subs_set(harness, subs):
    h = harness
    _PUSH_LOCK = h._PUSH_LOCK
    _PUSH_SUBS_FILE = h._PUSH_SUBS_FILE
    json = h.json
    os = h.os
    try:
        with _PUSH_LOCK:
            _tmp = _PUSH_SUBS_FILE + ".tmp"
            with open(_tmp, "w", encoding="utf-8") as _f:
                json.dump(list(subs or [])[:30], _f, ensure_ascii=False)
            try:
                os.chmod(_tmp, 0o600)
            except Exception:
                pass
            os.replace(_tmp, _PUSH_SUBS_FILE)
            return True
    except Exception:
        return False

