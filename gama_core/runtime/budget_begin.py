"""Extracted from gama_harness (_budget_begin) into gama_core.runtime.budget_begin; live harness context resolved at call time."""


def _budget_begin(harness):
    """Reset brojaca za TEKUCI zahtjev (na pocetku obrade)."""
    h = harness
    _BUDGET_TLS = h._BUDGET_TLS
    try:
        _BUDGET_TLS.spent_usd = 0.0
        _BUDGET_TLS.tokens = 0
        _BUDGET_TLS.calls = 0
    except Exception:
        pass

