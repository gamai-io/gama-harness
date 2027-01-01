"""Extracted from gama_harness (_doc_tool_gate) into gama_core.validation.doc_tool_gate; live harness context resolved at call time."""


def _doc_tool_gate(harness, name, args=None):
    """DOC_GATE_V1: blokiraj make_doc/docs za 'dokumentuj kod' / README / coding zadatke."""
    h = harness
    _doc_request_explicit = h._doc_request_explicit
    _folda = h._folda
    _get_cur_text_strict = h._get_cur_text_strict
    _re = h._re
    try:
        n = str(name or "").strip().lower()
        if n not in ("make_doc", "make_pdf", "make_xlsx", "doc", "docs"):
            return None
        ctx = _get_cur_text_strict()
        if not ctx.strip():
            return None  # outside /chat agent (MCP/CLI directly) we don't touch
        _t = _folda(str(ctx).lower())
        _fmt_doc = bool(_re.search(r"\b(docx|pdf|word|xlsx|excel)\b", _t))
        _code_intent = bool(_re.search(r"(funkcij|function|endpoint|pytest|\btest\b|app\.py|skript|script|refactor|\bbug\b|\bkod\b|\bcode\b|aplikacij|app\b|website|sajt|web\s*app)", _t))
        if _code_intent and not _fmt_doc and n in ("make_doc", "make_pdf", "make_xlsx", "doc", "docs"):
            return {"ok": False, "err": "DOC_GATE_V1: zadatak je coding (funkcija/test/endpoint) — dokument piši fs_write/file_put (markdown), ne make_doc.",
                    "denied": "doc_gate", "tool": n}
        if _doc_request_explicit(ctx):
            return None
        if n == "make_pdf" and "pdf" in _t:
            return None
        _kind = str((args or {}).get("kind") or "").strip().lower() if isinstance(args, dict) else ""
        return {"ok": False, "err": "DOC_GATE_V1: request is not an explicit document (docx/pdf/word/"
                                     "'napiši dokument'); za 'dokumentuj kod'/README koristi fs_write/file_put.",
                "denied": "doc_gate", "tool": n, "kind": _kind}
    except Exception:
        return None

