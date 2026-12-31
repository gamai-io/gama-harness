"""Extracted from gama_harness (gama_skeleton_make); live harness context resolved at call time."""


def skeleton_make(harness, text, contract, sid):
    """SKELETON_V1: create minimal VALID deliverables immediately (so zero isn't possible).

    Conservative: only if the text asks for CREATION (make/create/export/write/generate) and the file
    doesn't exist. Types: csv/json/md/txt/xlsx/docx (.py is NOT touched — the model writes it itself).
    """
    h = harness
    _SKEL_EXT = h._SKEL_EXT
    _SKEL_MADE = h._SKEL_MADE
    _re = h._re
    log = h.log
    os = h.os
    try:
        if str(os.environ.get("GAMA_SKELETON", "1")).strip().lower() in ("0", "false", "off", "no"):
            return []
        _t = str(text or "")
        _made = []
        for _p in (contract.get("deliverables") or [])[:4]:
            _p = str(_p)
            _ext = os.path.splitext(_p)[1].lower()
            if _ext not in _SKEL_EXT or os.path.exists(_p):
                continue
            # trazi create-verb blizu putanje
            _i = _t.find(_p)
            _ctx = _t[max(0, _i - 140): _i + len(_p) + 40].lower() if _i >= 0 else _t.lower()
            if not _re.search(r"(?i)(napravi|napisi|napi[sš]i|kreiraj|izvezi|upisi|upi[sš]i|generi[sš]i|"
                              r"sacuvaj|sa[cč]uvaj|export|create)", _ctx):
                continue
            try:
                os.makedirs(os.path.dirname(_p) or ".", exist_ok=True)
                if _ext == ".csv":
                    _m = _re.search(r"(?i)kolone?\s*[:=]\s*([A-Za-z0-9_, \t-]{2,120})", _t)
                    _hdr = ""
                    if _m:
                        _hdr = ",".join(x.strip() for x in _re.split(r",|\s{2,}", _m.group(1)) if x.strip())[:200]
                    if not _hdr:
                        continue
                    open(_p, "w", encoding="utf-8").write(_hdr + "\n")
                elif _ext == ".json":
                    open(_p, "w", encoding="utf-8").write("{}\n")
                elif _ext == ".md":
                    continue  # SKELETON_MD_SKIP_V1 (CMP3 X01): markdown report stub "# prompt title" made the model think the file existed and stopped real writing; model writes .md itself
                elif _ext == ".txt":
                    continue
                elif _ext == ".xlsx":
                    import openpyxl
                    wb = openpyxl.Workbook()
                    ws = wb.active
                    _m = _re.search(r"(?i)kolone?\s*[:=]\s*([A-Za-z0-9_, \t-]{2,160})", _t)
                    if _m:
                        ws.append([x.strip() for x in _re.split(r",", _m.group(1)) if x.strip()][:10])
                    wb.save(_p)
                elif _ext == ".docx":
                    import docx
                    doc = docx.Document()
                    _title = " ".join(_t.strip().splitlines()[0].split())[:80]
                    if _title:
                        doc.add_heading(_title, level=1)
                    doc.save(_p)
                _made.append(_p)
                try:
                    _SKEL_MADE.add(_p)
                except Exception:
                    pass
            except Exception:
                continue
        if _made:
            try:
                log("SKELETON_V1: napravljeno %d (%s)" % (len(_made), ", ".join(os.path.basename(x) for x in _made[:4])))
            except Exception:
                pass
        return _made
    except Exception:
        return []


