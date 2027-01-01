"""Extracted from gama_harness (gama_nt6_rss); live harness context resolved at call time."""


def nt6_rss(harness, args):
    """NATIVE_TOOLS_6_V1: RSS/Atom -> [{title, link, published, source}] (without external services)."""
    h = harness
    _nt6_fetch = h._nt6_fetch
    _nt6_xml_items = h._nt6_xml_items
    from datetime import datetime, timedelta
    _feeds = args.get("feeds") or []
    if isinstance(_feeds, str):
        _feeds = [_feeds]
    if not _feeds and args.get("url"):
        _feeds = [args.get("url")]
    if not isinstance(_feeds, list) or not _feeds:
        return {"ok": False, "err": "feeds[] ili url je obavezan"}
    _feeds = [str(x).strip() for x in _feeds if str(x).strip()][:3]
    try:
        _limit = max(1, min(30, int(args.get("limit") or 10)))
    except Exception:
        _limit = 10
    try:
        _since_h = max(1, min(24 * 30, int(args.get("since_hours") or 48)))
    except Exception:
        _since_h = 48
    _cut = datetime.utcnow() - timedelta(hours=_since_h)
    _items = []
    _errors = []
    for _u in _feeds:
        try:
            _final, _raw = _nt6_fetch(_u, timeout=10)
        except Exception as _e:
            _errors.append({"feed": _u, "err": str(_e)[:160]})
            continue
        _src = _final
        try:
            _txt = _raw.decode("utf-8")
        except Exception:
            _txt = _raw.decode("latin-1", "replace")
        _got = _nt6_xml_items(_txt, _src)
        if not _got:
            _errors.append({"feed": _u, "err": "no RSS/Atom items"})
        for _it in _got:
            _it["source"] = _src
            _items.append(_it)
    _keep = []
    for _it in _items:
        if _it.get("_dt") is not None and _it["_dt"] < _cut:
            continue
        _keep.append(_it)
    if not _keep:
        _keep = _items
    _keep.sort(key=lambda x: (x.get("_dt") is not None, x.get("_dt") or datetime.min), reverse=True)
    _out = []
    for _it in _keep[:_limit]:
        _out.append({"title": _it.get("title"), "link": _it.get("link"),
                     "published": _it.get("published"), "source": _it.get("source")})
    return {"ok": bool(_out), "count": len(_out), "items": _out,
            "errors": _errors, "since_hours": _since_h, "limit": _limit}


