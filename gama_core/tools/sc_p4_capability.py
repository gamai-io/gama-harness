"""Extracted from gama_harness (gama_sc_p4_capability); live harness context resolved at call time."""


def sc_p4_capability(harness, t, raw=None):
    h = harness
    PLUGINS = h.PLUGINS
    PLUGIN_TOOLS = h.PLUGIN_TOOLS
    _SC_P4_RE = h._SC_P4_RE
    _mcp_cfg_count = h._mcp_cfg_count
    _re = h._re
    _sc_load_facts = h._sc_load_facts
    list_models = h.list_models
    if _re.search(r"(?i)\b(bez\s+alata|no\s+tools?|bez\s+alat)\b", str(raw or t or "")):
        return None
    if not _SC_P4_RE.search(t):
        return None
    _facts = _sc_load_facts()
    if not isinstance(_facts, dict):
        return None
    _tools = _facts.get("tools") or {}
    _skills = _facts.get("skills") or {}
    _personas = _facts.get("personas") or {}
    _sav = _facts.get("savings") or {}
    _model = _facts.get("model") or {}
    _lat = _facts.get("latency") or {}
    _parts = []
    if _re.search(r"\b(?:alata|alate|alat|toolova|tool|plugin|mcp)\b", t):
        _parts.append("alata %s u katalogu (%s runtime šema, %s handlera)" % (
            _tools.get("catalog"), _tools.get("runtime_schema"), _tools.get("handlers")))
        if "plugin" in t:
            try:
                _parts.append("pluginova %d (%d alata)" % (len(PLUGINS), len(PLUGIN_TOOLS)))
            except Exception:
                pass
        if _re.search(r"\bmcp\b", t):
            try:
                _parts.append("MCP servera %d" % _mcp_cfg_count())
            except Exception:
                pass
    if _re.search(r"\bskill", t):
        _parts.append("skillova %s" % _skills.get("library"))
    if _re.search(r"\b(?:modela|modele|model)\b", t):
        try:
            _mc = int((list_models() or {}).get("count") or 0)
        except Exception:
            _mc = 0
        if _mc:
            _parts.append("modela %d" % _mc)
        if _model:
            _parts.append("tier accuracy %s (%s%%), ECE %.4f" % (
                _model.get("tier_accuracy"), _model.get("tier_accuracy_pct"), float(_model.get("ece_after") or 0.0)))
    if _re.search(r"\b(?:persona|agent|agente|agenata)\b", t):
        _parts.append("persona/agent profila %s" % _personas.get("count"))
    if _re.search(r"\bbenchmark|performanse\b", t):
        if _sav:
            _parts.append("live šema %s tokena (%.2f%% ušteda)" % (
                _sav.get("avg_schema_tokens_live"), float(_sav.get("saved_pct_live") or 0.0)))
        if _lat:
            _parts.append("L0 p50 %s ms" % _lat.get("l0_p50_ms"))
    if not _parts:
        return None
    _say = "Prema FACTS.json (%s): %s." % (_facts.get("generated_at") or "?", "; ".join(_parts))
    return {"say": _say, "facts": _facts, "source": "config/FACTS.json"}


