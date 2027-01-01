"""Extracted from gama_harness (_global_fact_add) into gama_core.memory.global_fact_add; live harness context resolved at call time."""


def _global_fact_add(harness, fact):
    h = harness
    _GLOBAL_FACTS = h._GLOBAL_FACTS
    _GLOBAL_FACTS_F = h._GLOBAL_FACTS_F
    _GLOBAL_FACTS_LOCK = h._GLOBAL_FACTS_LOCK
    _sid_fact_clean = h._sid_fact_clean
    json = h.json
    os = h.os
    try:
        _f = str(fact or "").strip()[:500]
        if len(_f) < 3:
            return
        try:
            import gama_session as _GSG
            _GSG.remember("", _sid_fact_clean(_f), scope="global", source="zapamti")
        except Exception:
            pass
        with _GLOBAL_FACTS_LOCK:
            try:
                if os.path.isfile(_GLOBAL_FACTS_F):
                    _dg = json.load(open(_GLOBAL_FACTS_F, encoding="utf-8"))
                    if isinstance(_dg, list):
                        for _x in _dg:
                            if _x not in _GLOBAL_FACTS:
                                _GLOBAL_FACTS.append(_x)
            except Exception:
                pass
            if _f not in _GLOBAL_FACTS:
                _GLOBAL_FACTS.append(_f)
                try:  # MEMORY_SERVICE_V1
                    import gama_memory_service as _MSw
                    _MSw.write("fact", "global", "", _MSw.derive_key(_f), _f, source_ref="zapamti")
                except Exception:
                    pass
            del _GLOBAL_FACTS[:-300]
            _tmp = "%s.tmp.%d.%s" % (_GLOBAL_FACTS_F, os.getpid(), __import__("uuid").uuid4().hex[:8])
            with open(_tmp, "w", encoding="utf-8") as _fh:
                json.dump(_GLOBAL_FACTS, _fh, ensure_ascii=False)
            os.replace(_tmp, _GLOBAL_FACTS_F)
    except Exception:
        pass

