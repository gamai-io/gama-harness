"""Extracted from gama_harness (_push_subs_update) into gama_core.integrations.push_subs_update; live harness context resolved at call time."""


def _push_subs_update(harness, mutate_fn):
    """PUSH_SSRF_GUARD_V1: atomic read-modify-write for subscriptions (no lost updates)."""
    h = harness
    _PUSH_LOCK = h._PUSH_LOCK
    _PUSH_SUBS_FILE = h._PUSH_SUBS_FILE
    json = h.json
    os = h.os
    try:
        with _PUSH_LOCK:
            _cur = []
            if os.path.isfile(_PUSH_SUBS_FILE):
                try:
                    with open(_PUSH_SUBS_FILE, "r", encoding="utf-8") as _f:
                        _d = json.load(_f)
                    if isinstance(_d, list):
                        _cur = _d
                except Exception:
                    _cur = []
            _new = mutate_fn(list(_cur))
            if _new is None:
                return None, []
            _new = list(_new)[:30]
            _tmp = _PUSH_SUBS_FILE + ".tmp"
            with open(_tmp, "w", encoding="utf-8") as _f:
                json.dump(_new, _f, ensure_ascii=False)
            try:
                os.chmod(_tmp, 0o600)
            except Exception:
                pass
            os.replace(_tmp, _PUSH_SUBS_FILE)
            return True, _new
    except Exception:
        return False, []

