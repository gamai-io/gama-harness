"""Extracted from gama_harness (make_doc) into gama_core.tools.make_doc; live harness context resolved at call time."""


def make_doc(harness, kind="docx", title=None, paras=None, cols=None, rows=None, spec=None, table=None):
    """MAKE_DOC_V1 (SPLIT faza 3): logika u gama_tools.doc.make_doc (DI zavisnosti)."""
    h = harness
    WORKDIR = h.WORKDIR
    _LAST_DOCX_SID = h._LAST_DOCX_SID
    _cur_sid_now = h._cur_sid_now
    _u8_deep = h._u8_deep
    time = h.time
    from gama_tools.doc import make_doc as _md
    return _md(kind, title, paras, cols, rows, spec, table,
               u8_deep=_u8_deep, workdir=WORKDIR,
               on_docx=lambda sid, p: _LAST_DOCX_SID.__setitem__(sid, (time.time(), p)),
               cur_sid=_cur_sid_now)

