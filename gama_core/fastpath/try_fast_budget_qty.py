"""Extracted from gama_harness (try_fast_budget_qty) into gama_core.fastpath.try_fast_budget_qty; live harness context resolved at call time."""


def try_fast_budget_qty(harness, text):
    """BUDGET_QTY_V1: 'koliko komada XHD211 za budzet' -> SQL VPC + dijeljenje (0 LLM)."""
    h = harness
    _BUDGET_CTX = h._BUDGET_CTX
    _CUR_SID_V = h._CUR_SID_V
    _local_sql = h._local_sql
    _re = h._re
    try:
        t = str(text or "").strip()
        if not _re.search(r"(?i)(koliko\s+(?:\w+\s+){0,2}(komada|kom|komad)|koliko\s+(?:sada\s+)?(mozemo|mo[zž]emo))", t):
            return None
        _sid = str(_CUR_SID_V.get() or "")
        _b = (_BUDGET_CTX.get(_sid) or {}).get("km")
        if not _b:
            _m = _re.search(r"(?i)bud[zž]et\w*\s*(?:je|:)?\s*(\d[\d\.,]*)", t)
            if _m:
                _b = float(_m.group(1).replace(".", "").replace(",", "."))
        if not _b:
            return None
        _code = _re.search(r"\b([A-Za-z]{2,12}\s?\d{1,6})\b", str(text or ""))
        _sifra = (_code.group(1).replace(" ", "").upper() if _code else
                  str((_BUDGET_CTX.get(_sid) or {}).get("code") or ""))
        if not _sifra:
            return None
        _r = _local_sql("SELECT sifmat, nazivmat, vpc FROM mat WHERE sifmat = '%s'" % _sifra, "appdb")
        _rows = (_r or {}).get("rows") or []
        if not _rows:
            return None
        _row = _rows[0]
        if isinstance(_row, dict):
            _vpc = float(_row.get("vpc") or _row.get("VPC") or 0)
        else:
            _vpc = float(_row[2] or 0) if len(_row) >= 3 else 0.0
        if _vpc <= 0:
            return None
        _n = int(_b // _vpc)
        return {"ok": True, "say": "For budget **%.2f KM** and VPC **%.2f KM** (`%s`): **%d units** (%.2f KM, remaining %.2f KM)."
                                    % (_b, _vpc, _sifra, _n, _n * _vpc, _b - _n * _vpc),
                "steps": 1, "fastpath": "budget_qty", "trajectory": [{"tool": "sql", "ok": True}]}
    except Exception:
        return None

