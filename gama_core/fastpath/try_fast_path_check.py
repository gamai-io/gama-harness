"""Extracted from gama_harness (try_fast_path_check) into gama_core.fastpath.try_fast_path_check; live harness context resolved at call time."""


def try_fast_path_check(harness, text):
    """PATH_CHECK_FP_V1: "does /path exist" -> deterministic yes/no (+ size)."""
    h = harness
    os = h.os
    try:
        import re as _rr
        t = str(text or "")
        # PATH_CHECK_SHORT_ONLY_V1 (CMP7): TASK.md/spec may contain "exists?" + quoted path; ne otimaj task prompt.
        if len(t.strip()) > 220 or "```" in t or _rr.search(r"(?i)(TASK\.md|solution\.py|implementiraj|implement\b|=====)", t):
            return None
        if not _rr.search(r"(?i)(postoji\s+li|da\s+li\s+postoji|provjeri\s+da\s+li\s+postoji|"
                          r"does\s+.{0,40}\s+exist|exists\?)", t):
            return None
        m = _rr.search(r"(/[^\s?`'\"<>]+)", t)
        if not m:
            return None
        p = m.group(1).rstrip(".,;")
        if os.path.exists(p):
            try:
                _sz = os.path.getsize(p)
            except Exception:
                _sz = 0
            return {"ok": True, "say": "Yes — `%s` exists (%d bytes)." % (p, _sz),
                    "steps": 0, "engine": "fast-path-check", "fastpath": "path_check",
                    "trajectory": [{"tool": "path_check", "ok": True, "args": {"path": p}}]}
        return {"ok": True, "say": "No — `%s` does not exist." % p,
                "steps": 0, "engine": "fast-path-check", "fastpath": "path_check",
                "trajectory": [{"tool": "path_check", "ok": True, "args": {"path": p}}]}
    except Exception:
        return None

