"""Extracted from gama_harness (_code_paths_from) into gama_core.tools.code_paths_from; live harness context resolved at call time."""


def _code_paths_from(harness, text, traj=None):
    h = harness
    _re = h._re
    try:
        out = []
        for _m in _re.finditer(r"(?<![\w:/.-])(/[^\s,;:'\")\]]+)", str(text or "")):
            _p = _m.group(1).rstrip(".,)")
            if _p and _p not in out:
                out.append(_p)
        for _t in (traj or []):
            _a = _t.get("args") or {}
            for _k in ("path", "file", "target", "dst", "src", "cwd"):
                _v = _a.get(_k)
                if isinstance(_v, str) and _v.startswith("/") and _v not in out:
                    out.append(_v)
        return out[:20]
    except Exception:
        return []

