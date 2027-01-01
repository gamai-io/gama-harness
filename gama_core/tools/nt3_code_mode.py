"""Extracted from gama_harness (gama_nt3_code_mode); live harness context resolved at call time."""


def nt3_code_mode(harness, args):
    """NATIVE_TOOLS_3_V1: run python3 -I in /tmp/code-<id> with call_tool helper.

    Rootless (User=gama): execution goes through gama-helper run_code (drop to nobody in root
    helper); local root fallback remains for legacy root mode.
    """
    h = harness
    _NT3_CODE_ALLOW = h._NT3_CODE_ALLOW
    _NT3_CODE_HEADER = h._NT3_CODE_HEADER
    _helper_call = h._helper_call
    _nt3_code_broad_enabled = h._nt3_code_broad_enabled
    _nt3_code_effective_allow = h._nt3_code_effective_allow
    _nt3_code_name_denied = h._nt3_code_name_denied
    _nt3_code_pack = h._nt3_code_pack
    _nt3_code_preexec = h._nt3_code_preexec
    _nt3_code_static_check = h._nt3_code_static_check
    _nt3_code_token_new = h._nt3_code_token_new
    _nt3_sid = h._nt3_sid
    _nt_out_dir = h._nt_out_dir
    os = h.os
    subprocess = h.subprocess
    time = h.time
    _src = str(args.get("code") or args.get("script") or "")
    if not _src.strip():
        return {"ok": False, "err": "code je obavezan"}
    try:
        _to = int(args.get("timeout_s") or 60)
    except Exception:
        _to = 60
    _to = max(5, min(_to, 120))
    _bad = _nt3_code_static_check(_src)
    if _bad:
        return {"ok": False, "err": "code_mode: %s" % _bad}
    _tools = args.get("tools")
    if _tools is not None and not isinstance(_tools, list):
        _tools = [str(_tools)]
    _broad = _nt3_code_broad_enabled()
    if _broad and _tools:
        _eff = _nt3_code_effective_allow()
        _bad = []
        for _x in _tools:
            _n = str(_x or "").strip()
            if not _n:
                continue
            if _nt3_code_name_denied(_n) or _n not in _eff:
                _bad.append(_n)
        if _bad:
            return {"ok": False, "err": "code_mode: trazeni tools nisu dozvoljeni (%s); allowlist: %s" % (
                ", ".join(_bad), ", ".join(sorted(_eff)))}
    _tok, _allow = _nt3_code_token_new(_tools, _nt3_sid(args))
    if _tools and not _allow:
        _allow_msg = ", ".join(sorted(_nt3_code_effective_allow())) if _broad else ", ".join(_NT3_CODE_ALLOW)
        return {"ok": False, "err": "code_mode: trazeni tools nisu u allowlisti (%s)" % _allow_msg}
    if os.geteuid() != 0:
        _cenv = {"PATH": "/usr/local/bin:/usr/bin:/bin", "LANG": "C.UTF-8", "LC_ALL": "C.UTF-8",
                 "PYTHONIOENCODING": "utf-8", "PYTHONDONTWRITEBYTECODE": "1", "GAMA_CODE_MODE": "1",
                 "GAMA_CODE_TOKEN": _tok, "GAMA_HARNESS_URL": "http://127.0.0.1:7125"}
        _t0 = time.time()
        _hr = _helper_call("run_code", code=(_NT3_CODE_HEADER + _src), timeout_s=_to, env=_cenv)
        if not isinstance(_hr, dict) or not _hr.get("ok"):
            if isinstance(_hr, dict) and _hr.get("timeout"):
                return {"ok": False, "err": "code_mode: timeout %ss" % _to,
                        "ms": int((time.time() - _t0) * 1000), "dir": "", "tools": sorted(_allow),
                        "via": "code_mode_helper"}
            _errs = str((_hr or {}).get("err") or "helper_unavailable")[:160]
            if _hr and _hr.get("rc") is not None:
                _pr = _nt3_code_pack(_hr.get("out") or "", _hr.get("err") or "", _hr.get("rc"),
                                     "", _allow, _t0, _to)
                _pr["via"] = "code_mode_helper"
                return _pr
            return {"ok": False, "err": "code_mode rootless: helper: %s" % _errs,
                    "tools": sorted(_allow), "via": "code_mode_helper"}
        _pr = _nt3_code_pack(_hr.get("out") or "", _hr.get("err") or "", _hr.get("rc"),
                             "", _allow, _t0, _to)
        _pr["via"] = "code_mode_helper"
        return _pr
    _id = "%d-%s" % (int(time.time()), os.urandom(3).hex())
    _dir = os.path.join(_nt_out_dir(), "code-%s" % _id)
    try:
        os.makedirs(_dir, exist_ok=True)
    except Exception as _e:
        return {"ok": False, "err": "code_mode dir: %s" % str(_e)[:160]}
    _runner = os.path.join(_dir, "runner.py")
    try:
        with open(_runner, "w", encoding="utf-8") as _f:
            _f.write(_NT3_CODE_HEADER + _src)
    except Exception as _e:
        return {"ok": False, "err": "code_mode write: %s" % str(_e)[:160]}
    try:
        import gama_codeexec as _GCE2
        _GCE2.chown_nobody(_dir, _runner)
    except Exception:
        pass
    # deliberately MINIMAL env: no /etc/gama-harness.env, no keys
    _env = {"PATH": "/usr/local/bin:/usr/bin:/bin", "HOME": _dir, "TMPDIR": _dir,
            "LANG": "C.UTF-8", "LC_ALL": "C.UTF-8", "PYTHONIOENCODING": "utf-8",
            "PYTHONDONTWRITEBYTECODE": "1", "GAMA_CODE_MODE": "1",
            "GAMA_CODE_TOKEN": _tok, "GAMA_HARNESS_URL": "http://127.0.0.1:7125"}
    _t0 = time.time()
    try:
        _p = subprocess.run(["/usr/bin/python3", "-I", _runner], capture_output=True, text=True,
                            timeout=_to, cwd=_dir, env=_env, preexec_fn=_nt3_code_preexec(_to))
    except subprocess.TimeoutExpired:
        return {"ok": False, "err": "code_mode: timeout %ss" % _to, "ms": int((time.time() - _t0) * 1000),
                "dir": _dir, "tools": sorted(_allow)}
    except Exception as _e:
        return {"ok": False, "err": "code_mode run: %s" % str(_e)[:200], "dir": _dir}
    return _nt3_code_pack(_p.stdout or "", _p.stderr or "", _p.returncode,
                           _dir, _allow, _t0, _to)


