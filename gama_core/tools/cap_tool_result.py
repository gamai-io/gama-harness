"""Extracted from gama_harness (gama_cap_tool_result); live harness context resolved at call time."""
import json as _json
import os as _os


def _ser_result(res):
    if isinstance(res, str):
        return res
    if isinstance(res, (bytes, bytearray)):
        try:
            return bytes(res).decode("utf-8", "replace")
        except Exception:
            return ""
    if isinstance(res, (dict, list, tuple)):
        try:
            return _json.dumps(res, ensure_ascii=False, default=str)
        except Exception:
            return str(res)
    if res is None:
        return ""
    return str(res)


def cap_tool_result(harness, res, max_chars=None):
    """TOOL_OUTPUT_CAP_V1: centralno ogranicenje velicine tool izlaza.

    cap = env GAMA_TOOL_MAX_OUT (default 200000; "0" = iskljuceno).
    dict: str kljucevi (out/content/text/stdout/stderr/err/output/diff/result/markdown) > cap -> middle truncate.
    list: json dump > cap -> {"ok":True,"items":[...],"truncated":True,"total":N}.
    """
    h = harness
    _TRUNC_LOCK = h._TRUNC_LOCK
    _TRUNC_STATS = h._TRUNC_STATS
    _external_profile = h._external_profile
    _looks_like_raw_json = h._looks_like_raw_json
    _sanitize_tool_result = h._sanitize_tool_result
    _truncate_middle = h._truncate_middle
    _truncate_middle_enabled = h._truncate_middle_enabled
    json = h.json
    os = h.os
    res = _sanitize_tool_result(res)
    if max_chars is None:
        _raw0 = os.environ.get("GAMA_TOOL_MAX_OUT")
        if _raw0 is None or str(_raw0).strip() == "":
            max_chars = 200000
        else:
            try:
                max_chars = int(str(_raw0).strip())
            except Exception:
                max_chars = 200000
    try:
        max_chars = int(max_chars)
    except Exception:
        max_chars = 200000
    if max_chars <= 0:
        return res
    # TOOL_ARTIFACT_V1 (batch 172): offload large redacted output when explicitly enabled.
    _art = None
    try:
        _env = os.environ
    except Exception:
        _env = _os.environ
    try:
        _art_flag = str(_env.get("GAMA_TOOL_ARTIFACTS", "0")).strip().lower()
        _art_on = _art_flag not in ("", "0", "false", "off", "no")
    except Exception:
        _art_on = False
    if _art_on:
        try:
            _ser = _ser_result(res)
            try:
                _art_min = int(str(_env.get("GAMA_TOOL_ARTIFACT_MIN", "4000")).strip())
            except Exception:
                _art_min = 4000
            if len(_ser) > _art_min:
                from gama_core.tools import tool_artifact as _TA
                _rec = _TA.offload(h, _ser)
                if isinstance(_rec, dict) and (_rec.get("offloaded") or _rec.get("ok")) and _rec.get("path"):
                    _art = _rec
        except Exception:
            _art = None

    def _attach(r):
        if not _art:
            return r
        try:
            _p = _art.get("path") or _art.get("artifact_path") or _art.get("_artifact_path") or ""
            _s = _art.get("sha256") or _art.get("_sha256") or ""
            _m = _art.get("marker") or _art.get("visible") or ""
            if not _m and _p:
                try:
                    from gama_core.tools import tool_artifact as _TA2
                    _m = _TA2.visible(_art)
                except Exception:
                    _m = "[artifact: %s sha256:%s]" % (_p, _s)
            if isinstance(r, dict):
                r["_artifact_path"] = _p
                r["_sha256"] = _s
                if _m:
                    r["_artifact_marker"] = _m
                return r
            if isinstance(r, str):
                return (r + "\n" + _m) if _m else r
            if isinstance(r, list):
                return (list(r) + [_m]) if _m else r
        except Exception:
            pass
        return r

    _CAP_KEYS = ("out", "content", "text", "stdout", "stderr", "err", "output", "diff", "result", "markdown")
    # veliki/default cap paging/TT idu prvo (test_output_cap ugovor).
    if _truncate_middle_enabled() and max_chars <= 4000:
        if isinstance(res, dict):
            _chg = False
            for _k in _CAP_KEYS:
                _v = res.get(_k)
                if isinstance(_v, str) and len(_v) > max_chars:
                    res[_k] = _truncate_middle(_v, max_chars)
                    _chg = True
            if _chg:
                res["truncated"] = True
                return _attach(res)
        elif isinstance(res, str) and len(res) > max_chars and not _looks_like_raw_json(res):
            return _attach(_truncate_middle(res, max_chars))
    if not _external_profile():
        try:
            import gama_tool_paging as _PG
            _p = _PG.page_result(res)
            if isinstance(_p, tuple) and _p[1].get("strategy") == "paged":
                res = _p[0]
        except Exception:
            pass
    # behavior (do not cut JSON from the middle and do not let TT truncate it without a marker).
    if isinstance(res, str) and len(res) > max_chars and _looks_like_raw_json(res):
        _cut = len(res) - max_chars
        return _attach(res[:max_chars] + "\n... [TRUNCATED %d chars]" % _cut)
    # TOOL_TRUNC_V1 (2026-11-14): verbatim-safe strukturno skracivanje PRE grubog cap-a.
    # Cuva brojeve/ID/kljuceve; ogranicava redove i duge stringove; log -> head+tail.
    try:
        import gama_tool_truncate as _TT
        _t2, _tm = _TT.truncate_result(res)
        if int(_tm.get("bytes_before") or 0) > int(_tm.get("bytes_after") or 0):
            res = _t2
            try:
                with _TRUNC_LOCK:
                    _TRUNC_STATS["calls"] = _TRUNC_STATS.get("calls", 0) + 1
                    _TRUNC_STATS["bytes_saved"] = _TRUNC_STATS.get("bytes_saved", 0) + int(_tm.get("saved_bytes") or 0)
                    _TRUNC_STATS["tokens_saved_est"] = _TRUNC_STATS.get("tokens_saved_est", 0) + int(_tm.get("tokens_saved_est") or 0)
            except Exception:
                pass
    except Exception:
        pass
    # eksplicitni cap (<4000) zadrzava staro head+TRUNCATED ponasanje (testovi/ugovor).
    if isinstance(res, dict):
        for _k in _CAP_KEYS:
            _v = res.get(_k)
            if isinstance(_v, str) and len(_v) > max_chars:
                if _truncate_middle_enabled():
                    res[_k] = _truncate_middle(_v, max_chars)
                else:
                    _cut = len(_v) - max_chars
                    res[_k] = _v[:max_chars] + "\n... [TRUNCATED %d chars]" % _cut
                res["truncated"] = True
        return _attach(res)
    if isinstance(res, list):
        try:
            _blob = json.dumps(res, ensure_ascii=False, default=str)
        except Exception:
            _blob = ""
        if len(_blob) > max_chars and res:
            try:
                _avg = max(1, len(_blob) // max(1, len(res)))
            except Exception:
                _avg = 200
            _n = max(50, min(len(res), max_chars // _avg))
            return _attach({"ok": True, "items": res[:_n], "truncated": True, "total": len(res)})
        return _attach(res)
    if isinstance(res, str) and len(res) > max_chars:
        if _truncate_middle_enabled() and not _looks_like_raw_json(res):
            return _attach(_truncate_middle(res, max_chars))
        _cut = len(res) - max_chars
        return _attach(res[:max_chars] + "\n... [TRUNCATED %d chars]" % _cut)
    return _attach(res)
