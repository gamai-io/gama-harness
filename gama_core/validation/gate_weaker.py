"""Extracted from gama_harness (_gate_weaker) into gama_core.validation.gate_weaker; live harness context resolved at call time."""


def _gate_weaker(harness, o, rank):
    """GATE_PRECEDENCE_RANKED_V1: True if no reported gate is stronger than `rank`."""
    h = harness
    try:
        import gama_truth as _GTw
        _g = [g for g in ((o or {}).get("gates") or []) if isinstance(g, dict)]
        _top = max([int(g.get("rank") or 0) for g in _g] or [0])
        _cur = int((o or {}).get("gate_rank") or 0)
        if not _cur and (o or {}).get("gate"):
            _cur = _GTw.rank_of((o or {}).get("gate"))
        return max(_top, _cur) < int(rank)
    except Exception:
        return False

