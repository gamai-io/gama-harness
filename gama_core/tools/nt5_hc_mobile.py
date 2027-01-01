"""Extracted from gama_harness (gama_nt5_hc_mobile); live harness context resolved at call time."""


def nt5_hc_mobile(harness, args):
    """NATIVE_TOOLS_5_V1: Android via tablet HC daemon (list/open/tap/type/shot/notifications/back/home)."""
    h = harness
    _canon_node_name = h._canon_node_name
    _nt5_app_component = h._nt5_app_component
    _nt5_mobile_cmd = h._nt5_mobile_cmd
    _nt5_sha = h._nt5_sha
    _re = h._re
    os = h.os
    time = h.time
    import base64 as _b64
    _n = _canon_node_name(str(args.get("node") or "tablet").strip()) or "tablet"
    _act = str(args.get("action") or "").strip().lower()
    _app = str(args.get("app") or "").strip()
    _text = str(args.get("text") or "")
    if _act in ("apps", "list", "lista"):
        _r = _nt5_mobile_cmd(_n, "apps", 60)
        if not _r.get("ok"):
            return {"ok": False, "action": "list", "node": _n, "err": _r.get("err") or "apps nije uspio"}
        _raw = _r.get("apps") or ""
        _items = [x.replace("package:", "").strip() for x in str(_raw).replace("\r", "").split("\n") if x.strip()]
        return {"ok": True, "action": "list", "node": _n, "count": len(_items),
                "apps": _items, "ms": _r.get("ms")}
    if _act in ("open", "otvori"):
        _pkg, _comp = _nt5_app_component(_app)
        if not _comp:
            return {"ok": False, "action": "open", "node": _n,
                    "err": "app je obavezan (alias, paket ili komponenta pkg/.Act): %r" % _app[:80]}
        _r = _nt5_mobile_cmd(_n, "open:" + _comp, 60)
        time.sleep(0.9)
        _f = _nt5_mobile_cmd(_n, "focus", 20)
        return {"ok": bool(_r.get("ok")), "action": "open", "node": _n, "app": _pkg,
                "component": _comp, "out": _r.get("out"), "focus": str(_f.get("focus") or "")[:200],
                "err": _r.get("err") or "", "ms": _r.get("ms")}
    if _act in ("tap", "klik"):
        try:
            _x = int(args.get("x"))
            _y = int(args.get("y"))
        except Exception:
            return {"ok": False, "action": "tap", "node": _n, "err": "x i y (brojevi) su obavezni"}
        _r = _nt5_mobile_cmd(_n, "tap:%d %d" % (_x, _y), 60)
        return {"ok": bool(_r.get("ok")), "action": "tap", "node": _n, "x": _x, "y": _y,
                "out": _r.get("out"), "err": _r.get("err") or "", "ms": _r.get("ms")}
    if _act in ("type", "ukucaj"):
        if not _text:
            return {"ok": False, "action": "type", "node": _n, "err": "text is required"}
        _t = _text.replace("\r", " ").replace("\n", " ").replace(" ", "%s")
        _r = _nt5_mobile_cmd(_n, "type:" + _t, 60)
        return {"ok": bool(_r.get("ok")), "action": "type", "node": _n, "chars": len(_text),
                "out": _r.get("out"), "err": _r.get("err") or "", "ms": _r.get("ms")}
    if _act in ("shot", "screenshot", "slika"):
        _r = _nt5_mobile_cmd(_n, "screenshot", 120)
        _b = _r.get("png_b64") or ""
        if not _b:
            return {"ok": False, "action": "shot", "node": _n, "err": _r.get("err") or "no snapshot"}
        try:
            _dir = "/tmp"
            os.makedirs(_dir, exist_ok=True)
            _p = os.path.join(_dir, "mobile_%s_%s.png" % (_n, time.strftime("%Y%m%d_%H%M%S")))
            with open(_p, "wb") as _f:
                _f.write(_b64.b64decode(_b))
        except Exception as _e:
            return {"ok": False, "action": "shot", "node": _n, "err": "snimanje: %s" % str(_e)[:120]}
        return {"ok": True, "action": "shot", "node": _n, "path": _p,
                "bytes": os.path.getsize(_p), "sha256": _nt5_sha(_p),
                "black": os.path.getsize(_p) < 50000, "ms": _r.get("ms"),
                "url": "/download?path=%s" % _p, "file_marker": "[FILE: %s]" % _p}
    if _act in ("notifications", "notif", "obavijesti"):
        _w = 600
        try:
            _sz = _nt5_mobile_cmd(_n, "size", 20).get("size") or ""
            _m = _re.search(r"(\d+)x(\d+)", _sz)
            if _m:
                _w = int(_m.group(1))
        except Exception:
            pass
        _r = _nt5_mobile_cmd(_n, "swipe:%d 0 %d 1200" % (_w // 2, _w // 2), 60)
        time.sleep(0.6)
        _f = _nt5_mobile_cmd(_n, "focus", 20)
        return {"ok": bool(_r.get("ok")), "action": "notifications", "node": _n, "via": "swipe-shade",
                "focus": str(_f.get("focus") or "")[:200], "err": _r.get("err") or "", "ms": _r.get("ms")}
    if _act in ("back", "nazad"):
        _r = _nt5_mobile_cmd(_n, "back", 30)
        return {"ok": bool(_r.get("ok")), "action": "back", "node": _n, "out": _r.get("out"),
                "err": _r.get("err") or "", "ms": _r.get("ms")}
    if _act in ("home", "pocetna", "početna"):
        _r = _nt5_mobile_cmd(_n, "home", 30)
        return {"ok": bool(_r.get("ok")), "action": "home", "node": _n, "out": _r.get("out"),
                "err": _r.get("err") or "", "ms": _r.get("ms")}
    if _act in ("wake", "probudi"):
        _r = _nt5_mobile_cmd(_n, "wake", 30)
        return {"ok": bool(_r.get("ok")), "action": "wake", "node": _n, "out": _r.get("out"),
                "err": _r.get("err") or "", "ms": _r.get("ms")}
    return {"ok": False, "action": _act, "node": _n,
            "err": "action must be list|open|tap|type|shot|notifications|back|home|wake"}


