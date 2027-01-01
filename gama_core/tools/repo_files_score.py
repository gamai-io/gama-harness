"""Extracted from gama_harness (_repo_files_score) into gama_core.tools.repo_files_score; live harness context resolved at call time."""


def _repo_files_score(harness, q, path, letters=None):
    """Fuzzy score (smaller = better). None = no match.

    0 name==q, 1 name starts with q, 2 name contains q, 3 path contains q,
    4/5 letters in order (subsequence) in name/path.
    `letters` = cached frozenset(letters) of the path -> we skip work for obvious misses.
    """
    h = harness
    if not q:
        return 0
    if letters is not None and not letters.issuperset(q):
        return None
    if q in path.lower():
        _nm = path.rsplit("/", 1)[-1].lower()
        if _nm == q:
            return 0
        if _nm.startswith(q):
            return 1
        if q in _nm:
            return 2
        return 3
    _nm = path.rsplit("/", 1)[-1].lower()
    _pl = path.lower()
    for _txt, _base in ((_nm, 4), (_pl, 5)):
        _j = 0
        for _ch in _txt:
            if _j < len(q) and _ch == q[_j]:
                _j += 1
        if _j == len(q):
            return _base
    return None

