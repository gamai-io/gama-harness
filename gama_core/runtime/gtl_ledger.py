"""Extracted from gama_harness (_gtl_ledger) into gama_core.runtime.gtl_ledger; live harness context resolved at call time."""


def _gtl_ledger(harness):
    h = harness
    log = h.log
    if h._GTL_LEDGER is None:
        try:
            from gama_dsc.tool_receipt import LEDGER as _L
            h._GTL_LEDGER = _L
        except Exception as _e:
            log('GTL_RECEIPT_V1 init greska: %s' % str(_e)[:160], 'error')
    return h._GTL_LEDGER
