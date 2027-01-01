"""Extracted from gama_harness (_tool_mode_catalog) into gama_core.tools.tool_mode_catalog; live harness context resolved at call time."""


def _tool_mode_catalog(harness, admin=False):
    h = harness
    _pub = [
        {"id": "lean", "label": "Lean (10+)", "public": True,
         "description": "10 core tools + keyword extras (max 14); anti-spam prompt; direct QA."},
        {"id": "general", "label": "General (30)", "public": True,
         "description": "30 general-purpose tools: files, shell, web, docs, memory, subagents."},
        {"id": "code", "label": "Code (30)", "public": True,
         "description": "30 coding tools: files, shell, tests, git, LSP, repomap, subagents."},
    ]
    if admin:
        _pub += [
            {"id": "max", "label": "Max (all, token)", "public": False,
             "description": "All available tools (owner/admin token only)."},
            {"id": "business", "label": "Business (token)", "public": False,
             "description": "SQL/CRM/documents/mail business tools (owner/admin token only)."},
            {"id": "cua", "label": "CUA (token)", "public": False,
             "description": "Desktop computer-use tools hc/screenshot/click/ocr (owner/admin token only)."},
        ]
    return _pub

