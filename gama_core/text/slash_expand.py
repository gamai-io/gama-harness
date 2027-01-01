"""Extracted from gama_harness (_slash_expand) into gama_core.text.slash_expand; live harness context resolved at call time."""


def _slash_expand(harness, text):
    h = harness
    _SLASH_NAMES = h._SLASH_NAMES
    _slash_files = h._slash_files
    _slash_render_prompt = h._slash_render_prompt
    s = str(text or "").strip()
    if not s.startswith("/") or len(s) < 2:
        return None
    head, _, rest = s.partition(" ")
    name = head[1:].strip()
    if not name or "/" in name or ".." in name or len(name) > 80:
        return None
    try:  # CRITICAL_SLASH_BUILTIN_V1 (2026-11-11): built-in commands do not expand from commands/*.md
        if name.lower() in _SLASH_NAMES or name.lower() in ("test", "agents", "commands", "memory", "init", "opencode"):
            return None
    except Exception:
        pass
    c = _slash_files().get(name)
    if not c:
        return None
    args = rest.strip()
    prompt = _slash_render_prompt(c.get("body") or "", args)
    out = {"name": name, "args": args, "prompt": prompt, "source": c.get("source") or ""}
    if c.get("model"):
        out["model"] = c["model"]
    if c.get("allowed_tools_list"):
        out["allowed_tools"] = c["allowed_tools_list"]
    return out

