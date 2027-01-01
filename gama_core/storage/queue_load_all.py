"""Extracted from gama_harness (_queue_load_all) into gama_core.storage.queue_load_all; live harness context resolved at call time."""


def _queue_load_all(harness):
    h = harness
    _QUEUE_FILE = h._QUEUE_FILE
    json = h.json
    os = h.os
    try:
        if os.path.isfile(_QUEUE_FILE):
            with open(_QUEUE_FILE, "r", encoding="utf-8") as _f:
                _d = json.load(_f)
            return _d if isinstance(_d, dict) else {}
    except Exception:
        pass
    return {}

