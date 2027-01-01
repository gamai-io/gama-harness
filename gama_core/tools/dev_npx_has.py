"""Extracted from gama_harness (_dev_npx_has) into gama_core.tools.dev_npx_has; live harness context resolved at call time."""


def _dev_npx_has(harness, mod):
    """NATIVE_TOOLS_7_V1: check (and cache) that npx --no-install can find package without network."""
    h = harness
    WORKDIR = h.WORKDIR
    _DEV_NPX = h._DEV_NPX
    _dev_missing = h._dev_missing
    _nt_run = h._nt_run
    if mod in _DEV_NPX:
        return _DEV_NPX[mod]
    try:
        _r = _nt_run(["npx", "--no-install", mod, "--version"], WORKDIR, 25)
        _ok = _r.get("rc") == 0 and not _dev_missing(_r.get("out") or "")
    except Exception:
        _ok = False
    _DEV_NPX[mod] = _ok
    return _ok

