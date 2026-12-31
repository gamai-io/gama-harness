"""Extracted from gama_harness (gama_strip_jsonc); live harness context resolved at call time."""


def strip_jsonc(harness, s):
    """MODELS_MAP_JSONC_FIX (2026-11-11): remove // and /* */ comments from JSONC before
    json.loads, preserving strings (URLs with // remain untouched)."""
    h = harness
    if not s:
        return s
    out = []
    i, n = 0, len(s)
    in_str = False
    esc = False
    while i < n:
        ch = s[i]
        if in_str:
            out.append(ch)
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            i += 1
            continue
        if ch == '"':
            in_str = True
            out.append(ch)
            i += 1
            continue
        if ch == "/" and i + 1 < n:
            nx = s[i + 1]
            if nx == "/":
                i += 2
                while i < n and s[i] not in "\r\n":
                    i += 1
                continue
            if nx == "*":
                i += 2
                while i + 1 < n and not (s[i] == "*" and s[i + 1] == "/"):
                    i += 1
                i = min(n, i + 2)
                continue
        out.append(ch)
        i += 1
    return "".join(out)


