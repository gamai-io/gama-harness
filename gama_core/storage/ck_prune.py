"""Extracted from gama_harness (_ck_prune) into gama_core.storage.ck_prune; live harness context resolved at call time."""


def _ck_prune(harness):
    h = harness
    _CK_MAX = h._CK_MAX
    _ck_dir = h._ck_dir
    os = h.os
    time = h.time
    try:
        _d = _ck_dir()
        _fs = [(_d + "/" + n, os.path.getmtime(_d + "/" + n)) for n in os.listdir(_d)
               if n.endswith(".json") and len(n) == 29 and all(c in "0123456789abcdef" for c in n[:-5])]
        try:  # CK_TMP_CLEAN_V1: occupied .tmp from interrupted writes
            for _n in os.listdir(_d):
                if _n.endswith(".tmp"):
                    _fp0 = os.path.join(_d, _n)
                    if (time.time() - os.path.getmtime(_fp0)) > 300:
                        os.remove(_fp0)
        except Exception:
            pass
        if len(_fs) <= _CK_MAX:
            return
        _fs.sort(key=lambda x: x[1])
        for _fp, _ in _fs[:len(_fs) - _CK_MAX]:
            try:
                os.remove(_fp)
            except Exception:
                pass
    except Exception:
        return

