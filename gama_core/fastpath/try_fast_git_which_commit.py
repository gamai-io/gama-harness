"""Extracted from gama_harness (gama_try_fast_git_which_commit); live harness context resolved at call time."""


def try_fast_git_which_commit(harness, text):
    """GIT_WHICH_COMMIT_V1 (2026-11-28): "which commit added/created <file>" -> ONE git command.

    Before: the agent spent 12 LLM calls and 6x `run` on this (up to 44 s). The answer is deterministic:
    `git log --diff-filter=A --format=%h%x09%s -- <file>` (last line = the commit that ADDED it).
    """
    h = harness
    _TL_FAST = h._TL_FAST
    _nearest_git_root = h._nearest_git_root
    _re = h._re
    _shq = h._shq
    _sid_last_dir_get = h._sid_last_dir_get
    log = h.log
    os = h.os
    subprocess = h.subprocess
    try:
        if getattr(_TL_FAST, "off", None) is True:
            return None
        _t = str(text or "")
        if len(_t) > 260:
            return None
        if not _re.search(r"(?i)(koji\s+(?:je\s+)?commit|koji\s+commit|ko\s+je\s+dodao|koji\s+je\s+dodao|"
                          r"kada\s+je\s+dodat|kad\s+je\s+dodat|u\s+kom\s+commitu)", _t):
            return None
        if _re.search(r"(?i)(napravi|napisi|napi\u0161i|kreiraj|dodaj\s|obri\u0161i|obrisi|preimenuj|"
                      r"refaktor|commitaj|pushaj|git\s+commit|git\s+push)", _t):
            return None
        _repo = ""
        for _cand in _re.findall(r"(/[^\s,;:()\[\]'\"]+)", _t):
            _r = _nearest_git_root(_cand)
            if _r:
                _repo = _r
                break
        if not _repo:
            _repo = _nearest_git_root(_sid_last_dir_get() or "")
        if not _repo:
            return None
        _files = [f for f in _re.findall(r"(/[^\s,;:()\[\]'\"]+\.[A-Za-z0-9]{1,6})", _t)
                  if os.path.isfile(f)]
        if not _files:
            _mnames = _re.findall(r"(?<![\w./-])([\w-]+\.[A-Za-z0-9]{1,6})(?![\w./-])", _t)
            for _nm in _mnames:
                _fp = os.path.join(_repo, _nm)
                if os.path.isfile(_fp):
                    _files = [_fp]
                    break
        if not _files:
            return None
        _fp = _files[0]
        _rel = os.path.relpath(_fp, _repo)
        _cmd = "git log --diff-filter=A --format=%h%x09%s -- " + _shq(_rel)
        _p = subprocess.run(_cmd, shell=True, cwd=_repo, capture_output=True, text=True, timeout=25)
        _lines = [ln.strip() for ln in (_p.stdout or "").splitlines() if ln.strip()]
        if _p.returncode != 0 or not _lines:
            return None
        _last = _lines[-1]
        if "\t" in _last:
            _h, _msg = _last.split("\t", 1)
        else:
            _h, _msg = _last.split(" ", 1) if " " in _last else (_last, "")
        _h, _msg = _h.strip(), _msg.strip()
        if not _h or not _msg:
            return None
        _say = ("**Commit `%s`** — poruka: \"%s\"\n\n"
                "Dokaz (rc=%s): `%s` u `%s`\n%s\n"
                % (_h, _msg, _p.returncode, _cmd.strip(), _repo, "\n".join(_lines[-6:])))
        return {"ok": True, "say": _say, "steps": 1, "engine": "git", "fastpath": "git_which_commit",
                "verified": True, "repo": _repo, "file": _rel, "commit": _h,
                "trajectory": [{"tool": "run", "args": {"cmd": _cmd.strip(), "cwd": _repo},
                                "ok": True, "out": "\n".join(_lines[-6:])}]}
    except Exception as _e:
        try:
            log("GIT_WHICH_COMMIT_V1 skip: %s" % str(_e)[:120])
        except Exception:
            pass
        return None


