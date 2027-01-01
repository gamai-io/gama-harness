"""Extracted from gama_harness (_fmt_uptime) into gama_core.text.fmt_uptime; live harness context resolved at call time."""


def _fmt_uptime(harness, seconds):
    _h = harness
    try:
        s = int(max(0, float(seconds)))
        d, s = divmod(s, 86400)
        h, s = divmod(s, 3600)
        m, s = divmod(s, 60)
        if d:
            return "%dd %dh %dm" % (d, h, m)
        if h:
            return "%dh %dm" % (h, m)
        return "%dm %ds" % (m, s)
    except Exception:
        return "?"

