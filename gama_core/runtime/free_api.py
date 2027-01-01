"""Extracted from gama_harness (_free_api) into gama_core.runtime.free_api; live harness context resolved at call time."""


def _free_api(harness):
    h = harness
    WORKDIR = h.WORKDIR
    _FREE = h._FREE
    log = h.log
    os = h.os
    if _FREE[0] is not None: return _FREE[0]
    try:
        import importlib.util as _ilu
        _sp=_ilu.spec_from_file_location("gama_free_api", os.path.join(WORKDIR,"gama_free_api.py"))
        _m=_ilu.module_from_spec(_sp); _sp.loader.exec_module(_m); _FREE[0]=_m
    except Exception as e:
        log("free_api load greska: %s"%str(e)[:120],"error"); _FREE[0]=False
    return _FREE[0]

