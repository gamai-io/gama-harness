"""Extracted from gama_harness (_sid_fact_get) into gama_core.memory.sid_fact_get; live harness context resolved at call time."""


def _sid_fact_get(harness, sid, include_history=False, original=False):
    h = harness
    _SID_FACTS = h._SID_FACTS
    _SID_FACTS_F = h._SID_FACTS_F
    _SID_FACTS_LOCK = h._SID_FACTS_LOCK
    _sid_fact_clean = h._sid_fact_clean
    json = h.json
    os = h.os
    try:
        try:  # SESSION_DB_V1: sid facts iz SQLite (latest key wins; include_history/original za stare)
            import gama_session as _GSg
            _GSg.migrate_json(_SID_FACTS_F, "session")
            _vf = _GSg.facts(str(sid), include_global=False, history=bool(include_history),
                             original=bool(original))
            if _vf:
                return list(_vf)
        except Exception:
            pass
        with _SID_FACTS_LOCK:
            _mtime = None
            try:
                _mtime = os.path.getmtime(_SID_FACTS_F)
            except Exception:
                pass
            if not _SID_FACTS or (_mtime is not None and _mtime != vars(harness).get("_SID_FACTS_MTIME")):
                try:
                    _disk = json.load(open(_SID_FACTS_F, encoding="utf-8"))
                    if isinstance(_disk, dict):
                        _SID_FACTS.clear()
                        _SID_FACTS.update({str(k): list(v) for k, v in _disk.items() if isinstance(v, list)})
                    vars(harness)["_SID_FACTS_MTIME"] = _mtime
                except Exception:
                    pass
            _raw = list(_SID_FACTS.get(str(sid)) or [])
            _out = []
            for _x in _raw:
                _c = _sid_fact_clean(_x)
                if _c and _c not in _out:
                    _out.append(_c)
            return _out
    except Exception:
        return []

