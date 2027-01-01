"""Extracted from gama_harness (_looks_bench_sid) into gama_core.runtime.looks_bench_sid; live harness context resolved at call time."""


def _looks_bench_sid(harness, sid, title=""):
    """BENCH_SID_HEURISTIC_V1: recognize benchmark sessions and those from before marking."""
    h = harness
    _re = h._re
    try:
        _s = str(sid or "")
        _t = str(title or "")
        if _re.match(r"(?i)^(pg|swe|hh|cg|pv2?|ch2|ch|g20|d5|c10|rt|bx|ui-stream|bench|sc|dseries|t\d+"
                     r"|reg|eval|evalpk|soak\d*|usim|stg|canary|audit|aud|typo|gp|iso|mlh|h3gate|adv|hp|ops"
                     r"|conc|human|hb|h2h|load|wc|swebench|after|int|sqlgate|reproshort\d*|aliascheck\d*"
                     r"|speedtest\d*|resumetest\d*|sisterstest\d*|sisterreview\d*|sisterquick\d*|logcheck\d*"
                     r"|speedcheck\d*|capcheck\d*|hooktest\d*|lspfast\d*|nocachetest\d*|avtest\d*)[-_]", _s):
            return True
        if _t.startswith(("U folderu /tmp/", "U repou /tmp/", "U praznom folderu /tmp/",
                          "U /tmp/", "u /tmp/", "U fold", "/tmp/")):
            return True
    except Exception:
        return False
    return False

