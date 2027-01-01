"""Extracted from gama_harness (_ext_defs_refresh) into gama_core.tools.ext_defs_refresh; live harness context resolved at call time."""


def _ext_defs_refresh(harness):
    """osvjezi kes u pozadini (ne blokira upit)."""
    h = harness
    WORKDIR = h.WORKDIR
    _mcp_mgr = h._mcp_mgr
    json = h.json
    os = h.os
    time = h.time
    try:
        mm = _mcp_mgr()
        if not mm:
            return
        _w = time.time() + 25
        while time.time() < _w and (not mm.defs()):
            time.sleep(0.5)
        _have = set(h.MCP_NAMES) | set(((t.get('function') or {}).get('name') for t in h.TOOLS))
        _new = [d for d in mm.defs() if (d.get('function') or {}).get('name') not in _have]
        if len(_new) > 50:
            h._EXT_DEFS_CACHE = _new
            with open(os.path.join(WORKDIR, '_ext_defs_cache.json.tmp'), 'w', encoding='utf-8') as _fh2:
                json.dump(_new, _fh2, ensure_ascii=False)
            os.replace(os.path.join(WORKDIR, '_ext_defs_cache.json.tmp'), os.path.join(WORKDIR, '_ext_defs_cache.json'))
    except Exception:
        pass
