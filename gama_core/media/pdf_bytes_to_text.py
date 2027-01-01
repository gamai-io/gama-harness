"""Extracted from gama_harness (_pdf_bytes_to_text) into gama_core.media.pdf_bytes_to_text; live harness context resolved at call time."""


def _pdf_bytes_to_text(harness, b, limit=6000, min_chars=40):
    """WEB_PDF_V1: extract text from already-fetched PDF bytes via pdftotext then pypdf."""
    h = harness
    _re = h._re
    os = h.os
    if not b:
        return ""
    txt = ""
    try:
        import subprocess, tempfile
        fd, p = tempfile.mkstemp(suffix=".pdf")
        os.close(fd)
        with open(p, "wb") as f:
            f.write(b)
        try:
            pr = subprocess.run(["pdftotext", "-layout", "-q", p, "-"],
                                capture_output=True, timeout=30)
            if pr.returncode == 0 and pr.stdout:
                txt = pr.stdout.decode("utf-8", "replace")
        finally:
            try:
                os.remove(p)
            except Exception:
                pass
    except Exception:
        txt = ""
    if len(txt.strip()) < 200:
        try:
            import io as _io
            try:
                import pypdf as _P
            except Exception:
                import PyPDF2 as _P
            rd = _P.PdfReader(_io.BytesIO(b))
            txt = "\n".join(((pg.extract_text() or "") for pg in rd.pages[:30]))
        except Exception:
            pass
    txt = _re.sub(r"[ \t\r\f\v]+", " ", txt or "")
    txt = _re.sub(r"\n\s*\n+", "\n", txt).strip()
    return txt[:limit] if len(txt) >= int(min_chars) else ""

