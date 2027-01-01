"""Extracted from gama_harness (gama_sc_p3_status); live harness context resolved at call time."""


def sc_p3_status(harness, t, raw=None):
    h = harness
    _SC_P3_RE = h._SC_P3_RE
    _re = h._re
    _sc_load_facts = h._sc_load_facts
    _sc_node_pick = h._sc_node_pick
    fleet_status = h.fleet_status
    try_fast_vast_models = h.try_fast_vast_models
    if not _SC_P3_RE.search(t):
        return None
    if len(t) > 180:
        return None
    _subj = _sc_node_pick(t)
    if _re.search(r"\bmodel", t):
        _facts = _sc_load_facts()
        if not _facts:
            return None
        _m = _facts.get("model") or {}
        if not _m:
            return None
        _say = ("Model: tier accuracy %s (%s%%), ECE %.4f -> %.4f, kalibracija T=%s." % (
            _m.get("tier_accuracy") or "?", _m.get("tier_accuracy_pct") or "?",
            float(_m.get("ece_before") or 0.0), float(_m.get("ece_after") or 0.0),
            _m.get("calib_temp")))
        return {"say": _say, "source": "config/FACTS.json"}
    if _re.search(r"\b(?:vast|nodev2|gpu|vram)\b", t):
        try:
            _r = try_fast_vast_models(raw or t)
        except Exception:
            _r = None
        if isinstance(_r, dict) and _r.get("ok") and _r.get("say"):
            return {"say": _r.get("say"), "source": "vast_live"}
        return None
    if _re.search(r"\blocal\b", t):
        return None
    if _re.search(r"\b(?:sistem|system|ram|disk|cpu)\b", t) and not _subj:
        return None
    _fleetish = bool(_subj or _re.search(r"\b(?:flot|fleet|hc|sesij|cvor)\w*\b", t) or _re.search(r"\b(?:stanje|status)\b", t))
    if not _fleetish:
        return None
    try:
        _fs = fleet_status() or {}
    except Exception:
        return None
    _res = _fs.get("cvorovi") or _fs.get("results") or _fs.get("nodes") or {}
    if not isinstance(_res, dict) or not _res:
        return None
    _on = [_k for _k, _v in _res.items() if isinstance(_v, dict) and _v.get("ok")]
    _off = [_k for _k, _v in _res.items() if not (isinstance(_v, dict) and _v.get("ok"))]
    _say = "remote: %s/%s online: %s%s" % (
        _fs.get("online", len(_on)), _fs.get("ukupno", len(_res)), ", ".join(_on),
        ("  |  offline: " + ", ".join(_off)) if _off else "")
    if _subj and _subj in _res:
        _v = _res.get(_subj) or {}
        _say += "  |  %s: %s" % (_subj, "online" if _v.get("ok") else "offline")
    return {"say": _say, "online": _fs.get("online", len(_on)),
            "total": _fs.get("ukupno", len(_res)), "on": _on, "off": _off,
            "source": "fleet_status"}


