"""Extracted from gama_harness (gama_try_fast_git_summary); live harness context resolved at call time."""


def try_fast_git_summary(harness, text):
    """GIT_SUMMARY_V1 (2026-11-27): "what changed in <repo>" -> git status/numstat.

    Deterministic: tracked changes (+added/-removed), untracked files, branch and HEAD.
    Removes agent wandering around git commands and guarantees line numbers.
    """
    h = harness
    _TL_FAST = h._TL_FAST
    _re = h._re
    log = h.log
    os = h.os
    subprocess = h.subprocess
    time = h.time
    # DET_TOOL_NO_GATE_V1 (2026-11-27): these are real tools (rg/git), not regex guessing —
    # AGENT_FIRST gate was turning them off (proof: /chat engine=agent, 12 steps, even though rg has the answer).
    if getattr(_TL_FAST, "off", None) is True:
        return None
    try:
        _t = str(text or "")
        if not _re.search(r"(?i)\bgit\b", _t):
            return None
        if _re.search(r"(?i)(\blog\b|histor\w*|kada je|ko je|blame|revert|merge|rebase|stash|tag|"
                      r"push|pull|clone|checkout|switch|stage|granu|grana|branch|"
                      r"commit\w*|commituj|napravi commit|dodaj|ukloni|obrisi|obriši)", _t):
            return None
        if not _re.search(r"(?i)(promijen\w*|promen\w*|status|diff|izmjene|sta je novo|untracked|netrack)", _t):
            return None
        _proj = None
        for _cand in _re.findall(r"(/[^\s,;:()\[\]'\"]+)", _t):
            if os.path.isdir(_cand) and os.path.isdir(os.path.join(_cand, ".git")):
                _proj = _cand.rstrip("/")
                break
        if not _proj:
            return None
        _t0 = time.time()
        _st = subprocess.run(["git", "-C", _proj, "status", "--porcelain"], capture_output=True, text=True, timeout=20)
        _ns = subprocess.run(["git", "-C", _proj, "diff", "--numstat"], capture_output=True, text=True, timeout=20)
        _br = subprocess.run(["git", "-C", _proj, "rev-parse", "--abbrev-ref", "HEAD"], capture_output=True, text=True, timeout=20)
        _hl = subprocess.run(["git", "-C", _proj, "log", "-1", "--format=%h %s"], capture_output=True, text=True, timeout=20)
        _changed, _untracked, _staged = [], [], []
        for _ln in (_st.stdout or "").splitlines():
            if not _ln.strip():
                continue
            _xy, _p = _ln[:2], _ln[3:].strip()
            if "??" in _xy:
                _untracked.append(_p)
            elif _xy[0] not in (" ", "?"):
                _staged.append((_p, _xy))
            else:
                _changed.append(_p)
        _num = {}
        for _ln in (_ns.stdout or "").splitlines():
            _c = _ln.split("\t")
            if len(_c) >= 3:
                _num[_c[2].strip()] = (_c[0], _c[1])
        _out = ["**Repo `%s`** — grana `%s`, HEAD `%s`" % (
            _proj, (_br.stdout or "").strip() or "?", (_hl.stdout or "").strip()[:80])]
        if _changed or _staged:
            _out.append("")
            _out.append("**Promijenjeni (tracked):**")
            for _p in _changed:
                _a, _d = _num.get(_p, ("?", "?"))
                _out.append("- `%s` — +%s / -%s linija" % (_p, _a, _d))
            for _p, _xy in _staged:
                _a, _d = _num.get(_p, ("?", "?"))
                _out.append("- `%s` — +%s / -%s linija (staged %s)" % (_p, _a, _d, _xy))
        else:
            _out.append("")
            _out.append("**Promijenjeni (tracked):** nema")
        if _untracked:
            _out.append("")
            _out.append("**Netrackovani:**")
            for _p in _untracked:
                _out.append("- `%s`" % _p)
        else:
            _out.append("")
            _out.append("**Netrackovani:** nema")
        _say = "\n".join(_out)
        _ms = int((time.time() - _t0) * 1000)
        log("GIT_SUMMARY_V1: %s changed=%d uniq=%d untracked=%d %dms" % (
            _proj, len(_changed) + len(_staged), len(_changed) + len(_staged), len(_untracked), _ms))
        return {"ok": True, "say": _say, "steps": 1, "engine": "git_summary", "fastpath": "git_summary",
                "repo": _proj, "files": sorted(set(_changed) | {x[0] for x in _staged} | set(_untracked))[:10],
                "verified": True,
                "proof": {"verified": True, "checks": ["git status", "git diff --numstat"], "edited": [],
                          "note": "changed=%d untracked=%d" % (len(_changed) + len(_staged), len(_untracked))}}
    except Exception as _gse:
        try:
            log("GIT_SUMMARY_V1 greska: %s" % str(_gse)[:140])
        except Exception:
            pass
        return None


