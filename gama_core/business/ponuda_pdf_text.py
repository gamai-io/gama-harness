"""Extracted from gama_harness (_ponuda_pdf_text) into gama_core.business.ponuda_pdf_text; live harness context resolved at call time."""


def _ponuda_pdf_text(harness, path):
    h = harness
    try:
        import subprocess as _sp
        p = _sp.run(["pdftotext", "-layout", str(path), "-"], capture_output=True, text=True, timeout=30)
        if p.returncode == 0 and (p.stdout or "").strip():
            return p.stdout
    except Exception:
        pass
    try:
        import pypdf as _pp
        r = _pp.PdfReader(str(path))
        return "\n".join((pg.extract_text() or "") for pg in r.pages)
    except Exception:
        return ""

