"""Extracted from gama_harness (gama_lsp_grep_refs); live harness context resolved at call time."""


def lsp_grep_refs(harness, symbol, path=None, def_line=None, maxn=300, def_file=None):
    """Fallback references: textual occurrence of symbol (without definition line)."""
    h = harness
    _LSP_FB_MAXFILES = h._LSP_FB_MAXFILES
    _LSP_FB_SKIP = h._LSP_FB_SKIP
    _lsp_repo_root = h._lsp_repo_root
    _lsp_ret_path = h._lsp_ret_path
    _re = h._re
    os = h.os
    time = h.time
    _sym = str(symbol or "").split("/")[-1]
    if not _sym:
        return []
    try:
        rx = _re.compile(r"\b%s\b" % _re.escape(_sym))
    except Exception:
        return []
    files = []
    _EXTS = (".py", ".js", ".ts", ".tsx", ".jsx", ".go", ".rs", ".java", ".c", ".cpp", ".h", ".php", ".rb", ".sh")
    # LSP_REF_RG_V1 (22.12.2026): rg is deterministic and fast (~1s for a large repo) vs Python walk
    try:
        import shutil as _shg, subprocess as _spg
        if _shg.which("rg"):
            if path and os.path.isfile(path):
                _target = _lsp_repo_root(path) or os.path.dirname(os.path.realpath(path))
                _df = os.path.realpath(def_file or path)
            elif path and os.path.isdir(path):
                _target = path
                _df = os.path.realpath(def_file) if def_file else ""
            else:
                return []
            _rga = ["rg", "--line-number", "--no-heading", "--color", "never", "--word-regexp", "-m", "50"]
            for _e in _EXTS:
                _rga += ["--glob", "*" + _e]
            _rga += [_sym, _target]
            try:
                _rgp = _spg.run(_rga, capture_output=True, text=True, timeout=4)
                _rgout = _rgp.stdout or ""
            except Exception:
                _rgout = ""
            if _rgout.strip():
                _rgrefs = []
                for _ln in _rgout.splitlines():
                    _pp = _ln.split(":", 2)
                    if len(_pp) < 3:
                        continue
                    _rf, _rl, _rt = _pp[0], _pp[1], _pp[2]
                    try:
                        _rl = int(_rl)
                    except Exception:
                        continue
                    _rfa = _rf if os.path.isabs(_rf) else os.path.join(_target, _rf)
                    if def_line and _df and os.path.realpath(_rfa) == _df and _rl == int(def_line):
                        continue
                    _rgrefs.append({"file": _lsp_ret_path(_rfa), "line": _rl, "kind": "reference",
                                    "name_path": _sym, "snippet": _rt.strip()[:300]})
                    if len(_rgrefs) >= maxn:
                        break
                if _rgrefs:
                    return _rgrefs
    except Exception:
        pass
    _deadline = time.time() + 2.0
    def _collect(_root):
        _out = []
        for dp, dn, fn in os.walk(_root):
            if time.time() > _deadline or len(_out) >= _LSP_FB_MAXFILES:
                break
            dn[:] = [d for d in dn if d not in _LSP_FB_SKIP]
            for f in fn:
                if f.endswith(_EXTS):
                    _out.append(os.path.join(dp, f))
                    if len(_out) >= _LSP_FB_MAXFILES:
                        break
        return _out
    if path and os.path.isfile(path):
        _root = _lsp_repo_root(path)
        _df = os.path.realpath(def_file or path)
        files = _collect(_root or os.path.dirname(path))
    elif path and os.path.isdir(path):
        _df = os.path.realpath(def_file) if def_file else ""
        files = _collect(path)
    else:
        return []
    out = []
    for fp in files:
        if time.time() > _deadline:
            break
        try:
            with open(fp, "r", encoding="utf-8", errors="replace") as f:
                lines = f.readlines()
        except Exception:
            continue
        for i, ln in enumerate(lines, 1):
            if not rx.search(ln):
                continue
            if def_line and _df and os.path.realpath(fp) == _df and i == int(def_line):
                continue
            out.append({"file": _lsp_ret_path(fp), "line": i, "kind": "reference", "name_path": _sym,
                        "snippet": ln.strip()[:300]})
            if len(out) >= maxn:
                return out
    return out


