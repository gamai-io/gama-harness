"""Extracted from gama_harness (gama_missing_claimed); live harness context resolved at call time."""


def missing_claimed_files(harness, o):
    """FILE_CLAIM_EXISTS_V1: return the list of absolute paths from the answer that do NOT exist."""
    h = harness
    _CLAIM_PATH_RE = h._CLAIM_PATH_RE
    _code_project_dir = h._code_project_dir
    _cur_user = h._cur_user
    _cwd_effective = h._cwd_effective
    _harbor_bridge_active = h._harbor_bridge_active
    _iter_local_claim_paths = h._iter_local_claim_paths
    _re = h._re
    _repo_from_text = h._repo_from_text
    _sid_last_dir_get = h._sid_last_dir_get
    os = h.os
    try:
        if _harbor_bridge_active():
            return []
        if str(os.environ.get("GAMA_FILE_CLAIM_GATE", "1")).strip().lower() in ("0", "false", "off", "no"):
            return []
        _say = str((o or {}).get("say") or "")
        if not _say:
            return []
        # FILE_CLAIM_CODE_BLOCK_SKIP_V1 (QBank): fenced examples/logs/commands are not existence claims.
        _say_scan = _re.sub(r"```.*?```|~~~.*?~~~", " ", _say, flags=_re.S)
        _traj = [t for t in ((o or {}).get("trajectory") or []) if isinstance(t, dict)]
        # READONLY_BRAIN_PATH_V1 (20.12.2026): brain odgovor smije citirati istorijsku putanju
        _wrote_t = any(t.get("ok") and str(t.get("tool") or "") in (
            "fs_write", "fs_edit", "multi_file_edit", "apply_patch", "file_put", "write_file",
            "make_doc", "make_pdf", "make_xlsx", "ponuda", "send_file") for t in _traj)
        _claim_say = bool(_re.search(r"(?i)(napravio|napravljen|kreirao|kreiran|upisao|upisan|sacuv|sa[cč]uv|"
                                     r"generis|generis|izvezao|izvezen|\[FILE:|fajl\s*:)", _say))
        if not _traj and not _claim_say:
            # FILE_CLAIM_NO_TRAJ_V1 (2026-11-30, loop hunt F7): even without a trajectory, the claim
            # "I made /put" must be verified; otherwise the lie was skipped.
            return []
        if _traj and (not _wrote_t) and (not _claim_say):
            return []
        _miss = []
        # FILE_CLAIM_TRAJ_PROOF_V1 (2026-12-06, dokaz live-9359): model navodi SKRACENU putanju
        _traj_paths = set()
        for _t in (o or {}).get("trajectory") or []:
            if not isinstance(_t, dict):
                continue
            _a = _t.get("args") or {}
            for _k in ("path", "file", "filePath", "cwd", "workdir"):
                _v = str(_a.get(_k) or "")
                if _v and os.path.exists(_v):
                    _traj_paths.add(os.path.realpath(_v))
        def _exists(p):
            if os.path.exists(p):
                return True
            try:
                rp = os.path.realpath(p)
                if rp in _traj_paths:
                    return True
            except Exception:
                pass
            for _tp in _traj_paths:
                try:
                    if _tp.endswith(p) or p in _tp or os.path.basename(_tp) == os.path.basename(p):
                        return True
                except Exception:
                    pass
            return False
        # CLAIM_PATH_RELATIVE_V1 (2026-12-14, dokaz fix-2: odgovor pominje `tests/test_calc.py`,
        # regex catches `/test_calc.py` (slash from "tests/"), so the gate reported a nonexistent
        # path and flipped ok=False even though the test was green). Relative paths are resolved
        # against the project from the request, cwd, and the last working folder.
        _bases0 = []
        try:
            _u0 = str(_cur_user() or "")
            for _b in (_repo_from_text(_u0), _code_project_dir(_u0), _cwd_effective(),
                       _sid_last_dir_get()):
                if _b and _b not in _bases0:
                    _bases0.append(_b)
        except Exception:
            pass
        # URL_PATH_NOT_LOCAL_V1 (2026-12-15, live audit): do not treat URL paths as local files
        # (npr. https://developers.openai.com/api/docs/guides/prompt-caching.md -> //developers...)
        _say_local = _re.sub(r"https?://[^\s`\"\'<>)]+", " ", _say_scan)
        _say_local = _re.sub(r"//(?:[A-Za-z0-9-]+\.)+[A-Za-z]{2,}(?:/[^\s`\"\'<>)]*)?", " ", _say_local)
        _sent = [x for x in _re.split(r"(?<=[.!?])\s+|\n+|;\s*|,?\s+ali\s+", _say_local) if x.strip()]
        _neg_re = _re.compile(
            r"(?i)(ne\s+postoji|nije\s+potvr[dđ]|nepotvr[dđ]|nema\s+dokaza|nije\s+napravljen|"
            r"nije\s+kreiran|ne\s+mogu|nisam\s+(?:na[sš]ao|potvrdio|izmijenio|upisao|zapisao)|nije\s+izvr[sš]eno|"
            r"no\s+such\s+file|does\s+not\s+exist|not\s+found|cannot\s+access|no\s+tool\s+evidence|"
            r"ne_?postoj\w*|nema\s+takvog|nije\s+pronad\w*)")
        _pos_re = _re.compile(
            r"(?i)(napravio|napravljen|kreirao|kreiran|upisao|upisan|sa[cč]uvao|generisao|"
            r"izvezao|izmijenio|popravio|dodao|\bFILE:)")
        def _sentence_for(_p):
            for _x in _sent:
                if _p in _x:
                    return _x
            return ""
        for _p in dict.fromkeys(_iter_local_claim_paths(_say_local, _CLAIM_PATH_RE)):
            # GLOB_PATH_NOT_CLAIM_V1: "**/nema_ga.py" is a pattern, not a claim about a file
            if _re.search(r"[*?\[]" + _re.escape(_p), _say_local):
                continue
            _sx = _sentence_for(_p)
            if _sx and _neg_re.search(_sx.replace(_p, " ")) and "[FILE:" not in _sx:
                continue
            # FILE_CLAIM_POS_SENTENCE_V1 (QBank): path mentioned as context/source ("živi konfig ...",
            # "radio sam u ...", "nije diran") is NOT a claim that this path was created/changed.
            # Require a positive create/edit verb (or [FILE:]) in the same sentence as the path.
            if _sx and not _pos_re.search(_sx.replace(_p, " ")) and "[FILE:" not in _sx:
                continue
            if _p.startswith(("/usr/", "/etc/", "/lib/", "/proc/", "/sys/", "/snap/", "/var/lib/")):
                continue
            # FILE_CLAIM_LOCAL_ROOTS_V1 (QBank): remote cluster paths (/scratch/..., /project/...) are not local files.
            if not _p.startswith(("/tmp/", "/root/", "/opt/", "/home/", "/var/", "/srv/", "/mnt/", "/workspace/")):
                continue
            if "/.agents/memory/" in _p or _p.startswith(("workspace/.agents/", "workspace/.gamacode_keys.env")):
                # MEMORY_OR_ROOT_PATH_NOT_LOCAL_V1: brain memorija i root-only kljucevi nisu lokalni deliverable
                continue
            _okp = _exists(_p)
            if not _okp:
                for _b0 in _bases0[:5]:
                    try:
                        if os.path.isfile(os.path.join(_b0, _p.lstrip("/"))):
                            _okp = True
                            break
                    except Exception:
                        continue
            if not _okp:
                try:
                    _bn0 = os.path.basename(_p)
                    _seen0 = 0
                    for _b1 in _bases0[:3]:
                        for _root0, _dirs0, _fns0 in os.walk(_b1):
                            _dirs0[:] = [d for d in _dirs0 if d not in (".git", ".venv", "venv",
                                                                       "node_modules", "__pycache__")]
                            if _bn0 in _fns0:
                                _okp = True
                                break
                            _seen0 += len(_fns0)
                            if _seen0 > 4000:
                                break
                        if _okp or _seen0 > 4000:
                            break
                except Exception:
                    pass
            if not _okp:
                _miss.append(_p)
            if len(_miss) >= 5:
                break
        return _miss
    except Exception:
        return []


