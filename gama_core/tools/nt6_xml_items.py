"""Extracted from gama_harness (gama_nt6_xml_items); live harness context resolved at call time."""


def nt6_xml_items(harness, raw, source):
    """NATIVE_TOOLS_6_V1: RSS 2.0 <item> i Atom <entry> (namespace-safe)."""
    h = harness
    _nt6_epub = h._nt6_epub
    import xml.etree.ElementTree as _ET
    _out = []
    try:
        _root = _ET.fromstring(raw)
    except Exception:
        return _out
    for _el in _root.iter():
        _tag = str(_el.tag or "")
        if "}" in _tag:
            _tag = _tag.split("}", 1)[1]
        _tag = _tag.lower()
        if _tag not in ("item", "entry"):
            continue
        _d = {}
        for _ch in list(_el):
            _ct = str(_ch.tag or "")
            if "}" in _ct:
                _ct = _ct.split("}", 1)[1]
            _ct = _ct.lower()
            _txt = (_ch.text or "").strip()
            if _ct == "link":
                _href = _ch.get("href") if hasattr(_ch, "get") else None
                if _href:
                    _txt = str(_href).strip()
            if _ct and _txt and _ct not in _d:
                _d[_ct] = _txt
        _title = _d.get("title") or ""
        _link = _d.get("link") or _d.get("id") or _d.get("guid") or ""
        _pub = _d.get("pubdate") or _d.get("published") or _d.get("updated") or _d.get("date") or ""
        if not (_title or _link):
            continue
        _out.append({"title": _title[:300], "link": _link[:600], "published": _pub[:80],
                     "source": source, "_dt": _nt6_epub(_pub)})
    return _out


