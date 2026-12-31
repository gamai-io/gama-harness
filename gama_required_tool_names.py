"""Extracted from gama_harness (gama_required_tool_names); live harness context resolved at call time."""


def required_tool_names(harness, text):
    """REQUIRED_TOOLS_KEEP_V1: tools the user explicitly requested or that the domain
    hint/classifier requests must stay in the schema of that LLM call (CORE/SIG_JIT
    pruning must not drop them; live bug: 'Pozovi alat hc ...' -> hc disappeared from 16 schemas)."""
    h = harness
    TOOLS = h.TOOLS
    _intent_tool_hint = h._intent_tool_hint
    _re = h._re
    node_hits = h.node_hits
    try:
        t = str(text or "")
        tl = t.lower()
        known = set()
        for _t in (TOOLS or []):
            try:
                _n = str((_t.get("function") or {}).get("name") or _t.get("name") or "")
                if _n:
                    known.add(_n)
            except Exception:
                pass
        keep = set()
        for m in _re.finditer(r"(?i)\b(?:alat|tool|pozovi|koristi|preko|using|call)(?:\s+(?:alat|tool))?\s+[`'\"]*([a-z][a-z0-9_]{1,})", tl):
            if m.group(1) in known:
                keep.add(m.group(1))
        for m in _re.finditer(r"(?i)\b([a-z][a-z0-9_]{2,})\s*\(", tl):
            if m.group(1) in known:
                keep.add(m.group(1))
        for _n in ("memory_search", "memory_read", "memory_write", "agent_types", "subagent", "subagent_batch", "opencode_cli"):
            if _n in known:
                keep.add(_n)
        try:
            if _re.search(r"(?i)(\bmozak\b|\bbrain\b|memorij|sve ti je tamo|\blocal\b|cluster|\bremote1\b|cert\w*|opencode|subagent|podagent)", tl):
                for _n in ("memory_search", "memory_read", "memory_write", "hc", "fleet_status", "ssh", "subagent", "subagent_batch", "agent_types", "opencode_cli"):
                    if _n in known:
                        keep.add(_n)
            if _re.search(r"(?i)(pypi|phypi|pypistats|download\w*|skidan\w*|preuzimanj\w*)", tl):
                for _n in ("pypi_stats", "memory_search", "shell", "run"):
                    if _n in known:
                        keep.add(_n)
            if _re.search(r"(?i)(sqlite|\.db\b|query\.sql|\bcreate\s+table\b|\bselect\b|sql\b|summary\.json|merged\.json|answer\.json|result\.txt|obracun\.json|\.csv\b|\.tsv\b|\.log\b|izra[cč]unaj|izracunaj)", tl):
                for _n in ("run", "shell", "fs_read", "fs_write", "fs_edit", "fs_glob", "fs_grep", "sql", "sql_schema"):
                    if _n in known:
                        keep.add(_n)
        except Exception:
            pass
        try:
            if node_hits(t) or _re.search(r"(?i)\b(flot\w*|masin\w*|cvor\w*|racunar\w*|kompjuter\w*|screenshot|ekran\w*|prozor\w*|windows|inventory)\b", tl):
                for _n in ("hc", "fleet_status", "fleet_resources", "vision", "see"):
                    if _n in known:
                        keep.add(_n)
        except Exception:
            pass
        try:
            _hint = _intent_tool_hint(t)
            for _n in ("hc", "fleet_status", "fleet_resources", "fs_read", "fs_write", "fs_edit",
                       "fs_grep", "fs_glob", "run", "shell", "test_run", "web_search", "web_fetch",
                       "memory_search", "memory_write", "make_doc", "make_pdf", "make_xlsx",
                       "tool_search", "subagent", "screenshot", "see", "sql", "ssh", "pypi_stats"):
                if _n in _hint and _n in known:
                    keep.add(_n)
        except Exception:
            pass
        try:
            import gama_intent as _gi
            _it = str((_gi.classify(t) or {}).get("tool") or "")
            if _it in known:
                keep.add(_it)
        except Exception:
            pass
        return keep
    except Exception:
        return set()


