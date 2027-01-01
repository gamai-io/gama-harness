"""Extracted from gama_harness (gama_work_keep_restore); live harness context resolved at call time."""


def work_keep_restore(harness, sid, repo):
    """At the end: if the tree has no changes but there are saved versions, restore the newest."""
    h = harness
    _KEEP_DIR = h._KEEP_DIR
    log = h.log
    os = h.os
    subprocess = h.subprocess
    try:
        if not str(sid or "").startswith("swe-") or not repo:
            return 0
        _base = os.path.join(_KEEP_DIR, str(sid))
        if not os.path.isdir(_base):
            return 0
        _d = os.path.abspath(repo)
        _st = subprocess.run(["git", "status", "--porcelain"], cwd=_d, capture_output=True,
                             text=True, timeout=60).stdout.strip()
        if _st:
            return 0
        _sets = sorted([x for x in os.listdir(_base) if x.isdigit()], key=int, reverse=True)
        for _n in _sets:
            _dir = os.path.join(_base, _n)
            _files = [f for f in os.listdir(_dir) if f.endswith(".keep")]
            if not _files:
                continue
            _okn = 0
            for _f in _files[:8]:
                _rel = _f[:-5]
                # nadji putanju u repou po imenu
                _hit = ""
                for _root, _dirs, _fns in os.walk(_d):
                    _dirs[:] = [dd for dd in _dirs if dd not in (".git", ".venv", "venv", "node_modules", "__pycache__")]
                    if _rel in _fns:
                        _hit = os.path.join(_root, _rel)
                        break
                if not _hit:
                    continue
                try:
                    with open(os.path.join(_dir, _f), "rb") as _f1, open(_hit, "wb") as _f2:
                        _f2.write(_f1.read())
                    _okn += 1
                except Exception:
                    pass
            if _okn:
                log("WORK_KEEP_V1: vraceno %d fajlova iz backupa %s (drvo je bilo prazno)" % (_okn, _n))
                return _okn
    except Exception:
        pass
    return 0


