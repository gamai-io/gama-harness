"""Extracted from gama_harness (gama_ct_shell_targets); live harness context resolved at call time."""

import shlex as _shlex


def ct_shell_targets(harness, cmd, cwd=None):
    """CHANGES_SHELL_V1 (2026-12-01): files that the shell command obviously WRITES (>, >>, tee).

    Conservatively: skips /dev/*, variables, glob and backtick; relative paths
    are computed relative to cwd (or current). Returns at most 20 paths.
    """
    h = harness
    _CT_CPMV_RE = h._CT_CPMV_RE
    _CT_REDIR_RE = h._CT_REDIR_RE
    _CT_RM_RE = h._CT_RM_RE
    _CT_SED_I_RE = h._CT_SED_I_RE
    _CT_TEE_RE = h._CT_TEE_RE
    _re = h._re
    os = h.os
    _out = []
    try:
        _raw = str(cmd or "")
        _cands = []
        for _m in _CT_REDIR_RE.finditer(_raw):
            _cands.append(_m.group(1))
        for _m in _CT_TEE_RE.finditer(_raw):
            _cands.append(_m.group(1))
        for _m in _CT_SED_I_RE.finditer(_raw):
            for _tok in (_m.group(2) or "").split():
                if _tok and not _tok.startswith("-"):
                    _cands.append(_tok)
        for _m in _CT_RM_RE.finditer(_raw):
            for _tok in (_m.group(2) or "").split():
                if _tok and not _tok.startswith("-") and not _tok.endswith("/"):
                    _cands.append(_tok)
        # mv/cp/install: destination is the last token; for `mv` also the SOURCE (source disappears)
        for _m in _CT_CPMV_RE.finditer(_raw):
            _toks = [t for t in (_m.group(2) or "").split() if t]
            if len(_toks) >= 2:
                _seg = _raw[_m.start():_m.end()]
                _vm = _re.match(r"\s*([a-zA-Z]+)", _seg)
                _verb = (_vm.group(1) if _vm else _seg[:2]).lower()
                if _verb == "install" and _re.search(r"(?:^|\s)-[a-zA-Z]*t", _seg):
                    # install -t DIR installs into DIR; target is DIR/<basename>, be conservative
                    continue
                _dst = _toks[-1]
                if not _dst.endswith("/"):
                    _cands.append(_dst)
                if _verb == "mv":  # MV_SOURCE_V1
                    for _src in _toks[:-1]:
                        if _src and not _src.startswith("-") and not _src.endswith("/"):
                            _cands.append(_src)
        # BATCH181_SHELL_TARGETS: dd of=, truncate, install, ln -s, git checkout --
        try:
            def _split_seg(_s):
                try:
                    return _shlex.split(_s)
                except Exception:
                    return (_s or "").split()

            for _m in _re.finditer(r"\bdd\b([^;|&]*)", _raw):
                for _om in _re.finditer(r"""\bof=('[^']+'|"[^"]+"|[^\s;|&<>()]+)""", _m.group(1) or ""):
                    _cands.append(_om.group(1))
            for _m in _re.finditer(r"\btruncate\b([^;|&]+)", _raw):
                _toks = _split_seg(_m.group(1) or "")
                _skip = False
                for _t in _toks:
                    if _skip:
                        _skip = False
                        continue
                    if _t in ("-s", "--size", "-r", "--reference"):
                        _skip = True
                        continue
                    if _t.startswith("-"):
                        continue
                    _cands.append(_t)
            for _m in _re.finditer(r"\binstall\b([^;|&]+)", _raw):
                _toks = _split_seg(_m.group(1) or "")
                _skip = False
                _pos = []
                _has_t = False
                for _t in _toks:
                    if _skip:
                        _skip = False
                        continue
                    if _t in ("-m", "-o", "-g", "-S"):
                        _skip = True
                        continue
                    if _t in ("-t", "--target-directory"):
                        _has_t = True
                        _skip = True
                        continue
                    if _t.startswith("--target-directory="):
                        _has_t = True
                        continue
                    if _t.startswith("-"):
                        continue
                    _pos.append(_t)
                if not _has_t and len(_pos) >= 2:
                    _dst = _pos[-1]
                    if _dst and not _dst.endswith("/"):
                        _cands.append(_dst)
            for _m in _re.finditer(r"\bln\b((?:\s+-[a-zA-Z]+)*)\s+([^;|&]+)", _raw):
                _flags = _m.group(1) or ""
                if "s" not in _flags:
                    continue
                _toks = [t for t in _split_seg(_m.group(2) or "") if t]
                if len(_toks) >= 2:
                    _dst = _toks[-1]
                    if _dst and not _dst.endswith("/"):
                        _cands.append(_dst)
            for _m in _re.finditer(r"\bgit\s+checkout\s+--\s+([^;|&]+)", _raw):
                for _tok in _split_seg(_m.group(1) or ""):
                    if _tok and not _tok.startswith("-") and not _tok.endswith("/"):
                        _cands.append(_tok)
        except Exception:
            pass
        _base = str(cwd or os.getcwd())
        # CD_BASE_V1: `cd /tmp/proj && echo x > f` -> f is in /tmp/proj (not in harness cwd)
        _mcd = _re.search(r"""(?:^|[;&|]\s*)cd\s+('[^']+'|"[^"]+"|[^\s;&|]+)""", _raw)
        if _mcd:
            _cd = (_mcd.group(1) or "").strip().strip("'\"")
            if _cd and not _re.search(r"[$`*?{}\[\]]", _cd):
                _cd = os.path.expanduser(_cd)
                if not os.path.isabs(_cd):
                    _cd = os.path.join(_base, _cd)
                if os.path.isdir(_cd):
                    _base = _cd
        for _p in _cands:
            _p = (_p or "").strip().strip("'\"")
            if not _p or _p.startswith("&") or _p.startswith("/dev/") or _p.isdigit():
                continue
            if _re.search(r"[$`*?{}\[\]]", _p):
                continue
            if not os.path.isabs(_p):
                _p = os.path.join(_base, _p)
            try:
                _p = os.path.abspath(os.path.expanduser(_p))
            except Exception:
                continue
            if _p not in _out:
                _out.append(_p)
        return _out[:20]
    except Exception:
        return []


