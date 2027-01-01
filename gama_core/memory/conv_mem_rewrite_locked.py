"""Extracted from gama_harness (_conv_mem_rewrite_locked) into gama_core.memory.conv_mem_rewrite_locked; live harness context resolved at call time."""


def _conv_mem_rewrite_locked(harness):
    h = harness
    _CONV_MEM_FILE = h._CONV_MEM_FILE
    _CONV_MEM_TURNS = h._CONV_MEM_TURNS
    json = h.json
    os = h.os
    threading = h.threading
    try:
        os.makedirs(os.path.dirname(_CONV_MEM_FILE) or ".", exist_ok=True)
        _tmp = _CONV_MEM_FILE + ".tmp.%d.%d" % (os.getpid(), threading.get_ident())
        with open(_tmp, "w", encoding="utf-8") as _f:
            for _it in sorted(_CONV_MEM_TURNS.values(), key=lambda x: (float(x.get("ts") or 0), int(x.get("seq") or 0))):
                _f.write(json.dumps(_it, ensure_ascii=False) + "\n")
        try:
            os.chmod(_tmp, 0o600)
        except Exception:
            pass
        os.replace(_tmp, _CONV_MEM_FILE)
    except Exception:
        pass

