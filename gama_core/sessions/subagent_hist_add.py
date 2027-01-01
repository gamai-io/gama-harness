"""Extracted from gama_harness (_subagent_hist_add) into gama_core.sessions.subagent_hist_add; live harness context resolved at call time."""


def _subagent_hist_add(harness, rec):
    h = harness
    _SUBAGENT_HIST_FILE = h._SUBAGENT_HIST_FILE
    _SUBAGENT_HIST_LOCK = h._SUBAGENT_HIST_LOCK
    _subagent_hist_load = h._subagent_hist_load
    _threading = h._threading
    json = h.json
    os = h.os
    try:
        if not isinstance(rec, dict):
            return
        _sid = str(rec.get("sub_sid") or rec.get("id") or "")
        if not _sid:
            return
        with _SUBAGENT_HIST_LOCK:
            _h = _subagent_hist_load()
            _h[_sid] = dict(rec)
            try:
                if len(_h) > 200:
                    for _k in [k for k in sorted(_h, key=lambda k: float((_h.get(k) or {}).get("ts") or 0))][:len(_h) - 200]:
                        _h.pop(_k, None)
                os.makedirs(os.path.dirname(_SUBAGENT_HIST_FILE) or ".", exist_ok=True)
                _tmp = _SUBAGENT_HIST_FILE + ".tmp.%d.%d" % (os.getpid(), _threading.get_ident())
                with open(_tmp, "w", encoding="utf-8") as _f:
                    json.dump(_h, _f, ensure_ascii=False, default=str)
                try:
                    os.chmod(_tmp, 0o600)
                except Exception:
                    pass
                os.replace(_tmp, _SUBAGENT_HIST_FILE)
            except Exception:
                pass
    except Exception:
        pass

