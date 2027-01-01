"""Extracted from gama_harness (_plans_prune) into gama_core.agent.plans_prune; live harness context resolved at call time."""


def _plans_prune(harness, max_files=300):
    """PLANS_PRUNE_V1: zadrzi najnovijih N plan fajlova."""
    h = harness
    PLANS_DIR = h.PLANS_DIR
    os = h.os
    try:
        _fs = [os.path.join(PLANS_DIR, x) for x in os.listdir(PLANS_DIR) if x.endswith(".md")]
        if len(_fs) <= max_files:
            return 0
        _fs.sort(key=lambda p: os.path.getmtime(p))
        for _p in _fs[:len(_fs) - max_files]:
            try:
                os.remove(_p)
            except Exception:
                pass
        return len(_fs) - max_files
    except Exception:
        return 0

