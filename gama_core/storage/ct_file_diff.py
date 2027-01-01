"""Extracted from gama_harness (_ct_file_diff) into gama_core.storage.ct_file_diff; live harness context resolved at call time."""


def _ct_file_diff(harness, path, bp, ap, existed=True):
    h = harness
    import difflib as _dl
    def _rd(p):
        try:
            with open(str(p), "rb") as _f:
                return _f.read()
        except Exception:
            return b""
    _b = _rd(bp) if bp else b""
    _a = _rd(ap) if ap else b""
    if b"\x00" in _b or b"\x00" in _a:
        return "(binarni fajl: %d -> %d bajtova)" % (len(_b), len(_a))
    try:
        _bs = _b.decode("utf-8", "replace").splitlines()
        _as = _a.decode("utf-8", "replace").splitlines()
    except Exception:
        return "(ne mogu dekodirati sadrzaj)"
    _from = ("%s (prije)" % path) if existed else "/dev/null"
    _diff = list(_dl.unified_diff(_bs, _as, fromfile=_from, tofile="%s (poslije)" % path,
                                  lineterm="", n=3))
    if not _diff:
        return ""
    if len(_diff) > 500:
        _diff = _diff[:500] + ["... (skraceno; ukupno %d linija diffa)" % len(_diff)]
    return "\n".join(_diff)

