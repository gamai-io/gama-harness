"""Extracted from gama_harness (gama_try_fast_git_commit); live harness context resolved at call time."""


def try_fast_git_commit(harness, text):
    """GIT_COMMIT_V1 (2026-11-27): "create branch X, commit with message Y" -> actually execute.

    Deterministic (git CLI), no model; returns proof: branch, commit hash, message, status.
    Does not do push/merge/rebase (that stays with the agent upon confirmation).
    """
    h = harness
    _TL_FAST = h._TL_FAST
    _re = h._re
    log = h.log
    os = h.os
    subprocess = h.subprocess
    if getattr(_TL_FAST, "off", None) is True:
        return None
    try:
        _t = str(text or "")
        if not _re.search(r"(?i)\bgit\b", _t):
            return None
        if not _re.search(r"(?i)(commit\w*|commituj|zabiljezi|snimi)", _t):
            return None
        if _re.search(r"(?i)(push|pull|merge|rebase|clone|tag|stash|revert|reset)", _t):
            return None
        if _re.search(r"(?i)(popravi|dodaj|dopuni|implementiraj|napi[sš]i|kreiraj|refaktor|preimenuj|"
                      r"pytest|testov|changelog|readme|dokument|funkcij|izdvoji|premjest)", _t):
            return None
        _mb = _re.search(r"(?i)(?:granu|grana|branch)\s+`?([A-Za-z0-9._/\-]{2,60})`?", _t)
        _mm = _re.search(r"(?i)(?:porukom|poruka|message|msg)\s*[:=]?\s*['\"`]([^'\"`]{2,200})['\"`]", _t)
        if not _mm:
            _mm = _re.search(r"(?i)(?:porukom|poruka|message)\s*[:=]?\s*([^\n]{2,120})$", _t.strip())
        if not _mb and not _mm:
            return None
        _proj = None
        for _cand in _re.findall(r"(/[^\s,;:()\[\]'\"]+)", _t):
            if os.path.isdir(_cand) and os.path.isdir(os.path.join(_cand, ".git")):
                _proj = _cand.rstrip("/")
                break
        if not _proj:
            return None
        _branch = _mb.group(1).strip() if _mb else ""
        _msg = (_mm.group(1).strip() if _mm else "").strip("'\"` ")
        _log = []
        if _branch:
            _cb = subprocess.run(["git", "-C", _proj, "rev-parse", "--abbrev-ref", "HEAD"],
                                 capture_output=True, text=True, timeout=20)
            if (_cb.stdout or "").strip() != _branch:
                _bc = subprocess.run(["git", "-C", _proj, "checkout", "-B", _branch],
                                     capture_output=True, text=True, timeout=30)
                _log.append("checkout -B %s rc=%s" % (_branch, _bc.returncode))
                if _bc.returncode != 0:
                    return {"ok": False, "say": "Git branch was not created:" + (_bc.stderr or "")[:300],
                            "steps": 1, "engine": "git_commit", "fastpath": "git_commit", "verified": False}
        if _msg:
            try:
                _h0 = (subprocess.run(["git", "-C", _proj, "rev-parse", "HEAD"],
                                      capture_output=True, text=True, timeout=20).stdout or "").strip()
            except Exception:
                _h0 = ""
            subprocess.run(["git", "-C", _proj, "add", "-A"], capture_output=True, text=True, timeout=30)
            _cm = subprocess.run(["git", "-C", _proj, "commit", "-m", _msg],
                                 capture_output=True, text=True, timeout=30)
            _log.append("commit rc=%s" % _cm.returncode)
            try:
                _h1 = (subprocess.run(["git", "-C", _proj, "rev-parse", "HEAD"],
                                      capture_output=True, text=True, timeout=20).stdout or "").strip()
            except Exception:
                _h1 = ""
            if (not _h1) or _h1 == _h0:
                log("GIT_COMMIT_V1: nema novog commita (nista za commit) -> delegiram agentu")
                return None
            _subj = (subprocess.run(["git", "-C", _proj, "log", "-1", "--format=%s"],
                                    capture_output=True, text=True, timeout=20).stdout or "").strip()
            if _msg not in _subj and _subj not in _msg:
                log("GIT_COMMIT_V1: poruka se ne poklapa (%s) -> delegiram agentu" % _subj[:40])
                return None
            if _cm.returncode != 0:
                return {"ok": False, "say": "Commit failed:" + ((_cm.stderr or _cm.stdout) or "")[:300],
                        "steps": 1, "engine": "git_commit", "fastpath": "git_commit", "verified": False}
        _br = (subprocess.run(["git", "-C", _proj, "rev-parse", "--abbrev-ref", "HEAD"],
                              capture_output=True, text=True, timeout=20).stdout or "").strip()
        _hl = (subprocess.run(["git", "-C", _proj, "log", "-1", "--format=%h %s"],
                              capture_output=True, text=True, timeout=20).stdout or "").strip()
        _st = (subprocess.run(["git", "-C", _proj, "status", "--porcelain"],
                              capture_output=True, text=True, timeout=20).stdout or "").strip()
        _say = "**Git izvrseno** — grana `%s`\n- commit: `%s`\n- status: %s\n- koraci: %s" % (
            _br, _hl[:90], ("cisto" if not _st else (_st.splitlines()[0][:80] + (" +%d" % (len(_st.splitlines()) - 1) if len(_st.splitlines()) > 1 else ""))), "; ".join(_log))
        log("GIT_COMMIT_V1: %s branch=%s commit=%s" % (_proj, _br, _hl[:40]))
        return {"ok": True, "say": _say, "steps": 1, "engine": "git_commit", "fastpath": "git_commit",
                "repo": _proj, "verified": True,
                "proof": {"verified": True, "checks": ["git checkout/commit", "git log"], "edited": [],
                          "note": "branch=%s commit=%s" % (_br, _hl[:40])}}
    except Exception as _gce:
        try:
            log("GIT_COMMIT_V1 greska: %s" % str(_gce)[:140])
        except Exception:
            pass
        return None


