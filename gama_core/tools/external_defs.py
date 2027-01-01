"""Extracted from gama_harness (_external_defs) into gama_core.tools.external_defs; live harness context resolved at call time."""


def _external_defs(harness):
    """EXT_MCP_DEFS_V1: kesiraj sheme EKSTERNIH MCP servera (serena/firecrawl/tavily/cognee/chrome...) za on-demand dodavanje."""
    h = harness
    TOOLS = h.TOOLS
    WORKDIR = h.WORKDIR
    _ext_defs_refresh = h._ext_defs_refresh
    _external_profile = h._external_profile
    _mcp_mgr = h._mcp_mgr
    json = h.json
    load_mcp_tools = h.load_mcp_tools
    os = h.os
    threading = h.threading
    time = h.time
    if _external_profile():
        return []
    if h._EXT_DEFS_CACHE:
        return h._EXT_DEFS_CACHE
    out = []
    _cf = os.path.join(WORKDIR, '_ext_defs_cache.json')
    try:
        if os.path.exists(_cf) and time.time() - os.path.getmtime(_cf) < 7 * 86400:
            _c = json.load(open(_cf, encoding='utf-8'))
            if isinstance(_c, list) and len(_c) > 50:
                h._EXT_DEFS_CACHE = _c
                threading.Thread(target=lambda: _ext_defs_refresh(), daemon=True).start()
                return _c
    except Exception:
        pass
    try:
        load_mcp_tools()
        have = set(h.MCP_NAMES) | set(((t.get('function') or {}).get('name') for t in TOOLS))
        mm = _mcp_mgr()
        _has_mcp_servers = bool(mm and getattr(mm, 'servers', None))
        if mm and _has_mcp_servers and (not mm.defs()):
            _w = time.time() + 25
            while time.time() < _w and (not mm.defs()):
                time.sleep(0.5)
        if mm:
            for d in mm.defs():
                n = (d.get('function') or {}).get('name')
                if n and n not in have:
                    out.append(d)
    except Exception:
        pass
    if out:
        h._EXT_DEFS_CACHE = out
        try:
            _tmp = _cf + '.tmp'
            with open(_tmp, 'w', encoding='utf-8') as _fh:
                json.dump(out, _fh, ensure_ascii=False)
            os.replace(_tmp, _cf)
        except Exception:
            pass
    return out
