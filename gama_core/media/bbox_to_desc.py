"""Extracted from gama_harness (_bbox_to_desc) into gama_core.media.bbox_to_desc; live harness context resolved at call time."""


def _bbox_to_desc(harness, txt, w=None, h=None):
    """BBOX_TO_DESC_V1: our CUA model returns [{"bbox_2d":[x1,y1,x2,y2],"label":"..."}] ->
    a spatial description with positions (left/right, top/bottom) and size. Without any additional model."""
    _h = harness
    _re = _h._re
    try:
        items = []
        for m in _re.finditer(r"\{[^{}]*?\"bbox_2d\"\s*:\s*\[\s*([\d.]+)\s*,\s*([\d.]+)\s*,\s*([\d.]+)\s*,\s*([\d.]+)\s*\][^{}]*?\"label\"\s*:\s*\"([^\"]*)\"", str(txt)):
            x1, y1, x2, y2 = [float(m.group(i)) for i in (1, 2, 3, 4)]
            lbl = m.group(5).strip()
            cx, cy = (x1 + x2) / 2.0, (y1 + y2) / 2.0
            horiz = "lijevo" if cx < 333 else ("desno" if cx > 667 else "u sredini")
            vert = "gore" if cy < 333 else ("dolje" if cy > 667 else "")
            pos = (vert + " " + horiz).strip()
            items.append("%s (%s)" % (lbl, pos))
        if not items:
            return ""
        # LABEL_BS_V1: CUA model daje engleske labele -> osnovni prevod
        _tr = {"box": "pravougaonik", "rectangle": "pravougaonik", "square": "kvadrat", "circle": "krug",
               "text": "tekst", "red": "crveni", "blue": "plavi", "green": "zeleni", "yellow": "žuti",
               "black": "crni", "white": "bijeli", "gray": "sivi", "grey": "sivi", "orange": "narandžasti",
               "button": "dugme", "icon": "ikona", "image": "slika", "input": "polje za unos",
               "window": "prozor", "menu": "meni", "logo": "logo", "arrow": "strelica",
               "triangle": "trougao", "line": "linija", "checkbox": "kvačica"}
        items = [_re.sub(r"^([A-Za-z _-]+?)( \(|$)",
                         lambda mm: (_tr.get(mm.group(1).strip().lower(), mm.group(1).strip()) + mm.group(2)),
                         it) for it in items]
        return "Na slici: " + "; ".join(items[:8]) + "."
    except Exception:
        return ""

