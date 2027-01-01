"""Extracted from gama_harness (_sc_rows_say) into gama_core.sessions.sc_rows_say; live harness context resolved at call time."""


def _sc_rows_say(harness, rows, prefix=""):
    h = harness
    if not rows:
        return (prefix + ": nema podataka.").strip()
    try:
        _parts = []
        for _row in rows[:5]:
            _parts.append(", ".join("%s=%s" % (_k, _row.get(_k)) for _k in list(_row.keys())[:8]))
        return ((prefix + ": ") if prefix else "") + " | ".join(_parts)
    except Exception:
        return (prefix + ": " + str(rows[:5])).strip()

