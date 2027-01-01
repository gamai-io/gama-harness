"""Extracted from gama_harness (_review_target) into gama_core.validation.review_target; live harness context resolved at call time."""


def _review_target(harness, text):
    h = harness
    WORKDIR = h.WORKDIR
    _REVIEW_PATH_RE = h._REVIEW_PATH_RE
    _re = h._re
    _review_is_code_path = h._review_is_code_path
    _review_under_root = h._review_under_root
    os = h.os
    cands = []
    for m in _REVIEW_PATH_RE.finditer(str(text or "")):
        cands.append(m.group(1).strip().rstrip(".,;:)]}"))
    for c in cands:
        try:
            p = os.path.abspath(os.path.expanduser(c))
        except Exception:
            continue
        if os.path.exists(p) and _review_under_root(p) and _review_is_code_path(p):
            return p
    for c in cands:
        for base in (os.getcwd(), WORKDIR):
            p = os.path.abspath(os.path.join(base, os.path.basename(c)))
            if os.path.exists(p) and _review_under_root(p) and _review_is_code_path(p):
                return p
    if _re.search(r"(?:\brepo\b|projekat|projekt|folder|direktor|ovaj\s+kod)", str(text or ""), _re.I):
        p = os.path.abspath(os.getcwd())
        if os.path.isdir(p) and _review_under_root(p):
            return p
    return None

