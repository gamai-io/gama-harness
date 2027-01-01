"""Extracted from gama_harness (_conv_mem_forget_sid) into gama_core.memory.conv_mem_forget_sid; live harness context resolved at call time."""


def _conv_mem_forget_sid(harness, sid):
    h = harness
    _CONV_MEM_LOCK = h._CONV_MEM_LOCK
    _CONV_MEM_TURNS = h._CONV_MEM_TURNS
    _conv_mem_ensure = h._conv_mem_ensure
    _conv_mem_rewrite_locked = h._conv_mem_rewrite_locked
    try:
        _conv_mem_ensure()
        _sid = str(sid or "")
        with _CONV_MEM_LOCK:
            _ks = [k for k, v in _CONV_MEM_TURNS.items() if str(v.get("sid") or "") == _sid]
            for _k in _ks:
                _CONV_MEM_TURNS.pop(_k, None)
            if _ks:
                _conv_mem_rewrite_locked()
    except Exception:
        pass

