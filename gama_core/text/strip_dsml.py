"""Extracted from gama_harness (_strip_dsml) into gama_core.text.strip_dsml; live harness context resolved at call time."""


def _strip_dsml(harness, s):
    """DSML_SCRUB_V1: ukloni DSML tool-call markup (uklj. pune znakove) iz teksta odgovora."""
    h = harness
    _re = h._re
    try:
        t = str(s or "")
    except Exception:
        return s
    t = _re.sub(r"(?is)<\s*tool_(?:use|call)s?\s*>.*?<\s*/\s*tool_(?:use|call)s?\s*>", "", t)
    t = _re.sub(r"(?is)<\s*tool_(?:use|call)s?\s*>.*$", "", t)
    if "DSML" not in t.upper():
        return t.strip()
    n = (t.replace(chr(0xFF5C), "|").replace(chr(0xFE31), "|").replace(chr(0xFFE8), "|")
          .replace(chr(0xFF1C), "<").replace(chr(0xFF1E), ">").replace(chr(0xFF0F), "/")
          .replace(chr(0x2044), "/").replace(chr(0x200B), ""))
    i = n.upper().find("DSML")
    if i != -1:
        j = n.rfind("<", 0, i)
        k = n.rfind(">")
        if k > i:
            n = n[:(j if j != -1 else i)] + n[k + 1:]
    keep = []
    for ln in n.splitlines():
        u = ln.upper()
        if ("DSML" in u) or ("INVOKE" in u) or ("PARAMETER NAME" in u):
            continue
        keep.append(ln)
    return "\n".join(keep).strip()

