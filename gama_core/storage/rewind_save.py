"""Extracted from gama_harness (_rewind_save) into gama_core.storage.rewind_save; live harness context resolved at call time."""


def _rewind_save(harness, sid, recs):
    h = harness
    _REWIND_DIR = h._REWIND_DIR
    _REWIND_MAX = h._REWIND_MAX
    _rewind_path = h._rewind_path
    json = h.json
    os = h.os
    threading = h.threading
    try:
        os.makedirs(_REWIND_DIR, exist_ok=True)
        _pth = _rewind_path(sid)
        _tmp = "%s.tmp.%d.%d" % (_pth, os.getpid(), threading.get_ident())
        with open(_tmp, "w", encoding="utf-8") as _fh:
            for _r in recs[-_REWIND_MAX:]:
                _fh.write(json.dumps(_r, ensure_ascii=False, default=str) + "\n")
        os.replace(_tmp, _pth)
        return True
    except Exception:
        return False

