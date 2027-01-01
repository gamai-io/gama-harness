"""Extracted from gama_harness (_dev_parse_diags) into gama_core.tools.dev_parse_diags; live harness context resolved at call time."""


def _dev_parse_diags(harness, text, tool=""):
    """NATIVE_TOOLS_7_V1: file:line[:col] i file(line,col) -> [{file,line,col,sev,msg,tool}]."""
    h = harness
    _DEV_DIAG_CAP = h._DEV_DIAG_CAP
    _DEV_DIAG_RE = h._DEV_DIAG_RE
    _DEV_DIAG_TSC = h._DEV_DIAG_TSC
    _re = h._re
    out, seen = [], set()
    for raw in str(text or "").splitlines():
        _l = raw.strip()
        if not _l or len(_l) > 600:
            continue
        m = _DEV_DIAG_TSC.match(_l) or _DEV_DIAG_RE.match(_l)
        if not m:
            continue
        d = m.groupdict()
        f = str(d.get("f") or "").strip()
        if not f or f.startswith(("File ", "At ", "Traceback", "During ")):
            continue
        if not (_re.search(r"[./\\]", f) or _re.search(r"\.\w{1,8}$", f)):
            continue
        try:
            ln = int(d.get("l"))
        except Exception:
            continue
        msg = str(d.get("m") or "").strip()[:400]
        key = (f, ln, d.get("c"), msg[:120])
        if key in seen:
            continue
        seen.add(key)
        sev = str(d.get("sev") or "").lower()
        if sev.startswith("e") or _re.match(r"^[EF]\d{2,4}\b", msg):
            sev = "error"
        elif sev.startswith("w"):
            sev = "warning"
        else:
            sev = "info"
        out.append({"file": f, "line": ln,
                    "col": int(d["c"]) if str(d.get("c") or "").isdigit() else None,
                    "sev": sev, "msg": msg, "tool": tool})
        if len(out) >= _DEV_DIAG_CAP:
            break
    return out

