"""Extracted from gama_harness (_memory_pack_build) into gama_core.memory.memory_pack_build; live harness context resolved at call time."""


def _memory_pack_build(harness, text, _pk, sid=None):
    h = harness
    _PACK_INFLIGHT = h._PACK_INFLIGHT
    _PACK_LOCK = h._PACK_LOCK
    _memory_pack_build_inner = h._memory_pack_build_inner
    log = h.log
    try:
        return _memory_pack_build_inner(text, _pk, sid)
    except Exception as _e:
        try:
            log("memory_pack greska: %s" % str(_e)[:140])
        except Exception:
            pass
        return ""
    finally:
        try:
            with _PACK_LOCK:
                _PACK_INFLIGHT.discard(_pk)
        except Exception:
            pass

