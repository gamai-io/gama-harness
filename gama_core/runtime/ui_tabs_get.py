"""Extracted from gama_harness (_ui_tabs_get) into gama_core.runtime.ui_tabs_get; live harness context resolved at call time."""


def _ui_tabs_get(harness, token):
    h = harness
    _UI_TABS_FILE = h._UI_TABS_FILE
    _UI_TABS_LOCK = h._UI_TABS_LOCK
    _ui_key = h._ui_key
    json = h.json
    os = h.os
    try:
        with _UI_TABS_LOCK:
            if not os.path.isfile(_UI_TABS_FILE):
                return {"tabs": [], "active": ""}
            with open(_UI_TABS_FILE, "r", encoding="utf-8") as _f:
                _d = json.load(_f)
            _r = (_d or {}).get(_ui_key(token)) if isinstance(_d, dict) else None
            if isinstance(_r, dict):
                return {"tabs": [str(x) for x in (_r.get("tabs") or [])][:20],
                        "active": str(_r.get("active") or "")}
    except Exception:
        pass
    return {"tabs": [], "active": ""}

