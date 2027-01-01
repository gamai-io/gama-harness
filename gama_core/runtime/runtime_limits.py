"""gama_runtime_limits.py — LIMITS_SNAPSHOT (extracted from monolith, SPLIT phase 2).

Returns effective limits from env with defaults, so the actual state is known from a single log.
"""

import json
import os


def _i(env, k, d):
    try:
        return int(float(env.get(k, d)))
    except Exception:
        try:
            return int(d)
        except Exception:
            return 0


def snapshot(env=None, subagent_timeout=None, sandbox_level=None):
    e = env or os.environ
    s = {
        "chat_timeout": _i(e, "GAMA_CHAT_TIMEOUT", 600),
        "chat_cap_biz": _i(e, "GAMA_CHAT_CAP_BIZ", 300),
        "chat_cap_code": _i(e, "GAMA_CHAT_CAP_CODE", 320),
        "chat_cap_full": _i(e, "GAMA_CHAT_CAP_FULL", 600),
        "agent_budget": _i(e, "GAMA_AGENT_BUDGET", 180),
        "agent_llm_timeout": _i(e, "GAMA_AGENT_LLM_TIMEOUT", 90),
        "mcp_timeout": _i(e, "GAMA_MCP_TIMEOUT", 300),
        "tool_cache_ttl": _i(e, "GAMA_TOOL_CACHE_TTL", 25),
        "sid_cap_usd": 0.0,
        "fastpath_core_only": str(e.get("GAMA_FASTPATH_CORE_ONLY", "1")),
        "sandbox_level": sandbox_level or str(e.get("GAMA_SANDBOX_LEVEL", "workspace")),
        "shell_policy": str(e.get("GAMA_SHELL_POLICY", "1")),
        "tool_pick": str(e.get("GAMA_TOOL_PICK", "0")),
    }
    try:
        s["sid_cap_usd"] = float(e.get("GAMA_SID_CAP_USD", "0") or 0)
    except Exception:
        s["sid_cap_usd"] = 0.0
    if subagent_timeout is not None:
        s["subagent_timeout"] = subagent_timeout
    return s


def snapshot_json(env=None, subagent_timeout=None, sandbox_level=None):
    return json.dumps(snapshot(env, subagent_timeout, sandbox_level), sort_keys=True)
