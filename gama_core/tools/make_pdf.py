"""Extracted from gama_harness (make_pdf) into gama_core.tools.make_pdf; live harness context resolved at call time."""


def make_pdf(harness, title=None, paras=None, docx_path=None, cols=None, rows=None, table=None):
    """MAKE_PDF_V1 (SPLIT faza 3): logika u gama_tools.doc.make_pdf (DI zavisnosti)."""
    h = harness
    WORKDIR = h.WORKDIR
    _LAST_DOCX_SID = h._LAST_DOCX_SID
    _LAST_FILE = h._LAST_FILE
    _cur_sid_now = h._cur_sid_now
    _fs_ok = h._fs_ok
    requests = h.requests
    from gama_tools.doc import make_pdf as _mp
    return _mp(title, paras, docx_path, cols, rows, table,
               requests=requests, fs_ok=_fs_ok, workdir=WORKDIR,
               get_last_docx=lambda: _LAST_DOCX_SID.get(str(_cur_sid_now() or "")),
               set_last_file=lambda p: _LAST_FILE.__setitem__(0, p))

