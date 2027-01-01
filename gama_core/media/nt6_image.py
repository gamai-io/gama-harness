"""Extracted from gama_harness (gama_nt6_image); live harness context resolved at call time."""


def nt6_image_gen(harness, args):
    """NATIVE_TOOLS_6_V1: image via GAMA engine; downloads to workspace/out (max 20MB, validation)."""
    h = harness
    _NT6_MAX_DL = h._NT6_MAX_DL
    _NT6_MOTOR = h._NT6_MOTOR
    _NT6_UA = h._NT6_UA
    _nt5_out_path = h._nt5_out_path
    _re = h._re
    json = h.json
    os = h.os
    time = h.time
    import urllib.request as _ur
    from urllib.parse import quote as _uq, urlparse as _up6
    _p = str(args.get("prompt") or "").strip()
    if not _p:
        return {"ok": False, "err": "prompt je obavezan"}
    _size = str(args.get("size") or "").strip()
    _txt = "generisi sliku %s" % _p
    if _size:
        _txt += " (velicina %s)" % _size
    _base = str(os.environ.get("GAMA_MOTOR_IMG") or _NT6_MOTOR).rstrip("/")
    try:
        _host = (_up6(_base).hostname or "").lower()
    except Exception:
        _host = ""
    _body = json.dumps({"messages": [{"role": "user", "content": _txt}]}).encode("utf-8")
    _t0 = time.time()
    try:
        _req = _ur.Request(_base + "/v1/chat/completions", data=_body, method="POST",
                           headers={"Content-Type": "application/json"})
        with _ur.urlopen(_req, timeout=240) as _r:
            _raw = _r.read(4 * 1024 * 1024)
    except Exception as _e:
        return {"ok": False, "err": "motor nedostupan: %s" % str(_e)[:200],
                "ms": int((time.time() - _t0) * 1000)}
    try:
        _j = json.loads(_raw.decode("utf-8", "replace"))
    except Exception:
        return {"ok": False, "err": "engine returned invalid JSON", "ms": int((time.time() - _t0) * 1000)}
    try:
        _content = str(((_j.get("choices") or [{}])[0].get("message") or {}).get("content") or "")
    except Exception:
        _content = ""
    if not _content:
        _content = str(_j.get("content") or _j.get("text") or json.dumps(_j)[:2000])
    _cands = []
    _m = _re.search(r"/download\?path=([^\s\)\]\"'<>*&]+)", _content)
    if _m:
        _cands.append(_base + "/download?path=" + _uq(_m.group(1), safe="/"))
    _mabs = _re.search(r"https?://[^\s\)\]\"'<>*]+?\.(?:png|jpe?g|webp|gif)", _content, _re.I)
    if _mabs:
        try:
            _h6 = (_up6(_mabs.group(0)).hostname or "").lower()
        except Exception:
            _h6 = ""
        if _h6 and (_h6 == _host or _h6 == "127.0.0.1"):
            _cands.append(_mabs.group(0))
    _mf = _re.search(r"/media/([^\s\)\]\"'<>*/]+?\.(?:png|jpe?g|webp|gif))", _content, _re.I)
    _fname = _mf.group(1) if _mf else ""
    if _fname:
        _mdir = str(os.environ.get("GAMA_MEDIA_DIR") or "~/.gamacode-vertex/media").rstrip("/")
        _cands.append(_base + "/download?path=" + _uq(_mdir + "/" + _fname, safe="/"))
        _cands.append(_base + "/download?path=" + _uq(_fname, safe="/"))
        _cands.append(_base + "/download?path=" + _uq("out/" + _fname, safe="/"))
    _mp = _re.search(r"(out/[\w./\-]+?\.(?:png|jpe?g|webp))", _content, _re.I)
    if _mp:
        _cands.append(_base + "/download?path=" + _uq(_mp.group(1), safe="/"))
    _mpj = _re.search(r"\"path\"\s*:\s*\"([^\"]+?\.(?:png|jpe?g|webp))\"", _content, _re.I)
    if _mpj:
        _cands.append(_base + "/download?path=" + _uq(_mpj.group(1), safe="/"))
    _seen = set()
    _cands = [_c for _c in _cands if not (_c in _seen or _seen.add(_c))]
    if not _cands:
        return {"ok": False, "err": "no image path in engine response",
                "ms": int((time.time() - _t0) * 1000), "motor": _content[:300]}
    _nm = _fname
    if not _nm:
        _nm = os.path.basename(_cands[0].split("path=")[-1].split("&")[0].rstrip("/")) or ""
    if not _nm or not os.path.splitext(_nm)[1]:
        _nm = "img_%s.png" % time.strftime("%Y%m%d_%H%M%S")
    _outp = _nt5_out_path(args.get("out"), _nm, os.path.splitext(_nm)[1].lower())
    if not _outp:
        return {"ok": False, "code": 403, "err": "out is not in allowed roots"}
    _errs = []
    for _u in _cands[:5]:
        _n = 0
        try:
            _rq = _ur.Request(_u, headers={"User-Agent": _NT6_UA})
            with _ur.urlopen(_rq, timeout=120) as _rs, open(_outp, "wb") as _fo:
                while True:
                    _ch = _rs.read(65536)
                    if not _ch:
                        break
                    _n += len(_ch)
                    if _n > _NT6_MAX_DL:
                        raise ValueError("slika veca od 20MB")
                    _fo.write(_ch)
            if _n < 100:
                raise ValueError("premali fajl (%d B)" % _n)
            with open(_outp, "rb") as _fh:
                _hd = _fh.read(12)
            _is_img = _hd.startswith(b"\x89PNG") or _hd.startswith(b"\xff\xd8\xff") or \
                (_hd[:4] == b"RIFF" and _hd[8:12] == b"WEBP")
            if not _is_img:
                raise ValueError("nije slika (magic)")
            try:
                os.chmod(_outp, 0o644)
            except Exception:
                pass
            return {"ok": True, "path": _outp, "bytes": _n, "url": _u, "motor": _base,
                    "ms": int((time.time() - _t0) * 1000)}
        except Exception as _e:
            _errs.append({"url": _u, "err": str(_e)[:140]})
            try:
                if os.path.isfile(_outp):
                    os.unlink(_outp)
            except Exception:
                pass
    return {"ok": False, "err": "download failed", "tried": _errs,
            "ms": int((time.time() - _t0) * 1000), "motor": _content[:200]}


