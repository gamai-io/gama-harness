"""Extracted from gama_harness (_trace_digest) into gama_core.runtime.trace_digest; live harness context resolved at call time."""


def _trace_digest(harness, out, limit_chars=1100):
    """TRACEBACK_DIGEST_V1: extract only the essentials from a Python traceback (exception + our file:line)."""
    h = harness
    _re = h._re
    try:
        t = str(out or "")
        if "Traceback (most recent call last)" not in t and "Error:" not in t and "Exception:" not in t:
            return ""
        lines = [x.rstrip() for x in t.splitlines()]
        exc = ""
        for x in reversed(lines[-40:]):
            if _re.match(r"^[A-Za-z_.]*(Error|Exception|Warning)\b.*:", x.strip()) or \
                    _re.match(r"^(SyntaxError|IndentationError|ModuleNotFoundError|ImportError|TypeError|"
                              r"ValueError|KeyError|AttributeError|NameError|FileNotFoundError)\b", x.strip()):
                exc = x.strip()[:220]
                break
        frames = []
        for x in lines[-60:]:
            m = _re.search(r'File "([^"]+)", line (\d+)', x)
            if m and "site-packages" not in m.group(1) and "/lib/python" not in m.group(1):
                frames.append("%s:%s" % (m.group(1), m.group(2)))
        frames = list(dict.fromkeys(frames))[-3:]
        if not exc and not frames:
            return ""
        parts = []
        if exc:
            parts.append("IZUZETAK: " + exc)
        if frames:
            parts.append("LOKACIJE: " + ", ".join(frames))
        return ("\n".join(parts))[:limit_chars]
    except Exception:
        return ""

