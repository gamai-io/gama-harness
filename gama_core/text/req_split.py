"""Extracted from gama_harness (_req_split) into gama_core.text.req_split; live harness context resolved at call time."""


def _req_split(harness, text):
    """REQ_CHECKLIST_V1: split numbered requirements (1) ... (2) ... or 1. 2. 3."""
    h = harness
    _re = h._re
    try:
        _t = str(text or "")
        _parts = _re.split(r"(?:\(\d{1,2}\)|(?:^|\s)\d{1,2}[.)]\s+)", _t)
        _parts = [x.strip(" ;,.-\n") for x in _parts if len(x.strip()) > 4]
        return _parts[:8] if len(_parts) >= 3 else []
    except Exception:
        return []

