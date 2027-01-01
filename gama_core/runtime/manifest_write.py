"""Extracted from gama_harness (_manifest_write) into gama_core.runtime.manifest_write; live harness context resolved at call time."""


def _manifest_write(harness, sid, text, out):
    """RUN_MANIFEST_V1: one JSON per request (model, tools, files, duration, outcome)."""
    h = harness
    DATA_DIR = h.DATA_DIR
    _EDIT_JOURNAL = h._EDIT_JOURNAL
    _LAST_MODEL_TL = h._LAST_MODEL_TL
    _model_canonical = h._model_canonical
    json = h.json
    os = h.os
    time = h.time
    try:
        import hashlib as _hl
        _dir = os.path.join(DATA_DIR, "out", "manifests")
        os.makedirs(_dir, exist_ok=True)
        _ts = time.time()
        try:
            with _EDIT_JOURNAL.lock:
                _files = [x.get("path") for x in (_EDIT_JOURNAL.items or [])]
        except Exception:
            _files = []
        _traj = (out or {}).get("trajectory") or []
        _tools = [str(t.get("tool") or t.get("name") or "") for t in _traj if isinstance(t, dict)]
        _rec = {"ts": _ts, "sid": str(sid or ""), "text": str(text or "")[:300],
                "ok": bool((out or {}).get("ok")), "engine": (out or {}).get("engine"),
                "steps": (out or {}).get("steps"),
                "model": (out or {}).get("model_served") or (out or {}).get("model") or getattr(_LAST_MODEL_TL, "name", "") or _model_canonical(),
                "ms": (out or {}).get("wall_ms") or (out or {}).get("ms"),
                "tools": _tools[:40], "tool_count": len(_tools),
                "files": _files[:30], "self_review": (out or {}).get("self_review") or "",
                "cost_usd": float((((out or {}).get("usage") or {}).get("cost_usd")) or 0.0),
                "say_len": len(str((out or {}).get("say") or ""))}
        _name = "man_%d_%s.json" % (int(_ts), _hl.md5(str(sid).encode()).hexdigest()[:8])
        with open(os.path.join(_dir, _name), "w", encoding="utf-8") as _f:
            json.dump(_rec, f_enc := _f, ensure_ascii=False) if False else _f.write(json.dumps(_rec, ensure_ascii=False))
        return _name
    except Exception:
        return ""

