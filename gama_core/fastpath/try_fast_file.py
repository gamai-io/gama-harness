"""Extracted from gama_harness (try_fast_file) into gama_core.fastpath.try_fast_file; live harness context resolved at call time."""


def try_fast_file(harness, text):
    h = harness
    NODES = h.NODES
    NODE_ALIASES = h.NODE_ALIASES
    _fastpath_off = h._fastpath_off
    _re = h._re
    node_hits = h.node_hits
    os = h.os
    if _fastpath_off():
        return None
    t = text if isinstance(text, str) else str(text)
    if len(t) > 300:
        return None
    tl = t.lower()
    paths = _re.findall(r'(?:[A-Za-z]:[\\/]|/)[^\s,]+', t)

    def node_after(preps):
        for p in preps:
            mm = _re.search(p + r'\s+([A-Za-z0-9_]+)', tl)
            if mm:
                tok = mm.group(1)
                for n in NODES:
                    if n == tok or tok in NODE_ALIASES.get(n, []):
                        return n
        return None

    if any(k in tl for k in ("prebaci", "prekopiraj", "kopiraj fajl", "copy file")) and paths:
        src_node = node_after([r'\bsa\b', r'\bod\b', r'\biz\b', r'\bwith\b']) or "kuca"
        dst_node = node_after([r'\bna\b']) or (node_hits(t)[-1] if node_hits(t) else None)
        if dst_node:
            return ("copy", src_node, paths[0], dst_node, (paths[1] if len(paths) > 1 else paths[0]))
    if any(k in tl for k in ("procitaj", "pročitaj", "prikazi sadrzaj", "prikaži sadržaj", "sadrzaj fajla")) and paths:
        n = node_hits(t)
        return ("get", (n[0] if n else ("localnode" if os.path.exists(paths[0]) else "kuca")), paths[0])
    if any(k in tl for k in ("izlistaj", "lista fajlova", "listaj fajlove", "popis fajlova")) and (paths or node_hits(t)):
        n = node_hits(t)
        return ("list", (n[0] if n else "kuca"), (paths[0] if paths else "."))
    return None

