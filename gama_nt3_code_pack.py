"""Extracted from gama_harness (gama_nt3_code_pack); live harness context resolved at call time."""


def nt3_code_pack(harness, _out, _err, _rc, _dir, _allow, _t0, _to):
    """PACK_CODE_RESULT_V1: zajednicki parse code_mode stdout/a za local i helper run."""
    h = harness
    json = h.json
    os = h.os
    time = h.time
    _res = {"ok": _rc == 0, "rc": _rc, "ms": int((time.time() - _t0) * 1000),
            "dir": _dir, "tools": sorted(_allow), "token_ttl_s": 600}
    _parsed = None
    _trim = str(_out or "").strip()
    if _trim:
        try:
            _parsed = json.loads(_trim)
        except Exception:
            _parsed = None
        if _parsed is None:
            for _ln in reversed(_trim.splitlines()[-40:]):
                _ln = _ln.strip()
                if _ln[:1] in ("{", "["):
                    try:
                        _parsed = json.loads(_ln)
                        break
                    except Exception:
                        continue
    if _parsed is not None:
        if isinstance(_parsed, dict):
            _parsed.setdefault("ok", _rc == 0)
            _parsed.setdefault("via", "code_mode")
            _parsed.setdefault("dir", _dir)
            _parsed.setdefault("rc", _rc)
            _parsed.setdefault("ms", int((time.time() - _t0) * 1000))
            _parsed.setdefault("tools", sorted(_allow))
            if _err and "stderr" not in _parsed:
                _parsed["stderr"] = str(_err)[-1500:]
            return _parsed
        _res["result"] = _parsed
        _res["via"] = "code_mode"
        return _res
    try:
        _cmax = max(10000, min(4 * 1024 * 1024, int(os.environ.get("GAMA_CODE_MODE_OUTPUT_MAX", "1048576") or 1048576)))
    except Exception:
        _cmax = 1048576
    _cout = str(_out or "")
    if len(_cout) > _cmax:
        _cout = ("... [code_mode stdout truncated %d chars] ...\n" % (len(_cout) - _cmax)) + _cout[-_cmax:]
    _res["stdout"] = _cout
    _res["stdout_truncated"] = bool(len(str(_out or "")) > _cmax)
    _res["via"] = "code_mode"
    if _err:
        _res["stderr"] = str(_err)[-4000:]
    return _res


