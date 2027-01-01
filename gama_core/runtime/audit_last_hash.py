"""Extracted from gama_harness (_audit_last_hash) into gama_core.runtime.audit_last_hash; live harness context resolved at call time."""


def _audit_last_hash(harness):
    h = harness
    DATA_DIR = h.DATA_DIR
    json = h.json
    os = h.os
    try:
        _p = os.path.join(DATA_DIR, "out", "audit.jsonl")
        with open(_p, "rb") as _f:
            _f.seek(0, 2); _sz = _f.tell(); _f.seek(max(0, _sz - 8192))
            _lines = _f.read().splitlines()
        for _ln in reversed(_lines):
            try:
                _h = json.loads(_ln.decode("utf-8", "replace")).get("hash")
                if _h and len(str(_h)) == 64:
                    return str(_h)
            except Exception:
                continue
    except Exception:
        pass
    return "0" * 64

