"""Extracted from gama_harness (_queue_save_all) into gama_core.storage.queue_save_all; live harness context resolved at call time."""


def _queue_save_all(harness, d):
    h = harness
    _QUEUE_FILE = h._QUEUE_FILE
    json = h.json
    os = h.os
    try:
        _tmp = _QUEUE_FILE + ".tmp"
        with open(_tmp, "w", encoding="utf-8") as _f:
            json.dump(d, _f, ensure_ascii=False)
        try:
            os.chmod(_tmp, 0o600)
        except Exception:
            pass
        os.replace(_tmp, _QUEUE_FILE)
        return True
    except Exception:
        return False

