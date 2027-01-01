"""Extracted from gama_harness (_artikal_full) into gama_core.business.artikal_full; live harness context resolved at call time."""


def _artikal_full(harness, sif, limit=3):
    """ARTIKAL_FULL_V1 (ROUT-03/04): code -> (sifmat, nazivmat, vpc, mpc, jm, stanje).
    mpc = mat.mpc if it exists, otherwise vpc*1.17 (VAT 17%)."""
    h = harness
    _local_sql = h._local_sql
    _s = str(sif or "").strip().upper().replace("'", "")
    if not _s:
        return []
    _sel = ("SELECT TOP %d LTRIM(RTRIM(m.sifmat)), LTRIM(RTRIM(m.nazivmat)), m.vpc, m.mpc, LTRIM(RTRIM(m.jm)), "
            "ISNULL(SUM(z.kol),0) FROM mat m LEFT JOIN zal z ON LTRIM(RTRIM(z.sifmat))=LTRIM(RTRIM(m.sifmat)) "
            "WHERE UPPER(LTRIM(RTRIM(m.sifmat)))" % int(limit))
    _grp = " GROUP BY m.sifmat,m.nazivmat,m.vpc,m.mpc,m.jm"
    _rows = []
    for _cond in ("='%s'" % _s, " LIKE '%%%s%%'" % _s):
        r = _local_sql(_sel + _cond + _grp, "appdb")
        _rows = ((r or {}).get("rows") or []) if isinstance(r, dict) else []
        if _rows:
            break
    out = []
    for _rw in _rows:
        try:
            _vpc = float(_rw[2] or 0)
            _mpc0 = float(_rw[3]) if _rw[3] not in (None, "") else 0; _mpc = _mpc0 if (_vpc > 0 and 1.10 <= (_mpc0 / _vpc) <= 1.25) else round(_vpc * 1.17, 2)
            out.append((str(_rw[0]).strip(), str(_rw[1]).strip(), round(_vpc, 2), round(_mpc, 2),
                        str(_rw[4] or "").strip(), round(float(_rw[5] or 0), 3)))
        except Exception:
            continue
    return out

