"""gama_tools/doc.py — make_doc (Word/Excel) izdvojeno iz monolita (SPLIT faza 3).

Zavisnosti se prosljedjuju (DI): u8_deep, workdir, on_docx, cur_sid.
"""

import base64
import json
import os
import subprocess


def make_doc(kind="docx", title=None, paras=None, cols=None, rows=None, spec=None, table=None, *,
             u8_deep=None, workdir="/opt/gama-harness", on_docx=None, cur_sid=None):
    if isinstance(spec, dict):
        s = dict(spec)
    else:
        s = {"kind": (kind or "docx").strip().lower()}
        if title:
            s["title"] = title
        if paras:
            s["paras"] = paras if isinstance(paras, list) else [paras]
        if cols:
            s["cols"] = cols
        if rows:
            s["rows"] = rows
    tbl = table if isinstance(table, dict) else (s.get("table") if isinstance(s.get("table"), dict) else None)
    if tbl:
        if not s.get("cols"):
            s["cols"] = tbl.get("cols")
        if not s.get("rows"):
            s["rows"] = tbl.get("rows")
    if s.get("kind") not in ("docx", "xlsx"):
        return {"ok": False, "err": "kind mora biti docx ili xlsx"}
    if u8_deep:
        try:
            s = u8_deep(s)
        except Exception:
            pass
    arg = base64.b64encode(json.dumps(s, ensure_ascii=False).encode("utf-8")).decode("ascii")
    script = os.path.join(workdir, "gama_make_doc.py")
    try:
        p = subprocess.run(["python3", script, arg], capture_output=True, timeout=120)
        data = json.loads((p.stdout or b"").decode("utf-8", "replace") or "{}")
    except Exception as e:
        return {"ok": False, "err": "make_doc: %s" % e}
    if not data.get("ok"):
        return {"ok": False, "err": data.get("err") or "doc greska"}
    path = data.get("path")
    tables = data.get("tables")
    want_tbl = bool(s.get("cols") or (isinstance(s.get("table"), dict) and s["table"].get("cols")))
    if s.get("kind") == "docx":
        def _count(_p):
            try:
                import docx as _dx
                return len(_dx.Document(_p).tables)
            except Exception:
                return None
        cnt = _count(path)
        if want_tbl and not cnt:
            try:
                p2 = subprocess.run(["python3", script, arg], capture_output=True, timeout=120)
                d2 = json.loads((p2.stdout or b"").decode("utf-8", "replace") or "{}")
                if d2.get("ok") and d2.get("path"):
                    c2 = _count(d2["path"])
                    if c2:
                        path, data, cnt = d2["path"], d2, c2
            except Exception:
                pass
        if want_tbl and not cnt:
            return {"ok": False, "err": "docx nema tabelu (tables=0) iako je cols/rows dat",
                    "path": path, "tables": 0, "retried": True}
        if cnt is not None:
            tables = cnt
        try:
            if on_docx and cur_sid:
                on_docx(str(cur_sid() or ""), path)
        except Exception:
            pass
    return {"ok": True, "path": path, "bytes": data.get("bytes"), "tables": tables,
            "url": "/download?path=%s" % path, "file_marker": "[FILE: %s]" % path}


def make_pdf(title=None, paras=None, docx_path=None, cols=None, rows=None, table=None, *,
             requests=None, fs_ok=None, workdir="/opt/gama-harness",
             get_last_docx=None, set_last_file=None, cache_max_age=900, pdf_url=None):
    """MAKE_PDF_V1 (DI): docx -> PDF via conversion; takes the latest docx from the session if none is specified."""
    if requests is None:
        return {"ok": False, "err": "requests nije instaliran"}
    import os as _os
    import time as _time
    dx = docx_path
    if not dx or not _os.path.exists(dx) or (fs_ok and not fs_ok(dx)):
        recent = None
        try:
            recent = get_last_docx() if get_last_docx else None
            if recent and (_time.time() - float(recent[0])) > cache_max_age:
                recent = None
            if recent and not _os.path.isfile(recent[1]):
                recent = None
        except Exception:
            recent = None
        explicit = bool(title or paras or cols or rows or table)
        if recent and not explicit:
            dx = recent[1]
        else:
            md = make_doc("docx", title or "Dokument", paras or [], cols, rows, None, table,
                          workdir=workdir)
            if not md.get("ok"):
                return {"ok": False, "err": "docx: %s" % md.get("err")}
            dx = md.get("path")
    tables = None
    try:
        import docx as _dxp
        tables = len(_dxp.Document(dx).tables)
    except Exception:
        tables = None
    url = pdf_url or "http://127.0.0.1:8096/pdf"
    try:
        with open(dx, "rb") as fh:
            r = requests.post(url, files={"file": (_os.path.basename(dx), fh)}, timeout=180)
        if r.ok and r.content and r.content[:4] == b"%PDF":
            d = _os.path.join(workdir, "out")
            _os.makedirs(d, exist_ok=True)
            local = _os.path.join(d, _os.path.splitext(_os.path.basename(dx))[0] + ".pdf")
            with open(local, "wb") as w:
                w.write(r.content)
            if set_last_file:
                try:
                    set_last_file(local)
                except Exception:
                    pass
            return {"ok": True, "file": local, "bytes": len(r.content), "docx": dx, "tables": tables,
                    "file_marker": "[FILE: %s]" % local,
                    "download": "/download?path=" + local, "say": "PDF napravljen.\n\n[FILE: %s]" % local}
        return {"ok": False, "err": "pdf http %s" % r.status_code, "docx": dx, "tables": tables}
    except Exception as e:
        return {"ok": False, "err": "pdf: %s" % str(e)[:150], "docx": dx, "tables": tables}
