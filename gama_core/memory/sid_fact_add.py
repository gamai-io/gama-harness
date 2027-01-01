"""Extracted from gama_harness (_sid_fact_add) into gama_core.memory.sid_fact_add; live harness context resolved at call time."""


def _sid_fact_add(harness, sid, fact):
    h = harness
    _SID_FACTS = h._SID_FACTS
    _SID_FACTS_F = h._SID_FACTS_F
    _SID_FACTS_LOCK = h._SID_FACTS_LOCK
    _sid_fact_clean = h._sid_fact_clean
    json = h.json
    os = h.os
    try:
        sid = str(sid)
        fact = _sid_fact_clean(fact)
        try:  # SESSION_DB_V1: one memory with key/supersede (SQLite)
            import gama_session as _GSa
            _GSa.remember(sid, fact, scope="session", source="zapamti")
        except Exception:
            pass
        with _SID_FACTS_LOCK:
            try:
                if os.path.isfile(_SID_FACTS_F):
                    _disk = json.load(open(_SID_FACTS_F, encoding="utf-8"))
                    if isinstance(_disk, dict):
                        _SID_FACTS.update({str(k): list(v) for k, v in _disk.items() if isinstance(v, list)})
            except Exception:
                pass
            _F0 = str(fact)[:500]
            _lst0 = _SID_FACTS.setdefault(sid, [])
            if _F0 not in _lst0:  # SID_FACT_DEDUP_V1
                _lst0.append(_F0)
                try:  # MEMORY_SERVICE_V1
                    import gama_memory_service as _MSw
                    _MSw.write("fact", "sid", sid, _MSw.derive_key(_F0), _F0, source_ref="zapamti")
                except Exception:
                    pass
            _SID_FACTS[sid] = _lst0[-500:]
            _tmp = "%s.tmp.%d.%s" % (_SID_FACTS_F, os.getpid(), __import__("uuid").uuid4().hex[:8])
            with open(_tmp, "w", encoding="utf-8") as _f:
                json.dump(_SID_FACTS, _f)
                try: _f.flush(); os.fsync(_f.fileno())
                except Exception: pass
            os.replace(_tmp, _SID_FACTS_F)
            try: vars(harness)["_SID_FACTS_MTIME"] = os.path.getmtime(_SID_FACTS_F)
            except Exception: pass
    except Exception:
        pass

