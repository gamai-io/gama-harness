"""Extracted from gama_harness (_apply_db_evidence) into gama_core.business.apply_db_evidence; live harness context resolved at call time."""


def _apply_db_evidence(harness, out):
    """EVIDENCE_V1: DB/SQL izvrsen -> verified:true, verified_by:'db'."""
    h = harness
    try:
        if not isinstance(out, dict):
            return out
        ev = out.get("evidence_sources") or []
        sql_ev = [e for e in ev if isinstance(e, dict) and e.get("type") == "sql"]
        if not sql_ev:
            return out
        eng = str(out.get("engine") or "").lower()
        fp = str(out.get("fastpath") or "").lower()
        db_fp = {"dbcount", "sql_count", "analytics", "cijena", "stock", "kupac", "baze",
                 "prodaja_sazetak", "eval_sql_example", "eval_sql_date"}
        if eng == "db" or fp in db_fp:
            if out.get("ok") is not False:
                out["verified"] = True
                out["verified_by"] = "db"
                v = out.get("verify") if isinstance(out.get("verify"), dict) else {}
                v["verdict"] = "confirmed"
                v["verified_by"] = "db"
                out["verify"] = v
            else:
                out["verified"] = False
        return out
    except Exception:
        return out

