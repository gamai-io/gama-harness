"""Extracted from gama_harness (_push_subs_get) into gama_core.integrations.push_subs_get; live harness context resolved at call time."""


def _push_subs_get(harness):
    h = harness
    _PUSH_LOCK = h._PUSH_LOCK
    _PUSH_SUBS_FILE = h._PUSH_SUBS_FILE
    json = h.json
    os = h.os
    try:
        with _PUSH_LOCK:
            if not os.path.isfile(_PUSH_SUBS_FILE):
                return []
            with open(_PUSH_SUBS_FILE, "r", encoding="utf-8") as _f:
                _d = json.load(_f)
            return _d if isinstance(_d, list) else []
    except Exception:
        return []

