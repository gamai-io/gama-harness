"""Extracted from gama_harness (gama_code_constraint_gate); live harness context resolved at call time."""


def code_constraint_gate(harness, text, out, sid=None, since=None):
    h = harness
    _cc_check_source = h._cc_check_source
    _cc_mode = h._cc_mode
    _cc_original_source = h._cc_original_source
    _cc_target_py = h._cc_target_py
    _cc_wants = h._cc_wants
    _gate_fail = h._gate_fail
    log = h.log
    os = h.os
    try:
        _mode = _cc_mode()
        if _mode == "off" or not isinstance(out, dict):
            return
        _wants = _cc_wants(text)
        if not _wants:
            return
        _path = _cc_target_py(sid, out, since)
        if not _path:
            return
        try:
            with open(_path, "r", encoding="utf-8", errors="replace") as _f:
                _new_src = _f.read()
        except Exception:
            return
        _old_src, _origin = _cc_original_source(sid, _path, out)
        _problems, _warns = _cc_check_source(_old_src, _new_src, text, _wants)
        if not _problems and not _warns:
            out["code_constraint"] = {"mode": _mode, "file": _path, "origin": _origin,
                                      "requested": sorted(_wants), "problems": [], "warnings": []}
            return
        if any("ne moze parsirati" in str(w) for w in _warns):
            out["ok"] = False
            out["gate"] = "py_syntax_error"
            _gate_fail(out, "py_syntax_error")
            out["verified"] = False
        _add = "\n".join(["\u26a0\ufe0f Provjera: " + str(_p) for _p in _problems]
                         + ["\u26a0\ufe0f Provjera: " + str(_w) for _w in _warns])
        _say = str(out.get("say") or "")
        if _add and _add not in _say:
            out["say"] = (_say.rstrip() + "\n\n" + _add).strip()
        out["code_constraint"] = {"mode": _mode, "file": _path, "origin": _origin,
                                  "requested": sorted(_wants), "problems": _problems, "warnings": _warns}
        if _problems and _mode == "enforce":
            out["ok"] = False
            out["verified"] = False
            _v = out.get("verify") if isinstance(out.get("verify"), dict) else {}
            _v["verdict"] = "failed"
            _v["reason"] = "code_constraint_unmet"
            out["verify"] = _v
        log("CODE_CONSTRAINT_GATE_V1 sid=%s file=%s mode=%s origin=%s problems=%s" % (
            sid, os.path.basename(_path), _mode, _origin, "; ".join(_problems)[:240]))
    except Exception as _e:
        log("CODE_CONSTRAINT_GATE_V1 skip: %s" % str(_e)[:160], "warn")


