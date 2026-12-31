"""Extracted from gama_harness (gama_try_fast_counts); live harness context resolved at call time."""


def try_fast_counts(harness, text):
    """COUNT_FP_V1 (2026-10-21, T2_sys M01/M06/M10): numbers from LIVE sources, not from the catalog.
    'how many tools' -> /health tools; 'sisters' -> /status; 'fastest' -> sisters_health.json (min ms)."""
    h = harness
    MCP_TOOLS = h.MCP_TOOLS
    PLUGINS = h.PLUGINS
    PLUGIN_TOOLS = h.PLUGIN_TOOLS
    TOOLS = h.TOOLS
    WORKDIR = h.WORKDIR
    _MCPM = h._MCPM
    _folda = h._folda
    _mcp_is_mgr = h._mcp_is_mgr
    _re = h._re
    brain_map = h.brain_map
    json = h.json
    os = h.os
    try:
        t = _folda(str(text or "").lower())
        if len(t) > 140:
            return None
        if _re.search(r"(?i)\b(bez\s+alata|no\s+tools?)\b", t) or t.count("?") > 1:
            return None
        if _re.search(r"(?i)(\.py\b|\.js\b|\.md\b|\bfajl\w*|\bfile\w*|\bfolder\w*|"
                      r"\bdirektorij\w*|/tmp/|workspace/|/opt/)", t):
            return None
        if _re.search(r"\bkoliko\b", t) and _re.search(r"\b(alata|alat|toolova|tool|tools)\b", t):
            _n = len(TOOLS) + len(MCP_TOOLS)
            _mt = _ma = 0
            try:
                _mg = _MCPM[0]
                if _mcp_is_mgr(_mg):
                    _st = _mg.status() or {}
                    _mt = len(_st)
                    _ma = sum(1 for _v in _st.values() if (_v or {}).get("alive"))
            except Exception:
                pass
            _say = "Imam **%d** alata (iz /health: %d native + %d MCP); MCP servera %d, zivih %d." % (
                _n, len(TOOLS), len(MCP_TOOLS), _mt, _ma)
            try:
                _pn = len(PLUGINS)
                _pt = len(PLUGIN_TOOLS)
                _say += " Pluginova %d (%d alata)." % (_pn, _pt)
            except Exception:
                pass
            return {"ok": True, "steps": 1, "fastpath": "count_tools", "engine": "health",
                    "say": _say,
                    "trajectory": [{"tool": "health", "args": {}, "ok": True}]}
        if _re.search(r"\bkoliko\b", t) and _re.search(r"\bmcp\b|\bservera\b|\bserver\w*\b", t) and not _re.search(r"\b(ram|memorij\w*|cpu|procesor|disk|swap|gpu|vram)\b", t):
            _mt = _ma = 0
            try:
                _mg = _MCPM[0]
                if _mcp_is_mgr(_mg):
                    _st = _mg.status() or {}
                    _mt = len(_st)
                    _ma = sum(1 for _v in _st.values() if (_v or {}).get("alive"))
            except Exception:
                pass
            return {"ok": True, "steps": 1, "fastpath": "count_mcp", "engine": "health",
                    "say": "MCP servera: **%d**, zivih: **%d/%d**." % (_mt, _ma, _mt),
                    "trajectory": [{"tool": "health", "args": {}, "ok": True}]}
        if _re.search(r"\bkoliko\b", t) and _re.search(r"\bplugin\w*\b", t):
            try:
                _pn, _pt = len(PLUGINS), len(PLUGIN_TOOLS)
            except Exception:
                _pn, _pt = 0, 0
            return {"ok": True, "steps": 1, "fastpath": "count_plugins", "engine": "health",
                    "say": "Plugins: **%d** (%d tools)." % (_pn, _pt),
                    "trajectory": [{"tool": "health", "args": {}, "ok": True}]}
        if _re.search(r"\b(koliko|koliko\s+ima|koje|lista|listu|najbrz\w*)\b", t) and \
           _re.search(r"\bsestr\w*\b|\bsister\w*\b", t):
            _bm = brain_map() or {}
            _sis = [n for n, v in (_bm.get("sisters") or {}).items() if v]
            _say = "Sestre (iz /status): **%d** — %s." % (len(_sis), ", ".join(_sis) or "nijedna")
            if "najbrz" in t:
                try:
                    with open(os.path.join(WORKDIR, "sisters_health.json"), encoding="utf-8") as _f:
                        _sh = json.load(_f) or {}
                    _okr = [x for x in (_sh.get("results") or []) if isinstance(x, dict) and x.get("ok") and x.get("ms") is not None]
                    if _okr:
                        _best = min(_okr, key=lambda x: float(x.get("ms") or 1e12))
                        _say += " Najbrza po mjerenju (sisters_health.json): **%s** (%s ms, %s)." % (
                            _best.get("name"), _best.get("ms"), _sh.get("ts", ""))
                    else:
                        _say += " Nema mjerenja u sisters_health.json."
                except Exception:
                    _say += " Nema sisters_health.json (nema mjerenja)."
            return {"ok": True, "steps": 1, "fastpath": "count_sisters", "engine": "status",
                    "say": _say, "trajectory": [{"tool": "status", "args": {}, "ok": True}]}
        return None
    except Exception:
        return None


