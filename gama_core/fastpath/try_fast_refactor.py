"""Extracted from gama_harness (gama_try_fast_refactor); live harness context resolved at call time."""


def try_fast_refactor(harness, text):
    """REFACTOR_RENAME_V1: deterministic symbol rename across the project (word-boundary) + test."""
    h = harness
    WORKDIR = h.WORKDIR
    _REFACTOR_RENAME_RE = h._REFACTOR_RENAME_RE
    _bak_dir_for = h._bak_dir_for
    _code_like = h._code_like
    _code_project_dir = h._code_project_dir
    _code_test_cmd = h._code_test_cmd
    _code_verify_run = h._code_verify_run
    _emit_diff_event = h._emit_diff_event
    _re = h._re
    log = h.log
    os = h.os
    time = h.time
    try:
        if not _code_like(text):
            return None
        _m = _REFACTOR_RENAME_RE.search(str(text or ""))
        if not _m:
            return None
        if _re.search(r"(?i)\b(fajl|file|folder|direktorij|datotek)\b", str(text)):
            return None
        _old, _new = _m.group(1), _m.group(2)
        if _old == _new or _old.lower() in ("to", "u"):
            return None
        _proj = os.environ.get("GAMA_PROJECT_DIR") or _code_project_dir(text)
        if not _proj or not os.path.isdir(_proj) or os.path.abspath(_proj) == os.path.abspath(WORKDIR):
            return None
        _scope = os.path.join(_proj, "app") if os.path.isdir(os.path.join(_proj, "app")) else _proj
        _explicit = [p for p in _re.findall(r"(/[^\s,;:()\[\]'\"]+\.(?:py|js|ts|tsx|jsx|go|rs|java|rb|php))",
                                            str(text or "")) if os.path.isfile(p)]
        _pat = _re.compile(r"(?<![A-Za-z0-9_])%s(?![A-Za-z0-9_])" % _re.escape(_old))
        _files, _total = [], 0
        _skip = {".git", "__pycache__", ".venv", "venv", "node_modules", ".pytest_cache", "_hidden"}
        _t_start = time.time()
        _n_seen = 0
        for _root, _dirs, _fs in os.walk(_scope) if not _explicit else [("", [], _explicit)]:
            _dirs[:] = [d for d in _dirs if d not in _skip]
            for _f in _fs:
                _n_seen += 1
                if _n_seen > 1500 or (time.time() - _t_start) > 25:
                    try:
                        log("REFACTOR_RENAME_V1: scan cap (files=%d %.1fs) scope=%s" % (
                            _n_seen, time.time() - _t_start, _scope), "warn")
                    except Exception:
                        pass
                    break
                _f = _f if _explicit else _f
                if not _f.endswith((".py", ".js", ".ts", ".tsx", ".jsx", ".go", ".rs", ".java", ".rb", ".php")):
                    continue
                _fp = os.path.join(_root, _f)
                try:
                    _txt = open(_fp, "r", encoding="utf-8", errors="replace").read()
                except Exception:
                    continue
                _n = len(_pat.findall(_txt))
                if not _n:
                    continue
                _new_txt = _pat.sub(_new, _txt)
                _bd = _bak_dir_for(int(time.time() * 1000))
                if _bd:
                    try:
                        open(os.path.join(_bd, os.path.basename(_fp)), "w", encoding="utf-8").write(_txt)
                    except Exception:
                        try:
                            log("BAK_SKIP_V1: backup nije upisan za %s" % os.path.basename(_fp), "warn")
                        except Exception:
                            pass
                try:
                    with open(_fp, "w", encoding="utf-8") as _f:
                        _f.write(_new_txt)
                except Exception:
                    continue
                _files.append(os.path.relpath(_fp, _proj))
                _total += _n
                try:
                    _emit_diff_event(_fp, _txt, _new_txt)
                except Exception:
                    pass
        if not _files:
            return None
        _tcmd = _code_test_cmd(_proj)
        _tr = _code_verify_run(_proj, _tcmd) if _tcmd else {"ok": None, "cmd": "", "out": ""}
        _say = "**Refactor rename:** `%s` → `%s`\n- fajlova: **%d**\n- zamjena: **%d**\n" % (
            _old, _new, len(_files), _total)
        _say += "- fajlovi: " + ", ".join(_files[:10]) + (" ..." if len(_files) > 10 else "") + "\n"
        try:
            if _re.search(r"(?i)(pokazi|pokaži|prikazi|prikaži|sadrzaj|sadržaj|content|izgleda)", str(text or "")) and _files:
                _sp = os.path.join(_proj, _files[0])
                _body = open(_sp, "r", encoding="utf-8", errors="replace").read()
                _say += "\n**Novi sadrzaj `%s`:**\n```\n%s\n```\n" % (_files[0], _body[:2000].rstrip())
        except Exception as _rse:
            log("REFACTOR_SHOW_V1 skip: %s" % str(_rse)[:100], "warn")
        if _tcmd:
            _say += "- test: `%s` → %s\n%s" % (_tr.get("cmd"), "PASS" if _tr.get("ok") else "FAIL",
                                               str(_tr.get("out") or "")[-800:])
        try:
            log("REFACTOR_RENAME_V1: %s->%s files=%d n=%d test=%s" % (_old, _new, len(_files), _total, _tr.get("ok")))
        except Exception:
            pass
        # pass py_compile (deterministic, no model).
        _vf_ok, _vf_note = [], ""
        if _tcmd and _tr.get("ok"):
            _vf_ok.append("test rc=0")
        elif _files:
            for _rf in _files[:12]:
                _rp = os.path.join(_proj, _rf)
                try:
                    if not os.path.exists(_rp) or os.path.getsize(_rp) == 0:
                        _vf_note = "prazan/nedostaje: " + _rf; break
                    if _rp.endswith(".py"):
                        try:
                            with open(_rp, "r", encoding="utf-8", errors="replace") as _rfh:
                                compile(_rfh.read(), _rp, "exec")
                        except Exception:
                            _vf_note = "syntax: " + _rf; break
                    _vf_ok.append(_rf)
                except Exception as _rfe:
                    _vf_note = str(_rfe)[:80]; break
        _verified = bool(_vf_ok) and not _vf_note
        _tok_test = _tr.get("ok")
        _ok_res = bool(not _tcmd or _tok_test is None or _tok_test is True)
        return {"ok": _ok_res, "say": _say, "steps": 1,
                "engine": "refactor", "fastpath": "refactor_rename", "repo": _proj,
                "files": _files, "replacements": _total,
                "verified": _verified,
                "proof": {"verified": _verified, "checks": _vf_ok[:6], "edited": _files[:8],
                          "cmd": _tr.get("cmd") or "", "rc": _tr.get("rc"),
                          "note": (_vf_note or ("test rc=0" if (_tcmd and _tr.get("ok")) else "py_compile ok"))},
                "test": {"cmd": _tr.get("cmd"), "ok": _tr.get("ok"), "rc": _tr.get("rc"),
                         "out": str(_tr.get("out") or "")[-1500:]}}
    except Exception as _rfe2:
        try:
            log("REFACTOR_RENAME_V1 greska(detail): %s" % str(_rfe2)[:200])
        except Exception:
            pass
        return None


