"""Extracted from gama_harness (try_fast_export) into gama_core.fastpath.try_fast_export; live harness context resolved at call time."""


def try_fast_export(harness, text):
    h = harness
    DATA_DIR = h.DATA_DIR
    NODES = h.NODES
    _LAST_FILE = h._LAST_FILE
    _cur_sid_now = h._cur_sid_now
    _export_to = h._export_to
    _fastpath_off = h._fastpath_off
    _folda = h._folda
    log = h.log
    os = h.os
    time = h.time
    if _fastpath_off():
        return None
    """EXPORT_V1: 'export/posalji/prebaci na <masina>' -> prekopira zadnji fajl na Desktop te masine."""
    try:
        t=(text or "").lower()
        if any(k in t for k in ("generisi","generiši","napravi","kreiraj","nacrtaj","naslikaj","napisi","napiši","izradi")):
            return None
        _send = any(k in t for k in ("export","prebaci","posalji","pošalji","poslaji","prekopiraj","skini","download"))
        if not _send:
            return None
        node=None
        for n in NODES:
            if n in _folda(t):
                node=n; break
        _desk = ("na desktop" in t) or ("na radnu povrsinu" in t) or ("na radnu površinu" in t)
        if not node and not _desk:
            return None
        _content = any(k in t for k in ("ponud","pdf","fajl","file","dokument","izvjestaj","izvještaj","word","excel","racun","račun","slik","sliku","slike","report","dok"))
        if not _content and not any(k in t for k in ("export","skini","download","prekopiraj")):
            return None
        node=node or "workstation"
        src=_LAST_FILE[0]
        if not src or not os.path.exists(src):
            d=os.path.join(DATA_DIR, "out")
            try:
                _doc = (".pdf",".docx",".xlsx",".pptx",".csv",".txt",".md",".png",".jpg",".jpeg")
                _bad = (".db",".jsonl",".log",".pyc",".part",".tmp")
                fs=[os.path.join(d,f) for f in os.listdir(d) if os.path.isfile(os.path.join(d,f))]
                fs=[f for f in fs if not os.path.basename(f).startswith("_")
                    and os.path.splitext(f)[1].lower() not in _bad]
                fs.sort(key=os.path.getmtime, reverse=True)
                _docs=[f for f in fs if os.path.splitext(f)[1].lower() in _doc]
                for _c in (_docs or fs)[:5]:
                    if (not _cur_sid_now()) or (time.time()-os.path.getmtime(_c) <= 7200):
                        src=_c; break
            except Exception:
                src=None
        if not src or not os.path.exists(src):
            return None
        return _export_to(node, src)
    except Exception as e:
        log("try_fast_export greska: %s"%str(e)[:120]); return None

