"""Extracted from gama_harness (gama_testgen); live harness context resolved at call time."""


def testgen(harness, args):
    """TESTGEN_V1: LLM creates a pytest file for the module, writes it and runs pytest."""
    h = harness
    _fs_deny_name = h._fs_deny_name
    _fs_ok = h._fs_ok
    _nt_in_roots = h._nt_in_roots
    _re = h._re
    _testgen_exec = h._testgen_exec
    llm_chat = h.llm_chat
    os = h.os
    a = args or {}
    path = str(a.get("path") or "")
    rp = _nt_in_roots(path)
    if not rp or _fs_deny_name(rp) or not os.path.isfile(rp):
        return {"ok": False, "err": "path not allowed or does not exist: %s" % path[:200]}
    try:
        src = open(rp, encoding="utf-8", errors="replace").read()[:20000]
    except Exception as e:
        return {"ok": False, "err": "read: %s" % str(e)[:160]}
    out = str(a.get("out") or "")
    outp = _fs_ok(out, create=True) if out else _fs_ok(
        os.path.join(os.path.dirname(rp), "test_" + os.path.basename(rp)))
    if not outp or outp == rp:
        return {"ok": False, "err": "out is not allowed"}
    if os.path.exists(outp) and not bool(a.get("overwrite")):
        return {"ok": False, "err": "output already exists: %s (send overwrite=true)" % outp}
    mod = os.path.splitext(os.path.basename(rp))[0]
    def _extract(_t):
        _m = _re.search(r"```(?:python)?\s*\n(.*?)```", _t, _re.S)
        if _m:
            _c = _m.group(1)
        else:
            _m2 = _re.search(r"```(?:python)?\s*\n(.*)$", _t, _re.S)
            _c = _m2.group(1) if _m2 else _t
            _c = _c.split("```", 1)[0]
        _c = _c.strip()
        _c = _re.sub(r"\bfrom\s+module\s+import\b", "from %s import" % _re.escape(mod), _c)
        _c = _re.sub(r"\bimport\s+module\b", "import %s" % _re.escape(mod), _c)
        return _c
    try:
        prompt = ("Napiši pytest test fajl za ovaj Python modul. Modul se zove '%s' i nalazi se u istom folderu "
                  "(import: `from %s import ...`). Pokrij glavne funkcije i edge case-ove. "
                  "Vrati SAMO kod u ```python bloku, bez teksta.\n\n%s" % (mod, mod, src))
        r = llm_chat([{"role": "system", "content": "Ti si senior Python tester. Vrati samo pytest kod."},
                      {"role": "user", "content": prompt}], timeout=60)
        code = _extract(str((r.get("message") or {}).get("content") or ""))
        if not code:
            return {"ok": False, "err": "LLM did not return code"}
        _tmp = outp + ".tmp.%d" % os.getpid()
        with open(_tmp, "w", encoding="utf-8") as f:
            f.write(code + "\n")
        os.replace(_tmp, outp)
    except Exception as e:
        return {"ok": False, "err": "testgen: %s" % str(e)[:200]}
    _tname = os.path.basename(outp)
    if (not _re.match(r"^[A-Za-z0-9_.][A-Za-z0-9_.-]*\.py$", _tname)) or _tname.startswith("-"):
        return {"ok": False, "err": "invalid test file name: %s" % _tname[:80]}
    run, _sbx, _fb = _testgen_exec(rp, outp, a.get("timeout") or 120)
    _sbx_used, _fb_reason = bool(_sbx), _fb
    attempts = 1
    if not run.get("ok"):
        _blob = (str(run.get("out") or "") + str(run.get("err") or ""))
        if ("ModuleNotFoundError" in _blob or "ImportError" in _blob or "ERROR collecting" in _blob) and attempts < 2:
            try:
                _fix = llm_chat([{"role": "system", "content": "Popravi pytest fajl. Vrati samo kod."},
                                 {"role": "user", "content": "Modul: %s\nGreska:\n%s\n\nKod:\n%s" % (mod, _blob[-2000:], code)}], timeout=60)
                code2 = _extract(str((_fix.get("message") or {}).get("content") or ""))
                if code2:
                    _tmp2 = outp + ".tmp.%d" % os.getpid()
                    with open(_tmp2, "w", encoding="utf-8") as f:
                        f.write(code2 + "\n")
                    os.replace(_tmp2, outp)
                    code = code2
                    attempts += 1
                    run, _sbx, _fb = _testgen_exec(rp, outp, a.get("timeout") or 120)
                    _sbx_used, _fb_reason = bool(_sbx), _fb
            except Exception:
                pass
    return {"ok": bool(run.get("ok")), "file": outp, "lines": len(code.splitlines()), "attempts": attempts,
            "sandbox": bool(_sbx_used),
            "fallback_reason": (None if _sbx_used else _fb_reason),
            "run": {"ok": run.get("ok"), "rc": run.get("rc"), "out": str(run.get("out") or "")[-3000:],
                    "err": str(run.get("err") or "")[-1000:],
                    "engine": run.get("engine")},
            "hint": "ako test padne, posalji out modelu i trazi ispravku (max 1 iteracija)"}


