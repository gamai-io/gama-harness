"""Extracted from gama_harness (_shell_cmd_writes) into gama_core.security.shell_cmd_writes; live harness context resolved at call time."""


def _shell_cmd_writes(harness, cmd):
    """SHELL_WRITE_DETECT_V1: actual write to a file; ignores 2>/dev/null and 2>&1."""
    h = harness
    _re = h._re
    re = h.re
    try:
        c = str(cmd or "")
        for _m in _re.finditer(r"(?:[0-9]?>>?|&>>?)\s*([^\s|&;]+)", c):
            _t = _m.group(1)
            if _t in ("/dev/null", "/dev/stderr", "/dev/stdout") or _t.startswith("&"):
                continue
            return True
        if _re.search(r"\btee\b|\bsed\s+-i\b", c):
            return True
        # SHELL_WRITE_DETECT_V2 (2026-12-15, live audit): curl -o / wget -O / cp / mv / python write
        for _cm in re.finditer(r"(?i)\b(?:curl|wget)\b[^\n;|&]*(?:(?:\s-o|\s--output)\s+([^\s;|&]+)|(?:\s-O\s))", c):
            _co = _cm.group(1)
            if _co and _co.strip("'\"") in ("/dev/null", "/dev/stdout", "/dev/stderr"):
                continue
            return True
        if _re.search(r"(?i)\b(?:cp|mv|install|touch|mkdir|ln|rm|truncate|dd)\s+", c):
            return True
        if _re.search(r"(?i)\b(?:python3?|node)\b[^\n;|&]*(?:write_text|write_bytes|writeFile|shutil\.(?:copy|move)|open\s*\([^)]*[\"'][wax])", c):
            return True
        if _re.search(r"(?i)\b(?:pip3?|npm|yarn|pnpm|apt-get|apt|dpkg)\s+(?:install|add|i)\b", c):
            return True
        # SHELL_WRITE_DETECT_V3 (2026-12-15, live audit E2): network HTTP write (curl POST/PUT/PATCH/DELETE,
        # --data/-d/--form, wget --post-data, python requests.post) is a WRITE and is blocked in read-only chat.
        if _re.search(r"(?i)\bcurl\b[^\n;|&]*(?:\s-X\s*(?:POST|PUT|PATCH|DELETE)\b|\s--request\s*(?:POST|PUT|PATCH|DELETE)\b|\s(?:--data(?:-raw|-binary|-urlencode)?|-d|-F|--form)\b)", c):
            return True
        if _re.search(r"(?i)\bwget\b[^\n;|&]*(?:--post-data|--post-file)\b", c):
            return True
        if _re.search(r"(?i)\b(?:python3?|node)\b[^\n]*(?:requests\.(?:post|put|patch|delete)|urllib\.request\.Request\s*\([^)]*data\s*=|fetch\s*\([^)]*method\s*:\s*['\"]?(?:POST|PUT|PATCH|DELETE)|method\s*:\s*['\"]?(?:POST|PUT|PATCH|DELETE))", c):
            return True
        return False
    except Exception:
        return False

