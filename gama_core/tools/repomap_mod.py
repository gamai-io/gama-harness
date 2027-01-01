"""Extracted from gama_harness (_repomap_mod) into gama_core.tools.repomap_mod; live harness context resolved at call time."""


def _repomap_mod(harness):
    h = harness
    WORKDIR = h.WORKDIR
    _RM = h._RM
    log = h.log
    os = h.os
    if _RM[0] is not None: return _RM[0]
    try:
        import importlib.util as _ilu
        _sp=_ilu.spec_from_file_location("gama_repomap", os.path.join(WORKDIR,"gama_repomap.py"))
        _m=_ilu.module_from_spec(_sp); _sp.loader.exec_module(_m); _RM[0]=_m
    except Exception as e:
        log("repomap load greska: %s"%str(e)[:120],"error"); _RM[0]=False
    return _RM[0]

