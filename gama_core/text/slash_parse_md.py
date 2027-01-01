"""Extracted from gama_harness (_slash_parse_md) into gama_core.text.slash_parse_md; live harness context resolved at call time."""


def _slash_parse_md(harness, raw):
    """Parse optional YAML-ish frontmatter + body for a custom slash command."""
    h = harness
    re = h.re
    raw = str(raw or "")
    desc, body = "", raw
    meta = {}
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n?(.*)$", raw, re.S)
    if m:
        fm, body = m.group(1), m.group(2)
        for line in fm.splitlines():
            if ":" not in line:
                continue
            k, v = line.split(":", 1)
            k = k.strip().lower().replace("_", "-")
            v = v.strip().strip("\"'")
            if k == "description":
                desc = v
            elif k in ("argument-hint", "args", "hint"):
                meta["argument_hint"] = v
            elif k == "model":
                meta["model"] = v[:120]
            elif k in ("allowed-tools", "tools"):
                meta["allowed-tools"] = v
    if not desc:
        for line in body.splitlines():
            if line.strip() and not line.strip().startswith("#"):
                desc = line.strip()[:160]
                break
    return desc, body.strip(), meta

