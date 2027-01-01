"""Extracted from gama_harness (_managed_norm) into gama_core.security.managed_norm; live harness context resolved at call time."""


def _managed_norm(harness, data):
    h = harness
    def _lst(v):
        return [str(x) for x in (v or []) if str(x).strip()]
    if not isinstance(data, dict):
        raise ValueError("managed policy nije objekat")
    deny = data.get("deny") if isinstance(data.get("deny"), dict) else {}
    allow = data.get("allow") if isinstance(data.get("allow"), dict) else {}
    ask = data.get("ask") if isinstance(data.get("ask"), dict) else {}
    default = str(data.get("default") or "allow").strip().lower()
    if default not in ("allow", "ask", "deny"):
        default = "deny"
    return {
        "default": default,
        "deny_tools": _lst(deny.get("tools")),
        "deny_commands": _lst(deny.get("commands")),
        "allow_tools": _lst(allow.get("tools")),
        "ask_tools": _lst(ask.get("tools")),
        "ask_commands": _lst(ask.get("commands")),
    }

