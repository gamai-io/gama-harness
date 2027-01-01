"""Extracted from gama_harness (_lsp_hover) into gama_core.tools.lsp_hover; live harness context resolved at call time."""


def _lsp_hover(harness, args):
    """CORE_C_V1: hover via gama_lsp_manager (all languages), timeout 20s."""
    h = harness
    _lsp_call = h._lsp_call
    _lsp_mgr = h._lsp_mgr
    _lsp_rn_root = h._lsp_rn_root
    os = h.os
    time = h.time
    _a = args if isinstance(args, dict) else {}
    _file = str(_a.get("file") or "").strip()
    if not _file:
        return {"ok": False, "err": "file je obavezan"}
    try:
        _line = int(_a.get("line"))
        _col = int(_a.get("col"))
    except Exception:
        return {"ok": False, "err": "line/col moraju biti brojevi"}
    _abs, _gerr = _lsp_rn_root(_file)
    if _gerr:
        return {"ok": False, "err": _gerr}
    if not os.path.isfile(_abs):
        return {"ok": False, "err": "file does not exist: %s" % _abs}
    _M = _lsp_mgr()
    if not _M:
        return {"ok": False, "err": "gama_lsp_manager is not available"}
    _t0 = time.time()
    _res, _err = _lsp_call(_M.hover, 20, _abs, _line, _col, 18)
    if _err:
        return {"ok": False, "err": "lsp_hover: %s" % _err, "file": _abs}
    if not isinstance(_res, dict):
        return {"ok": False, "err": "unexpected response", "file": _abs}
    _out = dict(_res)
    if _out.get("error") and not _out.get("err"):
        _out["err"] = _out.pop("error")
    _out["ok"] = bool(_out.get("ok"))
    _out["file"] = _abs
    _out["lang"] = _out.get("lang") or _M.language_of(_abs)
    _out["ms"] = int((time.time() - _t0) * 1000)
    return _out

