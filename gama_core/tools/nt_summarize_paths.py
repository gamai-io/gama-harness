"""Extracted from gama_harness (gama_nt_summarize_paths); live harness context resolved at call time."""


def nt_summarize_paths(harness, args):
    """NATIVE_TOOLS_2_V1: procitaj fajlove (dozvoljeni rootovi) -> jedan LLM sazetak + lista fajlova."""
    h = harness
    _NT_ROOTS = h._NT_ROOTS
    _nt_in_roots = h._nt_in_roots
    _nt_llm = h._nt_llm
    os = h.os
    _paths = args.get("paths")
    if _paths is None:
        _paths = args.get("path")
    if isinstance(_paths, str):
        _paths = [_paths]
    if not isinstance(_paths, list) or not _paths:
        return {"ok": False, "err": "paths: path list is required"}
    try:
        _mc = max(500, min(int(args.get("max_chars") or 12000), 40000))
    except Exception:
        _mc = 12000
    _q = str(args.get("question") or "Sazmi sadrzaj i izvuci najvaznije.").strip()
    _files, _blocks, _skipped, _used = [], [], [], 0
    for _p in _paths[:20]:
        _rp = _nt_in_roots(_p)
        if not _rp or not os.path.isfile(_rp):
            _skipped.append({"path": str(_p), "err": "root not allowed or does not exist"})
            continue
        try:
            with open(_rp, "r", encoding="utf-8", errors="replace") as _f:
                _txt = _f.read(400000)
        except Exception as _e:
            _skipped.append({"path": _rp, "err": str(_e)[:120]})
            continue
        _room = _mc - _used
        if _room < 200:
            _skipped.append({"path": _rp, "err": "max_chars budget exhausted"})
            continue
        _take = _txt[:min(len(_txt), _room)]
        _used += len(_take)
        _files.append({"path": _rp, "chars": len(_txt), "sent": len(_take),
                       "truncated": len(_take) < len(_txt)})
        _blocks.append("### %s\n%s" % (_rp, _take))
    if not _blocks:
        return {"ok": False, "code": 403, "skipped": _skipped,
                "err": "no file was read (allowed roots: %s)" % ", ".join(_NT_ROOTS)}
    _prompt = ("Ti si asistent za analizu dokumenata. Odgovori na bosanskom (ijekavica), kratko i konkretno.\n"
               "Pitanje/fokus: %s\n\n"
               "Format odgovora:\n1) Sazetak (5-9 bulleta)\n2) Kljucne cinjenice i brojevi\n3) Sta nedostaje ili je nejasno\n\n"
               "FAJLOVI:\n%s" % (_q, "\n\n".join(_blocks)))
    try:
        _tmo = max(10, min(int(args.get("timeout") or 60), 100))
    except Exception:
        _tmo = 60
    _llm = _nt_llm(_prompt, timeout=float(_tmo), max_tokens=1000)
    if not _llm.get("ok"):
        return {"ok": False, "err": "llm: %s" % _llm.get("err"), "files": _files,
                "skipped": _skipped, "ms": _llm.get("ms")}
    return {"ok": True, "summary": _llm.get("text"), "files": _files, "skipped": _skipped,
            "model": _llm.get("model"), "ms": _llm.get("ms"), "chars_used": _used}


