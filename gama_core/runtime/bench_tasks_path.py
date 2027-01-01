"""Extracted from gama_harness (_bench_tasks_path) into gama_core.runtime.bench_tasks_path; live harness context resolved at call time."""


def _bench_tasks_path(harness):
    """TASKS_PATH_RESOLVER_V1 (2026-12-08, proof bench62 gama-cpu1: `swe_lite_tasks.json` was
    only in /tmp/swebench/bench (GAMA_BENCH_DIR), while GETATTR/FIX_BUNDLE/SHOWFIXTURES looked for
    workspace/bench/ -> node=- -> deterministic fixes did NOT work on that node)."""
    h = harness
    os = h.os
    __file__ = h.__file__
    try:
        _bd = str(os.environ.get("GAMA_BENCH_DIR") or "").strip()
        if _bd:
            _p = os.path.join(_bd, "swe_lite_tasks.json")
            if os.path.isfile(_p):
                return _p
        _p2 = os.path.join(os.path.dirname(os.path.abspath(__file__)), "bench", "swe_lite_tasks.json")
        if os.path.isfile(_p2):
            return _p2
        _p3 = "/tmp/swebench/bench/swe_lite_tasks.json"
        if os.path.isfile(_p3):
            return _p3
        return _p2
    except Exception:
        return ""

