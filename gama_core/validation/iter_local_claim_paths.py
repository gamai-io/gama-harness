"""Extracted from gama_harness (_iter_local_claim_paths) into gama_core.validation.iter_local_claim_paths; live harness context resolved at call time."""


def _iter_local_claim_paths(harness, text, rx):
    """URL_PATH_NOT_LOCAL_V2 (2026-12-15, live audit): return only real local paths.
    Skips URL/domain fragments (cs.umd.edu/~abadi/papers/x.pdf -> /papers/x.pdf) and
    relative paths (tools/bench_list_vs_dict.py -> /bench_list_vs_dict.py) where the match
    starts inside a larger token (previous char is a letter/digit/._~-/)."""
    h = harness
    try:
        t = str(text or "")
        for m in rx.finditer(t):
            _p = m.group(1) if m.groups() else m.group(0)
            _st = m.start(1) if m.groups() else m.start()
            _prev = t[_st - 1] if _st > 0 else ""
            if _prev and (str(_prev).isalnum() or str(_prev) in "_.~-/"):
                continue
            yield _p
    except Exception:
        return

