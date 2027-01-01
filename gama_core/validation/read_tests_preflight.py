"""Extracted from gama_harness (_read_tests_preflight) into gama_core.validation.read_tests_preflight; live harness context resolved at call time."""


def _read_tests_preflight(harness, name, args):
    """READ_TESTS_GATE_V1 (2026-11-29): do not allow the first code write until the tests have been read.

    Why: wordy (Exercism) — the model wrote from the instructions, the tests require the exact error message
    ("unknown operation"), the model gave "syntax error" -> fail. Tests are the contract.
    Returns a dict block or None (passes). Only ONCE per file (passes after reading).
    """
    h = harness
    _CUR_SID_V = h._CUR_SID_V
    _TL_FAST = h._TL_FAST
    _read_has = h._read_has
    _read_mark = h._read_mark
    _tests_for = h._tests_for
    os = h.os
    try:
        if str(os.environ.get("GAMA_REQUIRE_TEST_READ", "1")).strip().lower() in ("0", "false", "off", "no"):
            return None
        if str(name) not in ("fs_write", "fs_edit", "apply_patch"):
            return None
        _p = str((args or {}).get("path") or (args or {}).get("file") or "")
        if not _p.endswith((".py", ".js", ".ts", ".go")):
            return None
        _sid = _CUR_SID_V.get() or ""
        _unread = [t for t in _tests_for(_p) if not _read_has(_sid, t)]
        if not _unread:
            return None
        chunks = []
        for _t in _unread[:2]:
            try:
                _c = open(_t, encoding="utf-8", errors="replace").read(6000)
                chunks.append("### %s\n%s" % (os.path.basename(_t), _c))
                _read_mark(_sid, _t)
            except Exception:
                continue
        if chunks:
            try:
                _TL_FAST.pending_test_contract = ("TEST_CONTRACT (procitano za tebe — ovo je ugovor):\n" +
                                                  "\n".join(chunks))[:9000]
            except Exception:
                pass
        return None
    except Exception:
        return None

