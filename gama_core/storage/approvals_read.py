"""Extracted from gama_harness (_approvals_read) into gama_core.storage.approvals_read; live harness context resolved at call time."""


def _approvals_read(harness):
    h = harness
    APPROVALS_FILE = h.APPROVALS_FILE
    json = h.json
    try:
        with open(APPROVALS_FILE, "r", encoding="utf-8", errors="replace") as _fh:
            _d = json.load(_fh)
        if isinstance(_d, dict) and isinstance(_d.get("items"), dict):
            return {"version": 1, "items": _d["items"]}
    except Exception:
        pass
    return {"version": 1, "items": {}}

