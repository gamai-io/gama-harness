"""Extracted from gama_harness (_shell_write_parse) into gama_core.security.shell_write_parse; live harness context resolved at call time."""


def _shell_write_parse(harness, cmd):
    """SHELL_WRITE_REDIRECT_V1: recognize a simple file write through the shell and return (path, content).

    Why: the model writes `echo 'x' > f.txt` / `printf ...` / `cat > f <<EOF` instead of fs_write, then
    loses 4-10 steps on quoting and checks. We redirect to a real write (diff, freeze, proof).
    """
    h = harness
    _re = h._re
    try:
        c = str(cmd or "").strip()
        if not c or len(c) > 20000:
            return None
        if _re.search(r"[;&]|\|\||>>|\$\(|`", c):
            return None
        m = _re.match(r"(?is)^cat\s*>\s*([\w./@+-]+)\s*<<\s*'?([A-Za-z_][\w]*)'?\s*\n(.*)\n\2\s*$", c)
        if m:
            return m.group(1), m.group(3) + "\n"
        m = _re.match(r"(?is)^(?:echo|printf)\s+(.+?)\s*>\s*([\w./@+-]+)\s*$", c)
        if not m:
            return None
        payload, path = m.group(1).strip(), m.group(2)
        # skini navodnike i interpretiraj \n
        if (payload.startswith("'") and payload.endswith("'")) or (payload.startswith('"') and payload.endswith('"')):
            payload = payload[1:-1]
        if "$" in payload:   # SHELL_WRITE_SAFE_V1: varijable/ekspanzija NE idu u fs_write
            return None
        payload = payload.replace("\\n", "\n").replace("\\t", "\t")
        if "\\" in payload:
            return None
        return path, payload + ("\n" if not payload.endswith("\n") else "")
    except Exception:
        return None

