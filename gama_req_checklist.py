"""Extracted from gama_harness (gama_req_checklist); live harness context resolved at call time."""


def req_checklist_missing(harness, text, traj, say):
    """Check EVERY numbered requirement that can be verified deterministically.

    Proof of problem: "fix bug, add function, docs, branch+commit, diff" -> agent does code
    and tests, skips git and returns self-criticism. Returns a list of unmet requirements.
    """
    h = harness
    _code_project_dir = h._code_project_dir
    _content_ok = h._content_ok
    _re = h._re
    _req_split = h._req_split
    os = h.os
    subprocess = h.subprocess
    _miss = []
    try:
        try:  # REQ_CHECKLIST_READONLY_V1 (2026-12-15, live audit G3): read-only zadatak
            import gama_turnplan as _TPrc
            if _TPrc.forbids_writes(text):
                return []
        except Exception:
            pass
        _reqs = _req_split(text)
        if not _reqs:
            return []
        _proj = os.environ.get("GAMA_PROJECT_DIR") or _code_project_dir(text, traj) or ""
        _traj = [t for t in (traj or []) if isinstance(t, dict)]
        _traj_txt = " ".join(str((t.get("args") or {}).get("cmd") or "") for t in _traj).lower()
        _say = str(say or "")
        _test_ok = any(str(t.get("tool")) in ("run", "shell", "test_run", "bash") and t.get("ok")
                       and "pytest" in str((t.get("args") or {}).get("cmd") or "").lower() for t in _traj)
        for _r in _reqs:
            _rl = _r.lower()
            # 1) grana
            _mb = _re.search(r"(?i)(?:granu|grana|branch)\s+`?([A-Za-z0-9._/\-]{2,60})`?", _r)
            if _mb and _proj and os.path.isdir(os.path.join(_proj, ".git")):
                _want = _mb.group(1)
                try:
                    _cur = (subprocess.run(["git", "-C", _proj, "rev-parse", "--abbrev-ref", "HEAD"],
                                           capture_output=True, text=True, timeout=15).stdout or "").strip()
                except Exception:
                    _cur = ""
                if _cur != _want:
                    _miss.append("grana `%s` (sada `%s`)" % (_want, _cur or "?"))
                continue
            _mc = _re.search(r"(?i)(?:porukom|poruka|message)\s*[:=]?\s*['\"`]([^'\"`]{2,120})['\"`]", _r)
            if _mc and _proj and os.path.isdir(os.path.join(_proj, ".git")):
                _want = _mc.group(1).strip()
                try:
                    _subj = (subprocess.run(["git", "-C", _proj, "log", "-1", "--format=%s"],
                                            capture_output=True, text=True, timeout=15).stdout or "").strip()
                except Exception:
                    _subj = ""
                if _subj != _want:
                    _miss.append("commit poruka `%s` (zadnja `%s`)" % (_want, _subj[:40]))
                continue
            # 3) diff prikazan
            if _re.search(r"(?i)\bdiff\b", _rl):
                _shown = ("diff --git" in _say) or ("@@ " in _say) or ("git diff" in _traj_txt)
                if not _shown:
                    _miss.append("prikazan git diff")
                continue
            # 4) pytest
            if _re.search(r"(?i)(pytest|pokreni test|testove)", _rl):
                if _re.search(r"(?i)(?:nemoj|ne\s+(?:pokre|koristi|zeli|\u017eeli|mijenj)|bez)\b[^.;]{0,90}(?:pytest|test)"
                              r"|(?:pytest|test)[^.;]{0,40}\b(?:nije|nisu|nemoj|ne\s+pokre)", _rl):
                    continue
                if not _test_ok:
                    _miss.append("pytest rc=0 poslije izmjena")
                continue
            # 5) funkcija
            _mf = _re.search(r"(?i)(?:funkciju|funkcija|def)\s+`?([A-Za-z_][A-Za-z0-9_]{2,60})`?", _r)
            if _mf and _proj:
                _name = _mf.group(1)
                _found = False
                _seen = 0
                for _root, _dirs, _fs in os.walk(_proj):
                    _dirs[:] = [d for d in _dirs if d not in (".git", "__pycache__", ".venv", "venv", "node_modules")]
                    for _fn in _fs:
                        if not _fn.endswith(".py"):
                            continue
                        _seen += 1
                        if _seen > 200:
                            break
                        try:
                            if _re.search(r"(?m)^\s*(?:async\s+)?def\s+%s\b" % _re.escape(_name),
                                          open(os.path.join(_root, _fn), encoding="utf-8", errors="replace").read()):
                                _found = True
                                break
                        except Exception:
                            continue
                    if _found or _seen > 200:
                        break
                if not _found:
                    _miss.append("funkcija `%s` u kodu" % _name)
                continue
            for _p in _re.findall(r"(/(?:[\w.-]+/)+[\w.-]+\.(?:md|txt|py|json|csv|docx|xlsx|pdf)|(?:[\w.-]+/)*[\w.-]+\.(?:md|txt|py|json|csv|docx|xlsx|pdf))", _r):
                _full = _p if os.path.isabs(_p) else os.path.join(_proj or "", _p)
                try:
                    _okc, _whyc = _content_ok(_full)
                except Exception:
                    _okc, _whyc = False, "?"
                if not _okc:
                    _miss.append("fajl `%s`" % _p)
                break
        return _miss[:6]
    except Exception:
        return []


