"""Extracted from gama_harness (_ui_tabs_purge_sid) into gama_core.runtime.ui_tabs_purge_sid; live harness context resolved at call time."""


def _ui_tabs_purge_sid(harness, sid):
    h = harness
    _UI_TABS_FILE = h._UI_TABS_FILE
    _UI_TABS_LOCK = h._UI_TABS_LOCK
    json = h.json
    os = h.os
    try:
        _sid = str(sid or "")
        if not _sid:
            return
        with _UI_TABS_LOCK:
            if not os.path.isfile(_UI_TABS_FILE):
                return
            with open(_UI_TABS_FILE, "r", encoding="utf-8") as _f:
                _d = json.load(_f)
            if not isinstance(_d, dict):
                return
            _ch = False
            for _k, _v in _d.items():
                if not isinstance(_v, dict):
                    continue
                _t = _v.get("tabs")
                if isinstance(_t, list):
                    _nt = [x for x in _t if str(x) != _sid]
                    if len(_nt) != len(_t):
                        _v["tabs"] = _nt
                        _ch = True
                if str(_v.get("active") or "") == _sid:
                    _t2 = _v.get("tabs") if isinstance(_v.get("tabs"), list) else []
                    _v["active"] = str(_t2[-1]) if _t2 else ""
                    _ch = True
            if _ch:
                _tmp = _UI_TABS_FILE + ".tmp"
                with open(_tmp, "w", encoding="utf-8") as _f:
                    json.dump(_d, _f, ensure_ascii=False)
                try:
                    os.chmod(_tmp, 0o600)
                except Exception:
                    pass
                os.replace(_tmp, _UI_TABS_FILE)
    except Exception:
        pass

