"""Extracted from gama_harness (_ct_index_read_disk) into gama_core.storage.ct_index_read_disk; live harness context resolved at call time."""


def _ct_index_read_disk(harness):
    h = harness
    CHANGES_INDEX = h.CHANGES_INDEX
    json = h.json
    try:
        with open(CHANGES_INDEX, "r", encoding="utf-8") as _f:
            _d = json.load(_f)
        return _d if isinstance(_d, list) else []
    except Exception:
        return []

