"""Extracted from gama_harness (gama_proj_from_text); live harness context resolved at call time."""


def proj_from_text(harness, text):
    r"""PROJ_FROM_TEXT_V1 (2026-11-28): extract the PROJECT from the user's text (git root or folder
    that exists) and remember it for the session. Then `run`/`shell`/`review_run` without an explicit cwd/repo
    work in that project (previously they fell back to the workspace).

    PATH_IN_TEXT_V2: paths may contain a SPACE and a colon (`workspace/C:/Users/.../Default Project`,
    `/tmp/gama sp/test:dir`). Instead of a naive split on `\\s` and `:`, we take a candidate from each `/`
    to the end of the line and shorten it AS MUCH AS POSSIBLE (the first existing folder wins)."""
    h = harness
    _nearest_git_root = h._nearest_git_root
    _re = h._re
    _sid_last_dir_set = h._sid_last_dir_set
    os = h.os
    try:
        _t = str(text or "")
        _BAD = {"/", "~", "/tmp", "/home", "/opt", "/usr", "/etc", "/var", "/srv", "/mnt", "/media",
                "workspace/C:", "/dev", "/proc", "/sys", "/run", "/bin", "/sbin", "/lib", "/lib64"}
        _cands = []
        for _q in _re.findall(r"[\"`]([^\"`\n]{3,200})[\"`]", _t)[:6]:
            _cands.append(_q.strip())
        for _m in _re.finditer(r"/(?=[^\s])", _t):
            _seg = _t[_m.start():_m.start() + 200].split("\n")[0]
            _ends = [len(_seg)]
            for _k, _ch in enumerate(_seg):
                if _ch in " \t,;)]?!":
                    _ends.append(_k)
                elif _ch == ":" and (_k + 1 >= len(_seg) or _seg[_k + 1] in " \t,;)]?!"):
                    _ends.append(_k)
            for _e in sorted(set(_ends), reverse=True)[:24]:
                _c = _seg[:_e].strip().rstrip(".,;:")
                if len(_c) > 3 and _c not in _cands:
                    _cands.append(_c)
        _seen = set()
        for _raw in _cands:
            if _raw in _seen:
                continue
            _seen.add(_raw)
            # PROJ_FROM_TEXT_SYS_SKIP_V1 (21.12.2026): /dev/null u komandama (2>/dev/null)
            # was interpreted as project /dev -> router blocked "write to /dev".
            if _raw.startswith(("/dev/", "/proc/", "/sys/", "/run/")) or _raw in ("/dev", "/proc", "/sys", "/run"):
                continue
            if not os.path.exists(_raw):
                continue
            _r = _nearest_git_root(_raw)
            if _r and _r not in _BAD:
                _sid_last_dir_set(os.path.join(_r, ".x"))
                return _r
            _d = _raw if os.path.isdir(_raw) else os.path.dirname(_raw)
            if _d and os.path.isdir(_d) and os.path.abspath(_d) not in _BAD:
                _sid_last_dir_set(os.path.join(_d, ".x"))
                return _d
    except Exception:
        pass
    return ""


