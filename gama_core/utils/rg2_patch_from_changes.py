"""Extracted from gama_harness (gama_rg2_patch_from_changes); live harness context resolved at call time."""


def rg2_patch_from_changes(harness, files):
    """Unified diff from the manifest (before/after copies) — no git dependency."""
    h = harness
    import difflib as _dl2
    _chunks = []
    for _f in (files or []):
        _p = str(_f.get("path") or "")
        if not _p:
            continue
        _rel = _p.lstrip("/")

        def _rd(_x):
            try:
                with open(str(_x), "rb") as _fh:
                    return _fh.read()
            except Exception:
                return b""
        _b = _rd(_f.get("before_path")) if _f.get("before_path") else b""
        _a = _rd(_f.get("after_path")) if _f.get("after_path") else b""
        if b"\x00" in _b or b"\x00" in _a:
            continue
        try:
            _bs = _b.decode("utf-8", "replace").splitlines()
            _as = _a.decode("utf-8", "replace").splitlines()
        except Exception:
            continue
        _body = list(_dl2.unified_diff(_bs, _as,
                                       fromfile=("a/" + _rel) if _f.get("existed") else "/dev/null",
                                       tofile="b/" + _rel, lineterm="", n=3))
        if not _body:
            continue
        _chunks.append("diff --git a/%s b/%s\n%s\n" % (_rel, _rel, "\n".join(_body)))
    return "".join(_chunks)


