"""Extracted from gama_harness (_run_ident) into gama_core.runtime.run_ident; live harness context resolved at call time."""


def _run_ident(harness):
    h = harness
    _RUN_ID = h._RUN_ID
    _VERSION_FALLBACK = h._VERSION_FALLBACK
    _VERSION_FILE = h._VERSION_FILE
    _file_sha16 = h._file_sha16
    os = h.os
    time = h.time
    __file__ = h.__file__
    if not _RUN_ID["ver"]:
        _v = _VERSION_FALLBACK
        try:
            with open(_VERSION_FILE, "r", encoding="utf-8", errors="replace") as _fh:
                _v = str(_fh.readline() or "").strip() or _VERSION_FALLBACK
        except Exception:
            pass
        _RUN_ID["ver"] = _v
        try:
            import gama_build as _GB
            _bi = _GB.identity(os.path.dirname(os.path.abspath(__file__)))
            _RUN_ID["sha"] = _bi.get("build") or _file_sha16(os.path.abspath(__file__))
            _RUN_ID["files"] = _bi.get("files") or {}
        except Exception:
            _RUN_ID["sha"] = _file_sha16(os.path.abspath(__file__))
        _RUN_ID["started"] = time.time()
    return _RUN_ID

