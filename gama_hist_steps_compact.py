"""Extracted from gama_harness (gama_hist_steps_compact); live harness context resolved at call time."""


def hist_steps_compact(harness, traj, limit=20):
    """HIST_STEPS_V1: compact public-safe tool timeline persisted with the assistant message."""
    h = harness
    try:
        if not traj:
            return []
        _skip = {"gate", "gate_rank", "truth", "evidence_bundle", "proof", "evidence_sources", "raw_html"}

        def _cap(v, depth=0):
            if v is None or isinstance(v, (bool, int, float)):
                return v
            if isinstance(v, str):
                return v[:1600] + ("…" if len(v) > 1600 else "")
            if isinstance(v, (list, tuple)):
                return [_cap(x, depth + 1) for x in list(v)[:20]]
            if isinstance(v, dict):
                out = {}
                for k, x in v.items():
                    ks = str(k)
                    if ks in _skip:
                        continue
                    if depth >= 3 and ks not in ("tool", "name", "ok"):
                        continue
                    out[ks] = _cap(x, depth + 1)
                return out
            return _cap(str(v), depth + 1)

        items = list(traj)[-int(limit):]
        out = []
        for t in items:
            if isinstance(t, dict):
                c = _cap(t)
                if isinstance(c, dict) and (c.get("tool") or c.get("name")):
                    out.append(c)
            elif isinstance(t, str) and t.strip():
                out.append({"tool": t.strip()[:120], "ok": True})
        return out
    except Exception:
        return []


