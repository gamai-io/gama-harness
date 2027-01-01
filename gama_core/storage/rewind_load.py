"""Extracted from gama_harness (_rewind_load) into gama_core.storage.rewind_load; live harness context resolved at call time."""


def _rewind_load(harness, sid):
    h = harness
    _rewind_path = h._rewind_path
    json = h.json
    _out = []
    try:
        with open(_rewind_path(sid), "r", encoding="utf-8", errors="replace") as _fh:
            for _line in _fh:
                _line = _line.strip()
                if not _line:
                    continue
                try:
                    _r = json.loads(_line)
                    if isinstance(_r, dict):
                        _out.append(_r)
                except Exception:
                    pass
    except Exception:
        pass
    return _out

