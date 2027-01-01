"""Extracted from gama_harness (_mail_draft_kupac) into gama_core.integrations.mail_draft_kupac; live harness context resolved at call time."""


def _mail_draft_kupac(harness, term):
    """Find the customer in customers (deterministic). Returns dict or None."""
    h = harness
    _folda = h._folda
    _local_sql = h._local_sql
    _mail_draft_kupac = h._mail_draft_kupac
    re = h.re
    if not term:
        return None
    try:
        t = str(term).strip().replace("'", "''")
        q = ("SELECT TOP 8 RTRIM(konto), RTRIM(naziv), RTRIM(mjesto), RTRIM(matbroj) FROM customers "
             "WHERE naziv LIKE '%%%s%%' COLLATE Latin1_General_CI_AI" % t)
        r = _local_sql(q, "appdb")
        rows = ((r or {}).get("rows") or []) if isinstance(r, dict) else []
        if not rows:
            first = re.split(r"\s+", str(term).strip())[0]
            if first and first != term:
                return _mail_draft_kupac(first)
            return None
        up = _folda(str(term).upper())
        pref = [x for x in rows if _folda(str(x[1]).upper()).startswith(up.split()[0])]
        pick = sorted(pref or rows, key=lambda x: len(str(x[1])))[0]
        return {"konto": str(pick[0]).strip(), "naziv": str(pick[1]).strip(),
                "mjesto": str(pick[2] or "").strip(), "matbroj": str(pick[3] or "").strip()}
    except Exception:
        return None

