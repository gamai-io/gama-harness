"""Extracted from gama_harness (_gama_fmt) into gama_core.text.gama_fmt; live harness context resolved at call time."""


def _gama_fmt(harness):
    h = harness
    WORKDIR = h.WORKDIR
    _FMT = h._FMT
    log = h.log
    os = h.os
    if _FMT[0] is None:
        try:
            import importlib.util as _ilu
            _sp = _ilu.spec_from_file_location("gama_fmt", os.path.join(WORKDIR, "gama_fmt.py"))
            _m = _ilu.module_from_spec(_sp)
            _sp.loader.exec_module(_m)
            _FMT[0] = _m
        except Exception as _e:
            log("gama_fmt load greska: %s" % str(_e)[:120], "warn")
            _FMT[0] = False
    return _FMT[0]

