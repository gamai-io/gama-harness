"""Extracted from gama_harness (_workdir_target_allowed) into gama_core.security.workdir_target_allowed; live harness context resolved at call time."""


def _workdir_target_allowed(harness, target, root, txt):
    h = harness
    _cwd_effective = h._cwd_effective
    _re = h._re
    os = h.os
    try:
        _t = str(target or "").strip()
        if not _t:
            return True
        if _t.startswith(("/dev/", "/proc/", "/sys/")):
            return True
        if not os.path.isabs(_t):
            _t = os.path.join(_cwd_effective(), _t)
        _tp = os.path.realpath(_t)
        if not root:
            return True
        if _tp == root or _tp.startswith(root + os.sep):
            return True
        # allow explicit paths mentioned in user's prompt (e.g. task says create /tmp/eval/output.txt)
        for _ap in _re.findall(r"(/(?:[^\s`'\"<>|;]+))", str(txt or "")):
            _ap = _ap.rstrip(".,;:)]")
            if not _ap or len(_ap) < 2:
                continue
            try:
                _ar = os.path.realpath(_ap)
            except Exception:
                continue
            if _tp == _ar or _tp.startswith(_ar + os.sep):
                return True
        return False
    except Exception:
        return True

