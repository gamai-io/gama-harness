"""Extracted from gama_harness (_ct_index_write) into gama_core.storage.ct_index_write; live harness context resolved at call time."""


def _ct_index_write(harness, items):
    h = harness
    CHANGES_INDEX = h.CHANGES_INDEX
    _ct_base = h._ct_base
    json = h.json
    os = h.os
    threading = h.threading
    try:
        _ct_base()
        _tmp = "%s.tmp.%d.%d" % (CHANGES_INDEX, os.getpid(), threading.get_ident())
        with open(_tmp, "w", encoding="utf-8") as _f:
            json.dump(items, _f, ensure_ascii=False)
        os.replace(_tmp, CHANGES_INDEX)
        return True
    except Exception:
        return False

