"""Extracted from gama_harness (_register_domain_tools) into gama_core.tools.register_domain_tools; live harness context resolved at call time."""


def _register_domain_tools(harness):
    """Register existing handlers in the table (without moving code)."""
    h = harness
    _register_registry_pilot = h._register_registry_pilot
    kalkul = h.kalkul
    log = h.log
    make_pdf = h.make_pdf
    web_fetch = h.web_fetch
    zbroj = h.zbroj
    try:
        from gama_tools.registry import register as _r
        _r("zbroj", lambda a: zbroj(a.get("expr") or a.get("expression") or a.get("q") or ""))
        _r("calculator", lambda a: zbroj(a.get("expr") or a.get("expression") or a.get("q") or ""))
        _r("kalkul", lambda a: kalkul(a.get("cijena"), a.get("rabat"), a.get("pdv", 17),
                                     a.get("vpc"), a.get("cijena_sa_pdv")))
        _r("make_pdf", lambda a: make_pdf(a.get("title"), a.get("paras"), a.get("path") or a.get("docx"),
                                         a.get("cols"), a.get("rows"), a.get("table")))
        _r("web_fetch", lambda a: web_fetch(a.get("url") or a.get("q") or "", int(a.get("limit") or 6000)))
        _pilot_n = _register_registry_pilot()
        log("TOOL_REGISTRY_V1: %d alata u tabeli%s" % (
            __import__("gama_tools.registry", fromlist=["count"]).count(),
            (" (pilot %d ToolSpec)" % _pilot_n) if _pilot_n else ""))
    except Exception as e:
        try:
            log("TOOL_REGISTRY_V1 skip: %s" % str(e)[:100])
        except Exception:
            pass

