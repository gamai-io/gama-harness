"""Extracted from gama_harness (gama_usage_file_agg); live harness context resolved at call time."""


def usage_file_agg(harness):
    """USAGE_BREAKDOWN_V1: aggregate from out/usage.jsonl (incremental, doesn't read the whole file every time)."""
    h = harness
    _USAGE_FILE = h._USAGE_FILE
    _USAGE_FILE_LOCK = h._USAGE_FILE_LOCK
    _data_root = h._data_root
    _model_canon = h._model_canon
    json = h.json
    os = h.os
    time = h.time
    _p = os.path.join(_data_root(), "out", "usage.jsonl")
    with _USAGE_FILE_LOCK:
        _st = _USAGE_FILE
        try:
            _statf = os.stat(_p)
            _size = int(_statf.st_size)
            _ino = int(getattr(_statf, "st_ino", 0) or 0)
        except Exception:
            _size = 0
            _ino = 0
        _prev_ino = int(_st.get("ino") or 0)
        if _size < int(_st.get("off") or 0) or (_prev_ino and _ino and _ino != _prev_ino):  # truncate/rotacija -> ispocetka
            _st.update({"off": 0, "size": 0, "by_model": {}, "by_sid": {}, "by_day": {}, "cost_usd": 0.0, "lines": 0,
                        "prompt_tokens": 0, "completion_tokens": 0, "cache_hit_tokens": 0})
        _st["ino"] = _ino
        if _size > int(_st.get("off") or 0):
            try:
                with open(_p, "rb") as _f:
                    _f.seek(int(_st.get("off") or 0))
                    _data = _f.read()
                _cut = _data.rfind(b"\n")
                if _cut >= 0:
                    _chunk = _data[:_cut + 1]
                    _st["off"] = int(_st.get("off") or 0) + len(_chunk)
                    for _ln in _chunk.splitlines():
                        if not _ln.strip():
                            continue
                        try:
                            _r = json.loads(_ln.decode("utf-8", "replace"))
                        except Exception:
                            continue
                        _st["lines"] = int(_st.get("lines") or 0) + 1
                        _m = _model_canon(str(_r.get("model") or "unknown"))  # MODEL_ID_CONSISTENCY_V1
                        _s = str(_r.get("sid") or "-") or "-"
                        _c = float(_r.get("cost_usd") or 0.0)
                        _pt = int(_r.get("prompt_tokens") or 0)
                        _ct = int(_r.get("completion_tokens") or 0)
                        _ht = int(_r.get("cache_hit_tokens") or 0)
                        _st["cost_usd"] = float(_st.get("cost_usd") or 0.0) + _c
                        _st["prompt_tokens"] = int(_st.get("prompt_tokens") or 0) + _pt
                        _st["completion_tokens"] = int(_st.get("completion_tokens") or 0) + _ct
                        _st["cache_hit_tokens"] = int(_st.get("cache_hit_tokens") or 0) + _ht
                        try:
                            _tsu = int(_r.get("ts") or 0)
                        except Exception:
                            _tsu = 0
                        _day = "unknown"
                        if 0 < _tsu < 4102444800:
                            try:
                                _day = time.strftime("%Y-%m-%d", time.localtime(_tsu))
                            except Exception:
                                _day = "unknown"
                        for _key, _b in (("by_model", _m), ("by_sid", _s), ("by_day", _day)):
                            _d = _st.setdefault(_key, {})
                            _e = _d.get(_b)
                            if _e is None:
                                _e = {"llm_calls": 0, "prompt_tokens": 0, "completion_tokens": 0,
                                      "cache_hit_tokens": 0, "cost_usd": 0.0}
                                _d[_b] = _e
                            _e["llm_calls"] += 1
                            _e["prompt_tokens"] += _pt
                            _e["completion_tokens"] += _ct
                            _e["cache_hit_tokens"] += _ht
                            _e["cost_usd"] = round(_e["cost_usd"] + _c, 8)
                _st["size"] = _size
            except Exception:
                pass
        _bm = {}
        for _k, _v in (_st.get("by_model") or {}).items():
            _bm[_k] = dict(_v, cost_usd=round(float(_v.get("cost_usd") or 0.0), 6))
        _bs = {}
        for _k, _v in (_st.get("by_sid") or {}).items():
            _bs[_k] = dict(_v, cost_usd=round(float(_v.get("cost_usd") or 0.0), 6))
        _bd = {}
        for _k, _v in (_st.get("by_day") or {}).items():
            _bd[_k] = dict(_v, cost_usd=round(float(_v.get("cost_usd") or 0.0), 6))
        return {"lines": int(_st.get("lines") or 0), "cost_usd": float(_st.get("cost_usd") or 0.0),
                "prompt_tokens": int(_st.get("prompt_tokens") or 0),
                "completion_tokens": int(_st.get("completion_tokens") or 0),
                "cache_hit_tokens": int(_st.get("cache_hit_tokens") or 0),
                "by_model": _bm, "by_sid": _bs, "by_day": _bd}


