"""Extracted from gama_harness (gama_prefetch_files); live harness context resolved at call time."""


def prefetch_files(harness, text, limit=5, per_chars=1500, proj=None):
    """PARALLEL_PREFETCH_V2: i apsolutne i relativne putanje (proj/cwd), paralelno citanje."""
    h = harness
    log = h.log
    os = h.os
    time = h.time
    try:
        import re as _re3, os as _os3
        if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1:
            limit = 5
        _paths = []
        _ext = r"(?:py|js|ts|tsx|jsx|go|rs|java|rb|php|cs|c|cpp|h|sql|sh|md|txt|json|ya?ml|toml)"
        for _m in _re3.finditer(r"(?<![\w:/.-])((?:/)?[\w.-]+(?:/[\w.-]+)*\.%s)\b" % _ext, str(text or "")):
            _p = _m.group(1).rstrip(".,)")
            if _p.startswith("/"):
                _cand = [_p]
            else:
                _cand = [_os3.path.join(proj or _os3.getcwd(), _p)]
                try:
                    _cand.append(_os3.path.abspath(_p))
                except Exception:
                    pass
            for _c in _cand:
                if _c not in _paths and _os3.path.isfile(_c):
                    _paths.append(_c)
                    break
            if len(_paths) >= limit:
                break
        try:
            if proj and os.path.isdir(proj):
                _allp = []
                _pf_t0 = time.time()
                _pf_cnt = 0
                for _root, _dirs, _fs in os.walk(proj):
                    # screenshots, repos) took 3 min on an ordinary markdown task.
                    if (time.time() - _pf_t0) > 0.8 or _pf_cnt > 600:
                        break
                    _pf_cnt += len(_fs) + len(_dirs)
                    _dirs[:] = [d for d in _dirs if d not in (".git", "__pycache__", ".venv", "venv",
                                                              "node_modules", ".pytest_cache", "_hidden",
                                                              "out", "_evidence", "dist_sync", "screenshots",
                                                              "logs", "data", "archive", "backups")]
                    _rel = os.path.relpath(_root, proj)
                    if _rel.count(os.sep) > 2:
                        _dirs[:] = []
                        continue
                    for _f in _fs:
                        if _f.endswith((".py", ".js", ".ts", ".tsx", ".go", ".rs")):
                            _allp.append(os.path.join(_root, _f))
                if 0 < len(_allp) <= 12:
                    _sz = 0
                    _tmp = []
                    for _p0 in _allp:
                        try:
                            _z0 = os.path.getsize(_p0)
                        except Exception:
                            continue
                        if _z0 > 32000:  # PREFETCH_CAP_V2 (2026-12-02): 8k skipped e.g. food_chain_test (8.2k) and beer_song_test (19k)
                            continue
                        _sz += _z0
                        if _sz > 80000:
                            break
                        _tmp.append(_p0)
                    for _p0 in _tmp:
                        if _p0 not in _paths:
                            _paths.append(_p0)
        except Exception:
            pass
        if len(_paths) > limit:
            _paths = _paths[:limit]
        if len(_paths) < 1:
            return ""
        def _rd(_p):
            try:
                _sz = os.path.getsize(_p)
                _lim = 32000 if _sz <= 32000 else max(int(per_chars), 8000)
                with open(_p, "r", encoding="utf-8", errors="replace") as _f:
                    _txt = _f.read(_lim)
                if _sz > _lim:
                    _txt += "\n[... TRUNCATED: fajl je %d B, procitano %d B; koristi fs_read za ostatak]" % (_sz, _lim)
                return _p, _txt
            except Exception:
                return _p, ""
        import concurrent.futures as _cf3
        _out = []
        with _cf3.ThreadPoolExecutor(max_workers=min(4, len(_paths))) as _ex3:
            for _p, _c in _ex3.map(_rd, _paths):
                if _c:
                    _out.append("### %s\n%s" % (_p, _c))
        if not _out:
            return ""
        log("PARALLEL_PREFETCH_V1: %d fajla" % len(_out))
        return "VEC PROCITANI FAJLOVI (ne citaj ponovo, koristi ovo):\n" + "\n".join(_out)
    except Exception:
        return ""


