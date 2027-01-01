"""Extracted from gama_harness (_compact_archive_add) into gama_core.runtime.compact_archive_add; live harness context resolved at call time."""


def _compact_archive_add(harness, sid, msgs):
    """CTX_ARCHIVE_V1: messages removed by compaction are kept (audit; 0600, cap 400)."""
    h = harness
    _CK_ARCH = h._CK_ARCH
    _undo_open_write = h._undo_open_write
    json = h.json
    os = h.os
    time = h.time
    try:
        if not msgs:
            return 0
        _safe = __import__("hashlib").sha256(("cx|" + str(sid or "")).encode("utf-8", "replace")).hexdigest()[:24]
        os.makedirs(_CK_ARCH, mode=0o700, exist_ok=True)
        _fp = os.path.join(_CK_ARCH, _safe + ".jsonl")
        _lines = []
        for _m in msgs:
            if isinstance(_m, dict) and _m.get("role") in ("user", "assistant", "system", "tool"):
                _lines.append(json.dumps({"ts": int(time.time()), "role": _m.get("role"),
                                          "content": str(_m.get("content") or "")[:4000]},
                                         ensure_ascii=False))
        if not _lines:
            return 0
        _old = ""
        try:
            if os.path.isfile(_fp):
                with open(_fp, "r", encoding="utf-8", errors="replace") as _f:
                    _old = _f.read()
        except Exception:
            _old = ""
        _all = (_old + "\n".join(_lines) + "\n").splitlines()
        _all = _all[-400:]
        _undo_open_write(_fp, "\n".join(_all) + "\n")
        return len(_lines)
    except Exception:
        return 0

