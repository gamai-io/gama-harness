"""Extracted from gama_harness (_cata_floor) into gama_core.business.cata_floor; live harness context resolved at call time."""


def _cata_floor(harness):
    """SUPERADMIN_FLOOR_V1: katastrofalno NE pada ni pod superadminom, osim izricitog env-a."""
    h = harness
    _cata_floor_policy = h._cata_floor_policy
    _superadmin = h._superadmin
    os = h.os
    try:
        _sa = _superadmin()
    except Exception:
        _sa = False
    return _cata_floor_policy(_sa, os.environ.get("GAMA_ALLOW_CATASTROPHIC", ""))

