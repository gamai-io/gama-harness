"""Extracted from gama_harness (_ponuda_resolve) into gama_core.business.ponuda_resolve; live harness context resolved at call time."""


def _ponuda_resolve(harness, text, ctx=""):
    """PONUDA_RESOLVE_V2: deterministic plan (customer + ALL items); None -> agent asks the user."""
    h = harness
    _ponuda_plan = h._ponuda_plan
    load_mcp_tools = h.load_mcp_tools
    log = h.log
    try:
        load_mcp_tools()
        _raw = (str(text or "") + ("\n" + str(ctx or "") if ctx else ""))
        p = _ponuda_plan(text, text, _raw)
        if not p.get("ok"):
            log("PONUDA_RESOLVE: %s" % str(p.get("err"))[:150])
            return None
        stav = "|".join("%s:%s" % (x["code"], x["qty"]) for x in p["items"])
        log("PONUDA_RESOLVE kupac=%s stavke=%s" % (p["kupac"]["naziv"], stav))
        return (p["kupac"]["naziv"], stav)
    except Exception as e:
        log("ponuda_resolve greska: %s" % str(e)[:150])
        return None

