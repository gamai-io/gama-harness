"""Extracted from gama_harness (gama_brain_map); live harness context resolved at call time."""


def brain_map(harness):
    """BRAIN_MAP_V1: jedna mapa UJEDINJENOG mozga — svi mozgovi/sestre/endpointi na jednom mjestu."""
    h = harness
    MCP_NAMES = h.MCP_NAMES
    PROV_ALLOWED = h.PROV_ALLOWED
    PROV_FAST = h.PROV_FAST
    _mcp_mgr = h._mcp_mgr
    _provider_list = h._provider_list
    import shutil as _sh
    out = {"ok": True, "ver": "BRAIN_MAP_V1"}
    _ALLOWED = PROV_ALLOWED
    _FAST = PROV_FAST
    try:
        pl = _provider_list("llm")
        out["providers_on"] = [p.get("name") for p in pl]
        out["chat_pool"] = [p.get("name") for p in pl if p.get("name") in _ALLOWED]
        out["tool_pool"] = [p.get("name") for p in pl if p.get("name") in _FAST and p.get("name") in _ALLOWED]
    except Exception as _e:
        out["prov_err"] = str(_e)[:120]
    out["sisters"] = {n: bool(_sh.which(n)) for n in ("opencode", "claude", "codex", "dsh", "openhands",
                     "gemini", "antigravity", "qwen", "kilo", "crush", "goose", "grok", "vertex-gen", "pi")}
    try:
        out["sisters"]["antigravity"] = bool(_sh.which("agy"))
    except Exception:
        pass
    out["endpoints"] = {"brain": "/brain", "mcp_list": "/mcp/tools", "mcp_call": "POST /mcp/call",
                        "servers": "/mcp/servers", "sister": "POST /sister", "research": "/research?q=",
                        "chat": "POST /chat"}
    out["motors"] = {"remote1": "http://127.0.0.1:8000", "vast": "http://127.0.0.1:18090",
                     "tool_motor_uses": "remote1-first (fallback vast)", "env": "GAMA_MOTOR_URLS"}
    out["local_models"] = {"vast_ollama": "http://127.0.0.1:11434", "remote1_ollama": "http://127.0.0.1:11434"}
    try:
        out["mcp"] = {"remote1_tools": len(MCP_NAMES), "stdio": len((_mcp_mgr().status() if _mcp_mgr() else {}) or {})}
    except Exception:
        pass
    # BRAINS_V1: svi mozgovi na jednom mjestu (cloud pool + motori + lokalni modeli + CLI agenti + harnessi)
    out["brains"] = {
        "cloud_pool": out.get("chat_pool") or [],
        "motors": {"motor :8000": "remote1-first (agregator)", "litellm :4000": "gateway (trosak/budzet/fallback)",
                   "vertex :8084": "GCP gemini-3.8-flash", "browser :8790": "chatgpt/gemini/perplexity"},
        "local_ollama": {
            "vast": ["gama-agent:latest", "qwen3.8:27b", "qwen3-vl:8b", "local-4b:latest", "huihui_ai/qwen3-abliterated:30b",
                     "qwen2.5vl:7b", "minicpm-v", "qwen2.5:3b", "mxbai-embed-large", "nomic-embed-text"],
            "remote1": ["qwen3-embedding:0.6b", "nomic-embed-text-v2-moe", "qwen2.5:1.5b", "qwen3:0.6b"]},
        "cli_agents": {"opencode": "localnode", "claude": "localnode", "codex": "localnode", "dsh": "localnode",
                       "gemini": "localnode", "goose": "localnode", "openhands": "localnode",
                       "qwen": "localnode", "kilo": "localnode", "crush": "localnode", "grok": "localnode",
                       "vertex-gen": "localnode (Vertex AI preko gama-vm)",
                       "pi": "localnode (deepseek-flash) + vast (ollama qwen2.5:3b)"},
        "harnesses": {"localnode:7125": "GLAVNI (agent loop, gateway, sisters)", "remote1:8069": "full harness",
                      "remote1:8055": "gamacode-v2", "vast:7125": "vast harness"},
    }
    return out


