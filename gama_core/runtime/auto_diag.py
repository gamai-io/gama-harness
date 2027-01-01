"""Extracted from gama_harness (gama_auto_diag); live harness context resolved at call time."""


def auto_diag(harness, name, args, res):
    h = harness
    _AUTO_DIAG_TOOLS = h._AUTO_DIAG_TOOLS
    json = h.json
    log = h.log
    os = h.os
    subprocess = h.subprocess
    try:
        if str(os.environ.get("GAMA_AUTO_DIAG", "1")).strip().lower() in ("0", "false", "off", "no"):
            return res
        if not isinstance(res, dict) or res.get("ok") is not True:
            return res
        if str(name) not in _AUTO_DIAG_TOOLS:
            return res
        _p = str((args or {}).get("path") or (args or {}).get("file") or "")
        if not _p or not os.path.isfile(_p) or os.path.getsize(_p) > 512 * 1024:
            return res
        _ext = os.path.splitext(_p)[1].lower()
        _errs = []
        if _ext == ".py":
            # AUTO_DIAG_COMPILE_V1: compile() in-process (no py_compile __pycache__ write;
            try:
                with open(_p, encoding="utf-8", errors="replace") as _adf:
                    _src_ = _adf.read()
                compile(_src_, _p, "exec")
            except SyntaxError as _se:
                _errs.append({"severity": "error", "line": getattr(_se, "lineno", None),
                              "file": _p, "source": "py_compile",
                              "message": ("%s: %s" % (type(_se).__name__, getattr(_se, "msg", str(_se))))[:300]})
            except Exception as _ce:
                _errs.append({"severity": "error", "file": _p, "source": "py_compile",
                              "message": str(_ce)[:300]})
        elif _ext == ".json":
            try:
                with open(_p, encoding="utf-8") as _jf:
                    json.load(_jf)
            except Exception as _je:
                _errs.append({"severity": "error", "file": _p, "source": "json",
                              "message": str(_je)[:300], "line": getattr(_je, "lineno", None)})
        elif _ext in (".ts", ".tsx", ".js") and str(os.environ.get("GAMA_AUTO_DIAG_TS", "0")).strip().lower() in (
                "1", "true", "on", "yes"):
            import shutil as _adsh
            if _adsh.which("npx"):
                _pr = subprocess.run(["npx", "--no-install", "tsc", "--noEmit", "--pretty", "false", _p],
                                     capture_output=True, text=True, timeout=25)
                if _pr.returncode != 0:
                    for _l in (str(_pr.stdout or "") + str(_pr.stderr or "")).splitlines()[:5]:
                        if _l.strip():
                            _errs.append({"severity": "error", "file": _p, "source": "tsc",
                                          "message": _l.strip()[:300]})
        if _errs:
            res["diag"] = {"ok": False, "errors": _errs[:5],
                           "hint": "The file was written, but it has a syntax error — fix it before testing."}
            log("AUTO_DIAG_V1: %s -> %s" % (os.path.basename(_p), str(_errs[0].get("message"))[:120]), "warn")
        else:
            res.setdefault("diag", {"ok": True, "errors": []})
    except Exception as _ade:
        log("AUTO_DIAG_V1 skip: %s" % str(_ade)[:100], "warn")
    return res


