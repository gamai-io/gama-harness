"""Extracted from gama_harness (gama_chat_first_backfill); live harness context resolved at call time."""


def chat_first_backfill(harness, text, out):
    """CHAT_FIRST_BACKFILL_V1: if the agent answered briefly ('saved to file') and the user did not ask for a file,
    insert the content of the written file into the answer (the document remains, but chat has the full answer)."""
    h = harness
    _FILE_INTENT_RE = h._FILE_INTENT_RE
    _re = h._re
    json = h.json
    os = h.os
    try:
        if not isinstance(out, dict):
            return out
        t = str(text or "")
        if _FILE_INTENT_RE.search(t):
            return out
        say = str(out.get("say") or "")
        traj = out.get("trajectory") or []
        path = ""
        for it in reversed(traj):
            nm = str((it or {}).get("tool") or (it or {}).get("name") or "")
            if nm not in ("fs_write", "file_put", "make_doc", "make_pdf", "make_xlsx", "write_file"):
                continue
            a = (it or {}).get("args") or {}
            if isinstance(a, str):
                try:
                    a = json.loads(a)
                except Exception:
                    a = {}
            path = str((a or {}).get("path") or (a or {}).get("file") or (a or {}).get("out") or "")
            if not path:
                try:
                    _blob = json.dumps(it, ensure_ascii=False)
                    _m = _re.search(r"(/(?:[^\s\"',]+)\.(?:docx|pdf|md|txt|xlsx))", _blob)
                    if _m:
                        path = _m.group(1)
                except Exception:
                    path = ""
            if path:
                break
        if not path or not os.path.exists(path):
            return out
        body = ""
        try:
            if path.lower().endswith(".docx"):
                import docx  # type: ignore
                body = "\n".join(p.text for p in docx.Document(path).paragraphs if str(p.text).strip())
            elif path.lower().endswith(".pdf"):
                from pypdf import PdfReader  # type: ignore
                body = "\n".join((pg.extract_text() or "") for pg in PdfReader(path).pages)
            else:
                body = open(path, encoding="utf-8", errors="replace").read()
        except Exception:
            body = ""
        body = str(body).strip()
        if len(body) < 80:
            return out
        if body[:200] and body[:200] in say:
            return out
        out["say"] = say.rstrip() + "\n\n---\n**Sadržaj fajla `%s`:**\n\n%s" % (path, body[:4500])
        out["chat_first_backfill"] = path
    except Exception:
        pass
    return out


