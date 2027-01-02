"""HTTP route allowlist frozensets extracted from gama_harness.py (2027-01-01)."""

GET_KNOWN = frozenset({"/admin/system", "/steer", "/session/queue", "/ui/tabs", "/bgjobs", "/push/vapid", "/trace", "/fastpaths", "/metrics/tools", "/metrics/runs", "/metrics/gate", "/metrics/behavior", "/jobs", "/job", "/grant", "/join", "/checkpoint", "/metrics/context", "/context/archive",
    "/stats", "/admin/panel", "/v1/models", "/v1/chat/completions", "/route",
    "/", "/health", "/ui", "/ui/rev", "/app", "/favicon.ico", "/manifest.json", "/manifest.webmanifest",
    "/icon-192.png", "/icon-512.png", "/icon-maskable-512.png", "/apple-touch-icon.png", "/sw.js", "/device/auth",
    "/download", "/dl", "/file/view", "/shot", "/eyes.mjpg", "/eyes/grid", "/eyes/ticket", "/stream", "/sse",
    "/introspect", "/hcflow", "/perception", "/capability", "/crystallize", "/usage",
    "/stop_status", "/stop", "/routing", "/intent", "/web", "/eyes/status", "/eyes", "/oko",
    "/resources", "/memory", "/mcp", "/status", "/mcp/tools", "/mcp/servers",
    "/mcp/resources", "/mcp/resource", "/mcp/prompts", "/mcp/prompt", "/mcp/skills", "/mcp/skill", "/brain",
    "/agents/status", "/agents/view", "/agents/wait", "/subagents/status", "/feedback/summary", "/models/health", "/metrics/voice",
    "/engines", "/catalog", "/mcp/stats", "/metrics", "/metrics/summary", "/research", "/sessions", "/session",
    "/session/events",
    "/session/files",
    "/sessions/search", "/files/search", "/files/list", "/update/check", "/update/status", "/repo/files", "/todos",
    "/gtl/stats", "/gtl/receipt", "/gtl/pubkey",
    "/session/export", "/session/tree", "/session/shares", "/schedule", "/plan",
    "/oc_sessions", "/oc_session", "/models", "/models/rich", "/tool-modes", "/repomap", "/checkpoints", "/metrics/agent", "/pending_edits",
    "/nodes", "/ruke", "/cvorovi", "/providers", "/pool", "/settings/providers", "/slash/list", "/skills/list", "/skills/get", "/memory/list", "/memory/get", "/memory/search", "/permissions", "/hooks", "/rules", "/changes", "/fleet/grid", "/dash", "/dash.js", "/dash.css",
    "/term/output", "/term/stream", "/min",
    "/cluster_api", "/legacy",
})


POST_KNOWN = frozenset({"/admin/system",
    "/grant", "/invite", "/settings/providers", "/fanout", "/ask", "/route", "/verify", "/mcp/call", "/mcp/batch", "/sister",
    "/code/api",
    "/checkpoint/clear", "/context/restore",
    "/mcp/cache/clear", "/upload", "/tts", "/stt", "/metrics/voice", "/eyes/ingest", "/stop", "/stop_clear",
    "/undo_edit", "/undo_turn", "/resume", "/steer", "/steer/remove", "/v1/chat/completions",
    "/session/model", "/btw", "/session/queue", "/ui/tabs", "/session/worktree", "/session/delete",
    "/push/subscribe", "/push/unsubscribe", "/push/test", "/ui/share-target", "/approve_edit", "/pending_edits", "/pending_edit",
    "/permissions/add", "/permissions/list", "/permissions/remove", "/permissions/rules",
    "/permissions/mode",  # PERMISSIONS_ALLOW_V1 + RULES_API + MODE_API
    "/update/apply",  # UPDATE_APPLY_V1
    "/subagents/cancel",  # SUBAGENT_CANCEL_V1
    "/process",  # PROCESS_API_V1
    "/checkpoint", "/rollback", "/orchestrate", "/chat", "/chat_stream", "/job", "/plugins", "/review", "/change/apply",
    "/stream/ticket", "/gtl/verify", "/gtl/rotate",
    "/session/share", "/session/share/revoke", "/session/rename", "/todos", "/approve", "/rewind",
    "/session/upload", "/session/files",
    "/feedback", "/term/open", "/term/input", "/term/close", "/term/resize", "/term/ticket",
    "/session/fork", "/session/import", "/file/save",
    "/message/edit", "/change/hunks",  # EDIT_RESEND_HTTP_V1 + HUNK_PREVIEW_HTTP_V1
    "/skills/create", "/skills/delete",  # SKILLS_ADMIN_HTTP_V1
    "/mcp/servers/enable", "/mcp/servers/disable", "/mcp/servers/restart",  # MCP_TOGGLE_HTTP_V1
    "/mcp/add", "/mcp/remove",  # MCP_REGISTRY_HTTP_V1
    "/memory/save", "/memory/delete",  # MEMORY_ADMIN_HTTP_V1
    "/schedule",  # SCHEDULE_API_V1
})
