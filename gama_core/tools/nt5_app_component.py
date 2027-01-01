"""Extracted from gama_harness (_nt5_app_component) into gama_core.tools.nt5_app_component; live harness context resolved at call time."""


def _nt5_app_component(harness, app):
    h = harness
    _NT5_APPS = h._NT5_APPS
    _folda = h._folda
    _a = str(app or "").strip()
    if not _a:
        return "", ""
    _k = _folda(_a.lower()).replace(" ", "_")
    if _k in _NT5_APPS:
        return _NT5_APPS[_k]
    if "/" in _a:
        return _a.split("/", 1)[0], _a
    if "." in _a:
        return _a, _a + "/.Main"
    return "", ""

