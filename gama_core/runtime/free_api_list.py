"""Extracted from gama_harness (free_api_list) into gama_core.runtime.free_api_list; live harness context resolved at call time."""


def free_api_list(harness, cat=None):
    h = harness
    _free_api = h._free_api
    m=_free_api()
    if not m: return {"ok":False,"err":"gama_free_api nedostupan"}
    cats={}
    for n,tup in m.CATALOG.items(): cats.setdefault(tup[0],[]).append(n)
    if cat: return {"ok":True,"kategorija":cat,"api":cats.get(cat,[])}
    return {"ok":True,"ukupno":len(m.CATALOG),"po_kategoriji":{k:len(v) for k,v in sorted(cats.items())}}

