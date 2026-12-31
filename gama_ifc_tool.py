"""Extracted from gama_harness (gama_ifc_tool); live harness context resolved at call time."""


def ifc_tool(harness, args):
    """ENG_IFC_V1: create/check IFC4 (ifcopenshell if present; otherwise a clear error, no fabrication)."""
    h = harness
    os = h.os
    try:
        _a = args or {}
        _act = str(_a.get("action") or "check").strip().lower()
        _p = str(_a.get("path") or "").strip()
        if not _p:
            return {"ok": False, "err": "missing path"}
        try:
            import ifcopenshell
            import ifcopenshell.api
        except Exception as e:
            return {"ok": False, "err": "ifcopenshell is not installed on harness (%s)."
                                        "Instaliraj: pip install ifcopenshell" % str(e)[:80], "path": _p}
        import ifcopenshell, ifcopenshell.api
        if _act == "create":
            _d = os.path.dirname(os.path.abspath(_p))
            if _d:
                os.makedirs(_d, exist_ok=True)
            f = ifcopenshell.file(schema="IFC4")
            proj = ifcopenshell.api.run("root.create_entity", f, ifc_class="IfcProject", name=str(_a.get("name") or "GAMA"))
            unit = ifcopenshell.api.run("unit.add_si_unit", f, unit_type="LENGTHUNIT")
            ifcopenshell.api.run("unit.assign_unit", f, units=[unit])
            ifcopenshell.api.run("context.add_context", f, context_type="Model")
            site = ifcopenshell.api.run("root.create_entity", f, ifc_class="IfcSite", name="Site")
            bld = ifcopenshell.api.run("root.create_entity", f, ifc_class="IfcBuilding", name="Building")
            st = ifcopenshell.api.run("root.create_entity", f, ifc_class="IfcBuildingStorey", name="Level 1")
            for child, parent in ((site, proj), (bld, site), (st, bld)):
                ifcopenshell.api.run("aggregate.assign_object", f, products=[child], relating_object=parent)
            f.write(_p)
            return {"ok": True, "path": _p, "size": os.path.getsize(_p), "schema": f.schema}
        f = ifcopenshell.open(_p)
        counts = {}
        for e in f.by_type("IfcRoot"):
            counts[e.is_a()] = counts.get(e.is_a(), 0) + 1
        res = {"ok": True, "path": _p, "schema": f.schema, "counts": counts}
        try:
            import ifcopenshell.validate
            errs = ifcopenshell.validate.validate(f, express_rules=True)
            res["valid"] = (len(errs) == 0)
            res["errors"] = [str(x)[:300] for x in errs[:10]]
        except Exception as e:
            res["validate_err"] = str(e)[:200]
        return res
    except Exception as e:
        return {"ok": False, "err": "ifc: %s" % str(e)[:250]}


