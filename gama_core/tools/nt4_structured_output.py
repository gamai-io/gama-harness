"""Extracted from gama_harness (_nt4_structured_output) into gama_core.tools.nt4_structured_output; live harness context resolved at call time."""


def _nt4_structured_output(harness, args):
    """NATIVE_TOOLS_4_V1: LLM -> JSON by schema, 1 retry with shorter prompt."""
    h = harness
    _nt4_first_json = h._nt4_first_json
    _nt4_llm = h._nt4_llm
    _nt4_validate = h._nt4_validate
    json = h.json
    time = h.time
    _t0 = time.time()
    _prompt = str(args.get("prompt") or "").strip()
    _schema = args.get("schema")
    if not _prompt:
        return {"ok": False, "err": "prompt je obavezan"}
    if not isinstance(_schema, dict) or not _schema:
        return {"ok": False, "err": "schema must be a JSON Schema object"}
    try:
        _mt = int(args.get("max_tokens") or 1500)
    except Exception:
        _mt = 1500
    _mt = max(50, min(4000, _mt))
    _instr = ("Vrati SAMO jedan JSON objekat koji odgovara ovoj JSON Semi. "
              "Bez objasnjenja, bez markdown ograda, bez teksta prije ili poslije JSON-a.\n"
              "SEMA:\n%s" % json.dumps(_schema, ensure_ascii=False))
    _last_raw = ""
    _errs = []
    for _att in (1, 2):
        _p = _prompt if _att == 1 else _prompt[:min(len(_prompt), 700)]
        _full = "%s\n\nZADATAK:\n%s" % (_instr, _p)
        _r = _nt4_llm(_full, max_tokens=_mt, timeout=50.0 if _att == 1 else 35.0)
        if not _r.get("ok"):
            _errs = [str(_r.get("err") or "llm")]
            continue
        _raw = str(_r.get("text") or "")
        _last_raw = _raw
        _obj = _nt4_first_json(_raw)
        if _obj is None:
            _errs = ["nije JSON"]
            continue
        _errs = _nt4_validate(_obj, _schema)
        if not _errs:
            return {"ok": True, "data": _obj, "model": _r.get("model"),
                    "ms": int((time.time() - _t0) * 1000), "attempt": _att}
    return {"ok": False, "err": "invalid JSON", "raw": _last_raw[:2000],
            "details": _errs[:10], "ms": int((time.time() - _t0) * 1000)}

