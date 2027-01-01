"""Extracted from gama_harness (_chat_sql_data_signal) into gama_core.business.chat_sql_data_signal; live harness context resolved at call time."""


def _chat_sql_data_signal(harness, text):
    """True when the query is obviously data from the database (turnover/customers/price + number/month/year/sql)."""
    h = harness
    _SQL_DATA_WORDS = h._SQL_DATA_WORDS
    _SQL_SCOPE_WORDS = h._SQL_SCOPE_WORDS
    _folda = h._folda
    try:
        t = _folda(str(text or "").lower())
        if not _SQL_DATA_WORDS.search(t):
            return False
        return bool(_SQL_SCOPE_WORDS.search(t))
    except Exception:
        return False

