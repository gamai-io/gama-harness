"""Extracted from gama_harness (gama_inspect_tools); live harness context resolved at call time."""


def inspect_file(harness, args):
    """INSPECT_FILE_V1 (2026-11-29): single tool that RETURNS CONTENT, not just type.

    Why: model spent steps on bash + manual parsing (csv/zip/json) for xlsx/docx/pdf.
    Now: xlsx -> values (data_only), dimensions, sums/min/max per numeric column;
    docx -> paragraphs + TABLES (rows); pdf -> text (pdftotext/pypdf) + page count;
    csv/json -> shape + head + numeric statistics.
    """
    h = harness
    _fs_deny_name = h._fs_deny_name
    _fs_ok = h._fs_ok
    json = h.json
    subprocess = h.subprocess
    try:
        import os as _os
        a0 = args if isinstance(args, dict) else {}
        path = str(a0.get("path") or a0.get("file") or "").strip()
        if not path or not _os.path.isfile(path):
            return {"ok": False, "err": "inspect_file: file does not exist: %s" % path[:200]}
        try:
            if not _fs_ok(path):
                return {"ok": False, "err": "inspect_file: path not allowed: %s" % path[:160]}
            if _fs_deny_name(path):
                return {"ok": False, "err": "inspect_file: secret path is blocked"}
        except Exception:
            pass
        ext = _os.path.splitext(path)[1].lower()
        max_rows = int(a0.get("max_rows") or 40)
        out = []
        meta = {"path": path, "kind": ext.lstrip("."), "bytes": _os.path.getsize(path)}
        if ext in (".xlsx", ".xlsm"):
            import openpyxl
            wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
            meta["sheets"] = list(wb.sheetnames)
            for sn in wb.sheetnames[:int(a0.get("max_sheets") or 5)]:
                ws = wb[sn]
                rows = []
                _stats_rows = []
                for _ri, r in enumerate(ws.iter_rows(values_only=True)):
                    if len(rows) < max_rows:
                        rows.append([("" if v is None else v) for v in r])
                    if len(_stats_rows) < 5000:
                        _stats_rows.append(r)
                    if len(rows) >= max_rows and len(_stats_rows) >= 5000:
                        break
                out.append("### sheet: %s  (dims=%sx%s)" % (sn, ws.max_row, ws.max_column))
                for r in rows[:max_rows]:
                    out.append(" | ".join(str(x)[:40] for x in r))
                # numericne statistike po koloni
                try:
                    import math as _m
                    ncol = max((len(r) for r in rows), default=0)
                    for ci in range(min(ncol, 12)):
                        vals = []
                        for r in _stats_rows[1:]:
                            if ci < len(r) and isinstance(r[ci], (int, float)) and not isinstance(r[ci], bool):
                                vals.append(float(r[ci]))
                        if len(vals) >= 3:
                            sm = sum(vals)
                            out.append("  [stats] col %d: n=%d sum=%.4f min=%.4f max=%.4f" % (
                                ci + 1, len(vals), sm, min(vals), max(vals)))
                except Exception:
                    pass
            try:
                wb.close()
            except Exception:
                pass
        elif ext == ".docx":
            import docx
            doc = docx.Document(path)
            paras = [p.text.strip() for p in doc.paragraphs if p.text and p.text.strip()]
            meta["paragraphs"] = len(paras)
            meta["tables"] = len(doc.tables)
            out.append("## paragraphs (%d)" % len(paras))
            for t in paras[:int(a0.get("max_paras") or 40)]:
                out.append(t[:300])
            for ti, tb in enumerate(doc.tables[:5], 1):
                out.append("## table %d (%d rows x %d cols)" % (ti, len(tb.rows), len(tb.columns)))
                for row in tb.rows[:max_rows]:
                    out.append(" | ".join(c.text.strip()[:40] for c in row.cells))
        elif ext == ".pdf":
            data = ""
            try:
                p = subprocess.run(["pdftotext", "-layout", path, "-"], capture_output=True, text=True, timeout=60)
                data = p.stdout or ""
            except Exception:
                data = ""
            pages = 0
            if not data.strip():
                try:
                    from pypdf import PdfReader
                    rd = PdfReader(path)
                    pages = len(rd.pages)
                    data = "\n".join((pg.extract_text() or "") for pg in rd.pages[:10])
                except Exception as e:
                    return {"ok": False, "err": "pdf: %s" % str(e)[:150], "meta": meta}
            meta["chars"] = len(data)
            out.append("## pdf text (%d chars)" % len(data))
            out.append(data[:int(a0.get("max_chars") or 12000)])
        elif ext in (".csv", ".tsv"):
            import csv as _csv
            delim = "\t" if ext == ".tsv" else ","
            with open(path, newline="", encoding="utf-8", errors="replace") as f:
                rd = list(_csv.reader(f, delimiter=delim))
            meta["rows"] = len(rd)
            meta["cols"] = len(rd[0]) if rd else 0
            out.append("## csv (%d rows x %d cols)" % (meta["rows"], meta["cols"]))
            for r in rd[:max_rows]:
                out.append(" | ".join(str(x)[:40] for x in r))
        elif ext == ".json":
            d = json.load(open(path, encoding="utf-8", errors="replace"))
            if isinstance(d, dict):
                meta["keys"] = list(d.keys())[:20]
            elif isinstance(d, list):
                meta["len"] = len(d)
            out.append("## json")
            out.append(json.dumps(d, ensure_ascii=False)[:int(a0.get("max_chars") or 8000)])
        else:
            txt = open(path, encoding="utf-8", errors="replace").read(int(a0.get("max_chars") or 8000))
            meta["chars"] = len(txt)
            out.append("## text")
            out.append(txt)
        body = "\n".join(out)[:int(a0.get("max_chars_total") or 20000)]
        return {"ok": True, "meta": meta, "say": body, "path": path}
    except Exception as e:
        return {"ok": False, "err": "inspect_file: %s" % str(e)[:200]}


