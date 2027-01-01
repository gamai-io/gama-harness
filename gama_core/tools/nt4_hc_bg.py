"""Extracted from gama_harness (gama_nt4_hc_bg); live harness context resolved at call time."""


def nt4_hc_bg(harness, args):
    """NATIVE_TOOLS_4_V1: HC WITHOUT stealing focus (uia_list/uiact/read_text/watch_text; NEVER focus/activate)."""
    h = harness
    _canon_node_name = h._canon_node_name
    _clear_gw_cache = h._clear_gw_cache
    _direct_hc_node = h._direct_hc_node
    _is_local_target = h._is_local_target
    _nt4_focus_title = h._nt4_focus_title
    _nt4_unwrap = h._nt4_unwrap
    fleet_hc = h.fleet_hc
    hc = h.hc
    _node = _canon_node_name(str(args.get("node") or "").strip())
    _act = str(args.get("action") or "").strip().lower()
    _target = str(args.get("target") or args.get("window") or "").strip()[:200]
    _text = str(args.get("text") or "")
    if not _node:
        return {"ok": False, "err": "node je obavezan"}
    if _act not in ("list", "read", "click", "type"):
        return {"ok": False, "err": "action must be list|read|click|type"}

    def _send(_cmd, _tmo=45, _raw=False):
        try:
            if _is_local_target(_node):
                return hc(_cmd, timeout=_tmo)
            if _raw:  # FOCUS_RAW_V1: "focus" goes RAW to :7100 (fleet_hc would turn it into a window activation!)
                _d = _direct_hc_node(_node, _cmd, timeout=_tmo)
                return _d if isinstance(_d, dict) else {"ok": False, "err": "focus nedostupan (direktni TCP)"}
            return fleet_hc(_node, _cmd, timeout=_tmo)
        except Exception as _e:
            return {"ok": False, "err": str(_e)[:160]}

    _fb = _nt4_unwrap(_send("focus", 20, True))
    _before = _nt4_focus_title(_fb)
    _r = {}
    if _act == "list":
        _r = _nt4_unwrap(_send("windows"))
    elif _act == "read":
        if not _target:
            return {"ok": False, "err": "read trazi target/window"}
        _r = _nt4_unwrap(_send("read_text " + _target))
        if not _r.get("ok") or "nepoznata komanda" in str(_r.get("err") or "").lower():
            _r2 = _nt4_unwrap(_send("watch_text " + _target))
            if _r2.get("ok"):
                _r = _r2
    elif _act == "click":
        if not _target:
            return {"ok": False, "err": "click trazi target (ime kontrole)"}
        _r = _nt4_unwrap(_send("uiact " + _target))
    else:  # type
        if not _target:
            return {"ok": False, "err": "type trazi target (ime kontrole)"}
        if not _text:
            return {"ok": False, "err": "type trazi text"}
        _txt = _text.replace("\r", " ").replace("\n", " ")[:2000]
        _r = _nt4_unwrap(_send("uia_set %s %s" % (_target, _txt)))
        _er = str(_r.get("err") or "").lower()
        if "nepoznata komanda" in _er or "unknown" in _er:
            return {"ok": False, "err": "uia_set is not supported on node (not using SendKeys)",
                    "node": _node, "focus_before": _before, "focus_changed": False}
    _fa = _nt4_unwrap(_send("focus", 20, True))
    _after = _nt4_focus_title(_fa)
    _changed = bool(_before and _after and _before != _after)
    try:
        _clear_gw_cache()
    except Exception:
        pass
    _out = {"ok": bool(_r.get("ok", True)) and not _r.get("err") and not _r.get("denied"), "node": _node,
            "action": _act, "result": _r, "focus_before": _before, "focus_after": _after,
            "focus_changed": _changed}
    if _r.get("err"):
        _out["err"] = _r.get("err")
    if _changed:
        _out["warning"] = "fokus se promijenio tokom akcije"
    return _out


