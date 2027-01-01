"""Extracted from gama_harness (_intent_needs_repo) into gama_core.agent.intent_needs_repo; live harness context resolved at call time."""


def _intent_needs_repo(harness, text=None, sid=None):
    h = harness
    _intent_get = h._intent_get
    _intent_plan = h._intent_plan
    _product_desktop = h._product_desktop
    _re = h._re
    try:
        if _product_desktop() and text and _re.search(
                r"(?i)(\.py\b|\.js\b|\.ts\b|\.go\b|\.rs\b|repo\b|fajl\b|file\b|folder|/|\bpopravi\b|\bfix\b|\bbug\b|test|login|kod\b|code\b|implement|funkcij|function|class|modul|module|skript|script)",
                str(text)):
            return True
        _p = _intent_plan(text=text, sid=sid) or _intent_get(sid)
        return True if not _p else bool(_p.get("needs_repo"))
    except Exception:
        return True

