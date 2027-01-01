"""Extracted from gama_harness (gama_try_fast_symbol_lookup); live harness context resolved at call time."""


def try_fast_symbol_lookup(harness, text):
    """SYMBOL_LOOKUP_V1 (2026-11-27): 'where is function X defined/used in <repo>'.

    Deterministic (rg/os.walk), with line numbers. Removes 12-step wandering
    of the fs_read/fs_grep loop on questions that grep can answer immediately.
    """
    h = harness
    _TL_FAST = h._TL_FAST
    _re = h._re
    log = h.log
    os = h.os
    shutil = h.shutil
    subprocess = h.subprocess
    # DET_TOOL_NO_GATE_V1 (2026-11-27): these are real tools (rg/git), not regex guessing —
    # AGENT_FIRST gate was turning them off (proof: /chat engine=agent, 12 steps, even though rg has the answer).
    if getattr(_TL_FAST, "off", None) is True:
        return None
    try:
        _t = str(text or "")
        if _re.search(r"(?i)(preimenuj|rename|zamijeni|refaktor)", _t):
            return None
        _intent = bool(_re.search(r"(?i)(gdje\s+je\s+(?:definisan|definicija|deklarisan)|"
                                 r"gdje\s+se\s+(?:koristi|poziva|upotrebljava)|"
                                 r"nadji\s+(?:gdje\s+je\s+)?(?:definisan|funkcij|klas))", _t))
        if not _intent:
            return None
        _m = _re.search(r"(?i)(?:funkcij\w*|klas\w*|metod\w*|simbol\w*)\s+`?([A-Za-z_][A-Za-z0-9_]{1,60})`?", _t)
        if not _m:
            _m = _re.search(r"`([A-Za-z_][A-Za-z0-9_]{1,60})`", _t)
        if not _m:
            return None
        _name = _m.group(1)
        _proj = None
        for _cand in _re.findall(r"(/[^\s,;:()\[\]'\"]+)", _t):
            if os.path.isdir(_cand):
                _proj = _cand.rstrip("/")
                break
        if not _proj or _proj in ("/", "/opt", "~", "/tmp", "/usr", "/etc"):
            return None
        _defs, _uses = [], []
        _rg = shutil.which("rg")
        _pat = r"\b%s\b" % _re.escape(_name)
        _lines = []
        if _rg:
            try:
                _code_globs = []
                for _ge in ("py", "js", "ts", "tsx", "jsx", "go", "rs", "java", "rb", "php"):
                    _code_globs += ["-g", "*.%s" % _ge]
                _pr = subprocess.run([_rg, "--line-number", "--no-heading", "--color", "never"]
                                     + _code_globs + ["-e", _pat, _proj],
                                     capture_output=True, text=True, timeout=20)
                _lines = [x for x in (_pr.stdout or "").splitlines() if x.strip()]
            except Exception:
                _lines = []
        if not _lines:
            for _root, _dirs, _fs in os.walk(_proj):
                _dirs[:] = [d for d in _dirs if d not in (".git", "__pycache__", "node_modules", ".venv", "venv")]
                for _fn in _fs:
                    if not _fn.endswith((".py", ".js", ".ts", ".java", ".go", ".rs", ".php")):
                        continue
                    _fp = os.path.join(_root, _fn)
                    try:
                        for _i, _ln in enumerate(open(_fp, encoding="utf-8", errors="ignore"), 1):
                            if _re.search(_pat, _ln):
                                _lines.append("%s:%d:%s" % (_fp, _i, _ln.strip()[:160]))
                    except Exception:
                        continue
        for _ln in _lines[:40]:
            _parts = _ln.split(":", 2)
            if len(_parts) < 2:
                continue
            _fp = _parts[0]
            try:
                _no = int(_parts[1])
            except Exception:
                continue
            _rel = os.path.relpath(_fp, _proj)
            _body = (_parts[2] if len(_parts) > 2 else "").strip()
            if _body.startswith(("def ", "class ", "async def ")):
                _defs.append((_rel, _no, _body))
            elif _body.startswith(("from ", "import ")):
                _uses.append((_rel, _no, _body))
            else:
                _uses.append((_rel, _no, _body))
        if not _defs and not _uses:
            return None
        _out = ["**`%s`** u `%s`" % (_name, _proj), ""]
        if _defs:
            _out.append("**Definicija:**")
            for _rel, _no, _body in _defs[:5]:
                _out.append("- `%s:%d` — `%s`" % (_rel, _no, _body[:110]))
        if _uses:
            _out.append("")
            _out.append("**Koristi se:**")
            for _rel, _no, _body in _uses[:8]:
                _out.append("- `%s:%d` — `%s`" % (_rel, _no, _body[:110]))
        _say = "\n".join(_out)
        log("SYMBOL_LOOKUP_V1: %s def=%d use=%d proj=%s" % (_name, len(_defs), len(_uses), _proj))
        return {"ok": True, "say": _say, "steps": 1, "engine": "symbol_lookup",
                "fastpath": "symbol_lookup", "repo": _proj,
                "files": sorted({x[0] for x in (_defs + _uses)})[:6],
                "verified": True,
                "proof": {"verified": True, "checks": ["rg" if _rg else "walk"],
                          "edited": [], "note": "def=%d use=%d" % (len(_defs), len(_uses))}}
    except Exception as _sle:
        try:
            log("SYMBOL_LOOKUP_V1 greska: %s" % str(_sle)[:140])
        except Exception:
            pass
        return None


