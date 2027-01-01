"""Extracted from gama_harness (load_mcp_tools) into gama_core.tools.load_mcp_tools; live harness context resolved at call time."""


def load_mcp_tools(harness, force=False):
    h = harness
    CONFIG = h.CONFIG
    MCP_URL = h.MCP_URL
    _MCP_BACKOFF_S = h._MCP_BACKOFF_S
    _MCP_CACHE_F = h._MCP_CACHE_F
    _MCP_LAST_FAIL = h._MCP_LAST_FAIL
    _MCP_LOADED = h._MCP_LOADED
    _mcp_cache_read = h._mcp_cache_read
    json = h.json
    log = h.log
    os = h.os
    requests = h.requests
    time = h.time
    if _MCP_LOADED[0] and (not force):
        return h.MCP_TOOLS
    if not MCP_URL:
        _MCP_LOADED[0] = True
        return h.MCP_TOOLS
    if not force and _MCP_LAST_FAIL[0] and (time.time() - _MCP_LAST_FAIL[0] < _MCP_BACKOFF_S):
        if not h.MCP_TOOLS:
            _c = _mcp_cache_read()
            if _c:
                h.MCP_TOOLS = _c
                h.MCP_NAMES = set((x.get('function', {}).get('name') for x in _c))
        return h.MCP_TOOLS
    try:
        r = None
        for _att in range(3):
            try:
                r = requests.get(MCP_URL + '/tools', headers={'X-Token': str(os.environ.get('GAMA_HC_TOKEN') or CONFIG.get('hc_tok') or '')}, timeout=15)
                break
            except Exception:
                if _att < 2:
                    time.sleep(2)
        if r is None:
            raise RuntimeError('MCP :8079 nedostupan posle 3 pokusaja')
        tools = (r.json() or {}).get('tools') or []
        conv = []
        for t in tools:
            nm = t.get('name')
            if not nm:
                continue
            conv.append({'type': 'function', 'function': {'name': nm, 'description': (t.get('description') or '')[:300], 'parameters': t.get('inputSchema') or {'type': 'object', 'properties': {}}}})
        h.MCP_TOOLS = conv
        h.MCP_NAMES = set((x['function']['name'] for x in conv))
        if conv:
            _MCP_LOADED[0] = True
            try:
                with open(_MCP_CACHE_F, 'w') as _f:
                    json.dump(conv, _f)
            except Exception:
                pass
        else:
            log('MCP_CLIENT_V1: 0 alata (remote1 :8079?) - bez zakljucavanja, retry', 'error')
        log('MCP_CLIENT_V1 tools=%d: %s' % (len(conv), ','.join(sorted(h.MCP_NAMES))))
    except Exception as e:
        _MCP_LAST_FAIL[0] = time.time()
        if not h.MCP_TOOLS:
            _c = _mcp_cache_read()
            if _c:
                h.MCP_TOOLS = _c
                h.MCP_NAMES = set((x.get('function', {}).get('name') for x in _c))
                log('MCP_CACHE_V1: %d alata iz kesa (remote1 :8079 nedostupan, backoff %ds)' % (len(_c), _MCP_BACKOFF_S))
        log('MCP load greska: %s' % str(e)[:150], 'error')
    return h.MCP_TOOLS
