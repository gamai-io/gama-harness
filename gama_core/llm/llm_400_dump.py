"""Extracted from gama_harness (_llm_400_dump) into gama_core.llm.llm_400_dump; live harness context resolved at call time."""


def _llm_400_dump(harness, url, body, r):
    h = harness
    WORKDIR = h.WORKDIR
    json = h.json
    os = h.os
    try:
        _s = json.dumps(body, ensure_ascii=False)
        _ms = []
        try:
            for _i, _m in enumerate((body or {}).get("messages") or []):
                if isinstance(_m, dict):
                    _rc = _m.get("reasoning_content", "<absent>")
                    _ms.append({"i": _i, "role": _m.get("role"), "keys": sorted(_m.keys()),
                                "content_type": type(_m.get("content")).__name__,
                                "content_len": len(_m.get("content")) if isinstance(_m.get("content"), (str, list)) else -1,
                                "rc_type": type(_rc).__name__ if _rc != "<absent>" else "absent",
                                "rc_len": len(_rc) if isinstance(_rc, str) else -1,
                                "tc": len(_m.get("tool_calls") or [])})
        except Exception:
            pass
        _rec = {"url": str(url)[:160], "body_len": len(_s), "head": _s[:320],
                "msgs": _ms[:40], "tools_n": len((body or {}).get("tools") or []),
                "at52": repr(_s[45:70]), "resp": (getattr(r, "text", "") or "")[:320]}
        _p = os.path.join(WORKDIR, "llm400.jsonl")
        with open(_p, "a", encoding="utf-8") as _f:
            _f.write(json.dumps(_rec, ensure_ascii=False) + "\n")
    except Exception:
        pass

