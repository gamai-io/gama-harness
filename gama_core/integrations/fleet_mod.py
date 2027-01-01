"""Extracted from gama_harness (_fleet_mod) into gama_core.integrations.fleet_mod; live harness context resolved at call time."""


def _fleet_mod(harness):
    h = harness
    WORKDIR = h.WORKDIR
    _FL = h._FL
    log = h.log
    os = h.os
    if _FL[0] is not None: return _FL[0]
    try:
        import importlib.util as _ilu
        _sp=_ilu.spec_from_file_location("gama_fleet", os.path.join(WORKDIR,"gama_fleet.py"))
        _m=_ilu.module_from_spec(_sp); _sp.loader.exec_module(_m); _FL[0]=_m
    except Exception as e:
        log("gama_fleet load greska: %s"%str(e)[:120],"error"); _FL[0]=False
    return _FL[0]

