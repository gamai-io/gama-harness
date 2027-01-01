"""Extracted from gama_harness (_slash_render_prompt) into gama_core.text.slash_render_prompt; live harness context resolved at call time."""


def _slash_render_prompt(harness, body, raw_args):
    """Expand command body placeholders: {{args}}, $ARGUMENTS, $1..$9."""
    h = harness
    re = h.re
    raw = str(raw_args or "")
    try:
        import shlex as _sh
        toks = _sh.split(raw)
    except Exception:
        toks = raw.split()

    def _rep(m):
        if m.group(1):
            return raw
        k = m.group(2)
        if k == "ARGUMENTS":
            return raw
        try:
            n = int(k)
        except Exception:
            return ""
        return toks[n - 1] if 1 <= n <= len(toks) else ""

    try:
        return re.sub(r"(\{\{args\}\})|\$(ARGUMENTS|\d+)", _rep, str(body or ""))
    except Exception:
        return str(body or "").replace("{{args}}", raw).replace("$ARGUMENTS", raw)

