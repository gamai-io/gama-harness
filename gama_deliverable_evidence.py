"""Deliverable evidence helpers (G6_FORMAT/TEXT_PROOF/written files); live harness context resolved at call time."""


def deliverable_problems(harness, paths):
    """G6_FORMAT_V1 (2026-11-30): the deliverable must have actual content, not just exist.

    Conservative (red team round 2): don't break legitimate work —
    CSV may have 1 column, .txt may be short, docx may have only a title,
    xlsx with formulas (data_only gives None) is checked even without cached values,
    JSONC (tsconfig/.eslintrc) and .py templates ({{ }}) aren't strictly parsed,
    files > 20 MB aren't parsed (it's enough that they're not empty).
    """
    h = harness
    json = h.json
    os = h.os
    time = h.time
    _probs = []
    _t0 = time.time()
    for _p in (paths or [])[:6]:
        if (time.time() - _t0) > 2.5:   # G6_BUDGET_V1: ne blokiraj /chat
            break
        try:
            _p = str(_p)
            if not _p or not os.path.isfile(_p):
                continue
            _ext = os.path.splitext(_p)[1].lower()
            _sz = os.path.getsize(_p)
            if _sz <= 0:
                _probs.append({"path": _p, "why": "prazan fajl (0 B)"})
                continue
            if _sz > 5 * 1024 * 1024:   # G6_SIZE_SKIP: a 1.4 MB xlsx took 3.5 s; >5 MB skip
                continue
            if _ext in (".csv", ".tsv"):
                import csv as _csv
                import itertools as _it
                with open(_p, newline="", encoding="utf-8-sig", errors="replace") as _fh:
                    _rows = list(_it.islice(_csv.reader(_fh, delimiter=("\t" if _ext == ".tsv" else ",")), 3000))
                if not any(any(str(c).strip() for c in r) for r in _rows):
                    _probs.append({"path": _p, "why": "CSV bez ijedne neprazne celije"})
            elif _ext in (".xlsx", ".xlsm"):
                import openpyxl as _oxl
                _filled = 0
                for _dov in (True, False):
                    try:
                        _wb = _oxl.load_workbook(_p, read_only=True, data_only=_dov)
                    except Exception:
                        break
                    try:
                        for _ws in _wb.worksheets:
                            for _r in _ws.iter_rows(values_only=True):
                                if any(v not in (None, "") for v in _r):
                                    _filled += 1
                                if _filled:
                                    break
                            if _filled:
                                break
                    finally:
                        try:
                            _wb.close()
                        except Exception:
                            pass
                    if _filled:
                        break
                if not _filled:
                    _probs.append({"path": _p, "why": "xlsx bez ijedne neprazne celije"})
            elif _ext == ".docx":
                import docx as _dx
                _d = _dx.Document(_p)
                _txt = " ".join(str(x.text or "") for x in _d.paragraphs).strip()
                _tbl = sum(len(t.rows) for t in _d.tables)
                if not _txt and _tbl < 1:
                    _probs.append({"path": _p, "why": "docx bez teksta i bez tabela"})
            elif _ext == ".pdf":
                with open(_p, "rb") as _fh:
                    _head = _fh.read(5)
                if _head[:4] != b"%PDF":
                    _probs.append({"path": _p, "why": "nije PDF (nema %PDF magic)"})
            elif _ext == ".json":
                with open(_p, "r", encoding="utf-8", errors="replace") as _fh:
                    _body = _fh.read(200000)
                try:
                    json.loads(_body)
                except Exception:
                    # G6_JSONC_V1: tsconfig/.eslintrc i slicno nisu strogi JSON
                    if not (("//" in _body) or ("/*" in _body)) or len(_body.strip()) < 3:
                        _probs.append({"path": _p, "why": "JSON se ne moze parsirati"})
            elif _ext in (".md", ".txt"):
                with open(_p, "r", encoding="utf-8", errors="replace") as _fh:
                    _body = _fh.read(4000).strip()
                _blow = _body.lower()
                if len(_body) < 1:
                    _probs.append({"path": _p, "why": "tekst je prazan"})
                elif ("write the final answer for this run here" in _blow) or (
                        os.path.basename(_p).lower().startswith("agent_final_answer") and len(_body) < 40):
                    _probs.append({"path": _p, "why": "placeholdera deliverable nije popunjen"})
            elif _ext == ".py":
                # previously the 400000 cap on the monolith (4MB) cut a string literal and gave a false
                # "unterminated string literal" false positive za gama_harness.py.
                with open(_p, "r", encoding="utf-8", errors="replace") as _fh:
                    _body = _fh.read()
                if ("{{" in _body) or ("{%" in _body):
                    pass
                else:
                    compile(_body, _p, "exec")
        except Exception as _e:
            _probs.append({"path": _p, "why": "ne moze se procitati: %s" % str(_e)[:90]})
    return _probs[:5]


def text_files_proof(harness, files):
    """TEXT_PROOF_V1: for non-code files, proof is that they exist and are not empty (content can be read)."""
    h = harness
    _SKEL_MADE = h._SKEL_MADE
    _TEXT_EXT = h._TEXT_EXT
    _re = h._re
    json = h.json
    os = h.os
    try:
        _f = [x for x in (files or []) if isinstance(x, str) and os.path.isfile(x)
              and x not in _SKEL_MADE]
        if (files or []) and len(_f) < len([x for x in (files or []) if isinstance(x, str)]):
            return False
        if not _f:
            return False
        if not all(x.lower().endswith(_TEXT_EXT) for x in _f):
            return False
        for x in _f:
            if os.path.getsize(x) <= 0:
                return False
            with open(x, "r", encoding="utf-8", errors="replace") as fh:
                _body = fh.read(4000).strip()
                if len(_body) < 3:
                    return False
                if _body.lower() in ("todo", "tbd", "placeholder", "-", ".", "x"):
                    return False
                # P0_4_FIX: structural formats must be parseable
                _lx = x.lower()
                if _lx.endswith(".json"):
                    json.loads(_body)
                elif _lx.endswith((".html", ".xml")):
                    if not (_re.search(r"(?i)<[a-z][^>]*>", _body) and _re.search(r"(?i)</[a-z]+>", _body)):
                        return False
        return True
    except Exception:
        return False


def written_files(harness, traj, maxn=8):
    h = harness
    _re = h._re
    os = h.os
    _f = []
    try:
        for _t in (traj or []):
            if not isinstance(_t, dict) or not _t.get("ok"):
                continue
            _tn = str(_t.get("tool") or "")
            _a0 = _t.get("args") or {}
            if _tn in ("fs_write", "fs_edit", "file_put", "write_file") and isinstance(_a0, dict):
                _p0 = str(_a0.get("path") or _a0.get("file") or "")
                if _p0 and os.path.isfile(_p0):
                    _f.append(_p0)
            elif _tn in ("run", "shell", "bash") and isinstance(_a0, dict):
                _c0 = str(_a0.get("cmd") or _a0.get("command") or "")
                _tgts = []
                for _m0 in _re.finditer(r"(?:>>?|\btee\s+(?:-a\s+)?)\s*(/[^\n\"'<>|;&]+\.[A-Za-z0-9]{1,5})", _c0):
                    _tgts.append(_m0.group(1))
                for _p1 in _tgts[:8]:
                    _p1 = _p1.strip()
                    if os.path.isfile(_p1) and _p1 not in _f:
                        _f.append(_p1)
            elif _tn in ("multi_file_edit", "apply_patch") and isinstance(_a0, dict):
                _eds = _a0.get("edits") or []
                if isinstance(_eds, list):
                    for _e in _eds[:20]:
                        if isinstance(_e, dict) and _e.get("path") and os.path.isfile(str(_e["path"])):
                            _f.append(str(_e["path"]))
    except Exception:
        pass
    return list(dict.fromkeys(_f))[:maxn]


