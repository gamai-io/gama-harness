"""Extracted from gama_harness (gama_workdir_fp); live harness context resolved at call time."""


def workdir_fp(harness, text):
    """ANS_CACHE_WORKDIR_V1: fingerprint of referenced paths (file: mtime+size; dir: mtime+count+max mtime)."""
    h = harness
    _re = h._re
    os = h.os
    try:
        parts = []
        for _p in _re.findall(r"(/(?:tmp|root|opt|home|var|srv)/[^\s`'\"),;:]+)", str(text or ""))[:6]:
            _d = str(_p).rstrip("/.,;:")
            if os.path.isfile(_d):
                try:
                    _st = os.stat(_d)
                    parts.append("f:%s:%d:%d" % (_d, int(_st.st_mtime_ns), int(_st.st_size)))
                except Exception:
                    pass
                continue
            for _ in range(6):
                if os.path.isdir(_d):
                    try:
                        _st = os.stat(_d)
                        _cnt = 0; _mx = 0
                        for _e in os.scandir(_d):
                            _cnt += 1
                            try:
                                _mx = max(_mx, int(_e.stat().st_mtime_ns))
                            except Exception:
                                pass
                            if _cnt >= 500:
                                break
                        parts.append("d:%s:%d:%d:%d" % (_d, int(_st.st_mtime_ns), _cnt, _mx))
                    except Exception:
                        pass
                    break
                _nd = os.path.dirname(_d)
                if _nd in ("/", "") or _nd == _d:
                    break
                _d = _nd
        return "|".join(parts)
    except Exception:
        return ""


