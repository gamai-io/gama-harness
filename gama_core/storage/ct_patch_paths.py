"""Extracted from gama_harness (_ct_patch_paths) into gama_core.storage.ct_patch_paths; live harness context resolved at call time."""


def _ct_patch_paths(harness, patch, repo):
    """APPLY_PATCH: extract target files from a unified diff (a/ b/ prefix, /dev/null = new file)."""
    h = harness
    _ct_safe_path = h._ct_safe_path
    os = h.os
    _out = []
    for _ln in str(patch or "").splitlines():
        _p = ""
        if _ln.startswith("+++ ") or _ln.startswith("--- "):
            _p = _ln[4:].strip().split("\t")[0].strip()
        elif _ln.startswith("diff --git "):
            _parts = _ln.split()
            if len(_parts) >= 4:
                _p = _parts[3][2:] if _parts[3].startswith("b/") else _parts[3]
        if not _p or _p == "/dev/null" or _p.startswith('"'):
            continue
        if _p.startswith("a/") or _p.startswith("b/"):
            _p = _p[2:]
        _rp = _ct_safe_path(os.path.join(repo, _p))
        if _rp and _rp not in _out:
            _out.append(_rp)
    return _out

