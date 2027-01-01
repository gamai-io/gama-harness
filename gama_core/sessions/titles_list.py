"""Extracted from gama_harness (_titles_list) into gama_core.sessions.titles_list; live harness context resolved at call time."""


def _titles_list(harness, o):
    h = harness
    if isinstance(o, dict):
        t = o.get("titles") or [x.get("title") for x in (o.get("windows") or []) if isinstance(x, dict)]
    elif isinstance(o, list):
        t = [x.get("title") if isinstance(x, dict) else x for x in o]
    else:
        t = []
    return [str(x) for x in (t or []) if x]

