"""Extracted from gama_harness (gama_lean_filter_tools); live harness context resolved at call time."""


def lean_filter_tools(harness, tools, text="", model=None):
    """SMALL_MODEL_LEAN_V2: keep only essential schemas (+ extras implied by the user text)."""
    h = harness
    _LEAN_BASE_TOOLS = h._LEAN_BASE_TOOLS
    _lean_tool_name = h._lean_tool_name
    _lean_tools_enabled = h._lean_tools_enabled
    _re = h._re
    os = h.os
    try:
        if model is not None and not _lean_tools_enabled(model):
            return tools
        if not isinstance(tools, list) or not tools:
            return tools
        _txt = str(text or "")
        _low = _txt.lower()
        _max = max(4, int(os.environ.get("GAMA_LEAN_MAX_TOOLS", "14") or 14))
        _want = list(_LEAN_BASE_TOOLS)
        def _add(*names):
            for _n in names:
                if _n not in _want:
                    _want.append(_n)
        if _re.search(r"(?i)\b(list|lista|izlistaj|folder|direktorij|ls|dir)\b", _low):
            _add("fs_list")
        if _re.search(r"(?i)\b(zapamti|zapamti|memorij|memorija|sjeti|pamti|remember|memory|zaboravi)\b", _low):
            _add("memory_search", "memory_write", "memory_read")
        if _re.search(r"(?i)\b(web|internet|online|search|pretra|google|http|https|www\.|url|link|vijest|news|weather|vrijeme|kurs|cijen|provjeri na|stranic)\b", _low):
            _add("web_search", "web_fetch")
        if _re.search(r"(?i)\b(sql|select|insert|update|delete|baza|database|tabela|table|upit|query|kveri|join|kupac|faktur|ponud|zalih|pdv|prodaj|racun)\b", _low):
            _add("sql", "sql_schema")
        if _re.search(r"(?i)\b(git|commit|branch|merge|rebase|diff|checkout)\b", _low):
            _add("git")
        if _re.search(r"(?i)\b(subagent|pod-?agent|podagent|delegiraj|paralelno|agent_types)\b", _low):
            _add("subagent", "subagent_batch", "subagent_status", "agent_types", "subagent_cancel")
        if _re.search(r"(?i)\b(browser|sajt|website|klik|screenshot|ekran|open page|otvori stranic)\b", _low):
            _add("browser")
        if _re.search(r"(?i)\b(pdf|docx|word|excel|xlsx|ppt|pptx|dokument|tabel)\b", _low):
            _add("office_edit", "make_pdf", "make_doc", "make_xlsx", "pdf_read", "xlsx_read", "docx_template")
        try:
            import re as _re_l
            for _t in tools:
                _n = _lean_tool_name(_t)
                if _n and len(_n) >= 4 and _re_l.search(r"(?<![A-Za-z0-9_])" + _re_l.escape(_n) + r"(?![A-Za-z0-9_])", _txt):
                    _add(_n)
        except Exception:
            pass
        _by = {}
        for _t in tools:
            _n = _lean_tool_name(_t)
            if _n and _n not in _by:
                _by[_n] = _t
        _out = []
        for _n in _want:
            if _n == "__SHELL__":
                _shn = "run" if "run" in _by else ("shell" if "shell" in _by else "")
                if _shn and _by[_shn] not in _out:
                    _out.append(_by[_shn])
                    if len(_out) >= _max:
                        break
                continue
            if _n in _by and _by[_n] not in _out:
                _out.append(_by[_n])
                if len(_out) >= _max:
                    break
        if not _out:
            return list(tools)[:_max]
        return _out
    except Exception:
        return tools


