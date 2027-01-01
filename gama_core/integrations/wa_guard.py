"""Extracted from gama_harness (_wa_guard) into gama_core.integrations.wa_guard; live harness context resolved at call time."""


def _wa_guard(harness, number, sender=None):
    h = harness
    CONFIG = h.CONFIG
    _wa_num = h._wa_num
    d = _wa_num(number)
    if not d:
        return False, "neispravan broj"
    own = _wa_num(CONFIG.get("wa_owner") or "")
    if own and sender is not None and _wa_num(sender) != own:
        return False, "owner-gate: samo vlasnik salje"
    allow = [_wa_num(x) for x in (CONFIG.get("wa_allow") or [])]
    if allow and d not in allow:
        return False, "broj %s nije na whitelisti (wa_allow)" % d
    return True, d

