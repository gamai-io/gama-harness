"""Extracted from gama_harness (try_fast_inventory) into gama_core.fastpath.try_fast_inventory; live harness context resolved at call time."""


def try_fast_inventory(harness, text):
    """INVENTORY_FP_V2: resources OR 'what is on <node> machine' / 'what is <node> for' -> hc inventory."""
    h = harness
    _NODE_ROLE = h._NODE_ROLE
    _fastpath_off = h._fastpath_off
    _re = h._re
    fleet_hc = h.fleet_hc
    log = h.log
    if _fastpath_off():
        return None
    try:
        _tl = str(text or "").lower()
        _inv = _re.search(r"\b(ram|memorij\w*|cpu|procesor|disk|inventory|resursi|specifikacij\w*)\b", _tl)
        _mq = (_re.search(r"\b(sta|\u0161ta|\u0161to|what)\b.{0,40}\b(ima|je|sadrzi|sadr\u017ei|radi)\b", _tl)
               and _re.search(r"\b(masin\w*|ma\u0161in\w*|racunar\w*|ra\u010dunar\w*|host\w*|cvor\w*|\u010dvor\w*)\b", _tl))
        _role = _re.search(r"\b(cemu|\u010demu)\b.{0,20}\b(sluzi|slu\u017ei)\b", _tl)
        if not (_inv or _mq or _role):
            return None
        _node = None
        for _c in ("workstation", "server", "nodeb", "kuca", "remote1", "nodel3", "localnode", "nodev2", "vast", "moto", "noderd"):
            if _re.search(r"\b%s\b" % _c, _tl):
                _node = _c; break
        if not _node:
            return None
        _r = fleet_hc(_node, "inventory", timeout=40)
        _o = (_r.get("out") if isinstance(_r, dict) else None)
        if not isinstance(_o, dict):
            _o = _r if isinstance(_r, dict) else {}
        if not _o.get("ok", (_r or {}).get("ok")):
            return {"ok": False, "say": "Unable to retrieve resources for %s: %s" % (_node, str((_r or {}).get("err") or _o.get("err") or "")[:160]), "steps": 1, "fastpath": "inventory", "trajectory": [{"tool": "hc", "args": {"host": _node, "cmd": "inventory"}, "ok": False}]}
        say = ("**%s (%s)**\n- RAM: **%s GB**\n- CPU: %s\n- Disk: %s GB slobodno / %s GB\n- OS: %s"
               % (_node, _o.get("host") or "-", _o.get("ram_gb") or "?", _o.get("cpu") or "?", _o.get("disk_free_gb") or "?", _o.get("disk_total_gb") or "?", _o.get("os") or "-"))
        if _NODE_ROLE.get(_node):
            say += "\n- Namjena: %s" % _NODE_ROLE[_node]
        return {"ok": True, "say": say, "steps": 1, "fastpath": "inventory",
                "trajectory": [{"tool": "hc", "args": {"host": _node, "cmd": "inventory"}, "ok": True}]}
    except Exception as e:
        log("INVENTORY_FP_V1 greska: %s" % str(e)[:140], "warn")
        return None

