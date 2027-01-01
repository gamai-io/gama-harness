"""Extracted from gama_harness (_route_scope) into gama_core.llm.route_scope; live harness context resolved at call time."""


def _route_scope(harness, path, method="GET"):
    """MULTI_TOKEN_AUTH_V1 (2026-11-10): map (path, method) -> scope.

    read  : GET/HEAD/OPTIONS (except admin routes)
    chat  : POST /chat, /chat_stream, /v1/chat/completions, /btw, /stream, /stream/ticket
    write : POST /approve, /job, /change, /rewind and all other mutations
    admin : /stats, /admin, /tokens (and their subroutes)
    """
    h = harness
    _external_profile = h._external_profile
    p = str(path or "").split("?", 1)[0].strip().lower()
    m = str(method or "GET").upper()
    if m in ("GET", "HEAD", "OPTIONS"):
        if p in ("/stats", "/admin", "/admin/panel", "/admin/system", "/tokens", "/metrics") or p.startswith("/admin/") or p.startswith("/tokens/") or p.startswith("/metrics/") or p.startswith("/fleet/"):
            return "admin"
        return "read"
    if m in ("PUT", "DELETE", "PATCH"):
        return "write"
    if m == "POST":
        if _external_profile() and p in ("/term/open", "/term/input", "/term/close", "/term/resize",
                                         "/file/save", "/session/upload", "/session/import",
                                         "/plugins", "/mcp/call", "/mcp/batch"):
            return "admin"
        if p in ("/chat", "/chat_stream", "/v1/chat/completions", "/btw", "/stream", "/stream/ticket") or p.startswith("/stream/"):
            return "chat"
        # RBAC_APPROVALS_SCOPE_V1 (20.12.2026): approver role approves without write scope
        if p in ("/approve", "/approve_edit", "/pending_edits", "/pending_edit"):
            return "approvals"
        if p in ("/admin/system", "/invite", "/grant", "/plugins", "/settings/providers", "/mcp/cache/clear",
                 "/permissions/add", "/permissions/list", "/permissions/remove", "/permissions/rules",
                 "/permissions/mode",
                 "/sister", "/orchestrate", "/mcp/batch"):
            return "admin"
        return "write"
    return "read"

