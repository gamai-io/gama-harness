"""Extracted from gama_harness (try_fast_open_url) into gama_core.fastpath.try_fast_open_url; live harness context resolved at call time."""


def try_fast_open_url(harness, text):
    h = harness
    NODES = h.NODES
    NODE_ALIASES = h.NODE_ALIASES
    _fastpath_off = h._fastpath_off
    _re = h._re
    if _fastpath_off():
        return None
    """OPEN_URL_V1: 'otvori <sajt> na chrome/edge u <masina>' -> otvori URL u browseru na masini."""
    try:
        t = (text or "").lower()
        if not any(w in t for w in ("otvori", "otvor", "open", "idi na", "posjeti", "pokreni")):
            return None
        murl = _re.search(r'(https?://[^\s]+|(?:[a-z0-9][a-z0-9\-]*\.)+(?:ba|com|net|org|info|io|hr|rs|me|eu|de|co\.uk)(?:/[^\s]*)?)', t)
        if not murl:
            return None
        url = murl.group(1)
        if not url.startswith("http"):
            url = "https://" + url
        brow = "chrome"
        for b in ("chrome", "edge", "brave", "firefox", "opera"):
            if b in t:
                brow = b
                break
        node = None
        for n in NODES:
            if n in t or any(a in t for a in NODE_ALIASES.get(n, [])):
                node = n
                break
        if not node:
            return None
        return (node, brow, url)
    except Exception:
        return None

