"""Extracted from gama_harness (_ui_tabs_set) into gama_core.runtime.ui_tabs_set; live harness context resolved at call time."""


def _ui_tabs_set(harness, token, tabs, active):
    h = harness
    _UI_TABS_FILE = h._UI_TABS_FILE
    _UI_TABS_LOCK = h._UI_TABS_LOCK
    _ui_key = h._ui_key
    json = h.json
    os = h.os
    time = h.time
    try:
        with _UI_TABS_LOCK:
            _d = {}
            if os.path.isfile(_UI_TABS_FILE):
                try:
                    with open(_UI_TABS_FILE, "r", encoding="utf-8") as _f:
                        _x = json.load(_f)
                    if isinstance(_x, dict):
                        _d = _x
                except Exception:
                    try:
                        os.replace(_UI_TABS_FILE, _UI_TABS_FILE + ".bak.%d" % int(time.time()))
                    except Exception:
                        pass
                    _d = {}
            _uk = _ui_key(token)
            _d.pop(_uk, None)  # UI_TABS_LRU_V1: refresh recency
            _d[_uk] = {"tabs": [str(x)[:160] for x in (tabs or []) if str(x).strip()][:20],
                       "active": str(active or "")[:160], "ts": int(time.time())}
            if len(_d) > 1000:
                for _k in list(_d.keys())[:-1000]:
                    _d.pop(_k, None)
            _tmp = _UI_TABS_FILE + ".tmp"
            with open(_tmp, "w", encoding="utf-8") as _f:
                json.dump(_d, _f, ensure_ascii=False)
            try:
                os.chmod(_tmp, 0o600)
            except Exception:
                pass
            os.replace(_tmp, _UI_TABS_FILE)
            return True
    except Exception:
        return False

