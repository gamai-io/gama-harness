"""Extracted from gama_harness (_compact_archive_read) into gama_core.runtime.compact_archive_read; live harness context resolved at call time."""


def _compact_archive_read(harness, sid, limit=50):
    """CTX_RESTORE_V1: return the last N archived messages (what compaction removed)."""
    h = harness
    _CK_ARCH = h._CK_ARCH
    json = h.json
    os = h.os
    try:
        _safe = __import__("hashlib").sha256(("cx|" + str(sid or "")).encode("utf-8", "replace")).hexdigest()[:24]
        _fp = os.path.join(_CK_ARCH, _safe + ".jsonl")
        if not os.path.isfile(_fp):
            return []
        _rows = []
        with open(_fp, "r", encoding="utf-8", errors="replace") as _f:
            for _ln in _f:
                _ln = _ln.strip()
                if not _ln:
                    continue
                try:
                    _d = json.loads(_ln)
                except Exception:
                    continue
                if isinstance(_d, dict) and _d.get("role") in ("user", "assistant", "system", "tool"):
                    _rows.append({"role": _d["role"], "content": str(_d.get("content") or ""),
                                  "ts": _d.get("ts")})
        return _rows[-max(1, int(limit)):]
    except Exception:
        return []

