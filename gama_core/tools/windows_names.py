"""Extracted from gama_harness (_windows_names) into gama_core.tools.windows_names; live harness context resolved at call time."""


def _windows_names(harness, res):
    """WINDOWS_PARSE_V1: extract window names from the HC 'windows' response (list of str/dict OR string)."""
    h = harness
    try:
        out = res
        if isinstance(out, dict) and "out" in out:
            out = out.get("out")
        if isinstance(out, dict) and isinstance(out.get("out"), dict):
            out = out.get("out")
        wins = out.get("windows") if isinstance(out, dict) else (out if isinstance(out, str) else None)
        names = []
        if isinstance(wins, list):
            for w in wins:
                if isinstance(w, dict):
                    _t = w.get("title") or w.get("name") or w.get("window") or ""
                    if str(_t).strip():
                        names.append(str(_t).strip())
                elif w and str(w).strip():
                    names.append(str(w).strip())
        elif isinstance(wins, str):
            names = [ln.strip() for ln in wins.splitlines() if ln.strip()]
        return names
    except Exception:
        return []

