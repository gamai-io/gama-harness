"""Extracted from gama_harness (gama_sister_recover); live harness context resolved at call time."""


def sister_code_recover(harness, text, timeout=240):
    """SISTER_CODE_RECOVER_V1 (2026-11-18): when the harness agent fails on a CODE task,
    hand the task to sisters that can ACTUALLY write files (codex, opencode), then claude.
    Returns {ok, engine, out, tried} or {ok:False,...}."""
    h = harness
    _re = h._re
    claude_ask = h.claude_ask
    log = h.log
    os = h.os
    tool_codex = h.tool_codex
    tool_opencode = h.tool_opencode
    t = str(text or "").strip()
    if not t:
        return {"ok": False, "err": "no text", "tried": []}
    if _re.search(r"(?i)(rm\s+-rf|drop\s+(table|database)|mkfs|shutdown|reboot\s+now|:(){)", t):
        return {"ok": False, "err": "destruktivno — ne saljem sestrama", "tried": []}
    prompt = ("KOD ZADATAK (harness agent nije uspio). Izvrsi ga ti, pouzdano.\n"
              "Pravila: koristi APSOLUTNE putanje; prije izmjene postojeceg fajla napravi .bak_<ts> kopiju; "
              "na kraju navedi DOKAZ (komanda + rc/izlaz) i tacan spisak promijenjenih fajlova. "
              "Ne tvrdi da je uradjeno ako nisi izvrsio.\n\nZADATAK:\n" + t)
    _paths = list(dict.fromkeys(_re.findall(r"(/[^\s\"'`<>|]+?\.(?:py|js|ts|tsx|sh|md|json|txt|csv|html|css))", t)))
    _before = {}

    def _sha(_fp):
        # SISTER_PROOF_SHA_V1: mtime on some FSes has coarse resolution -> false
        try:
            if not os.path.isfile(_fp) or os.path.getsize(_fp) > 4 * 1024 * 1024:
                return ""
            import hashlib as _hl
            with open(_fp, "rb") as _fh:
                return _hl.sha256(_fh.read()).hexdigest()[:32]
        except Exception:
            return ""

    for _p in _paths[:8]:
        try:
            _before[_p] = (os.path.exists(_p),
                           os.path.getmtime(_p) if os.path.exists(_p) else 0, _sha(_p))
        except Exception:
            _before[_p] = (False, 0, "")
    _BAD = ("read-only", "read only", "permission denied", "cap_eff: 000", "nisam mogao izvrsiti",
            "ne mogu izvrsiti", "cannot write", "operation not permitted")

    def _changed():
        if not _paths:
            return None
        for _p in _paths[:8]:
            try:
                _ex, _mt = os.path.exists(_p), (os.path.getmtime(_p) if os.path.exists(_p) else 0)
                _sb = _before.get(_p) or (False, 0, "")
                if not _ex:
                    continue
                if (not _sb[0]) or _mt > (_sb[1] or 0) or (_sb[2] and _sha(_p) != _sb[2]):
                    return True
            except Exception:
                pass
        return False

    tried = []

    def _paths_in(txt):
        out_paths = []
        for _pp in _re.findall(r"(/[^\s\"'`<>|]+?\.(?:py|js|ts|tsx|sh|md|json|txt|csv|html|css))",
                               str(txt or "")):
            if _pp not in out_paths and os.path.exists(_pp):
                out_paths.append(_pp)
        return out_paths[:8]

    def _changed_in(txt):
        _ps = _paths_in(txt)
        if not _ps:
            return None
        for _pp in _ps:
            try:
                _mt = os.path.getmtime(_pp)
                _sb = _before.get(_pp) or (False, 0, "")
                if (not _sb[0]) or _mt > (_sb[1] or 0) or (_sb[2] and _sha(_pp) != _sb[2]):
                    return True
            except Exception:
                pass
        return False

    for nm, fn in (("codex", lambda: tool_codex(prompt, timeout=timeout)),
                   ("opencode", lambda: tool_opencode(prompt, timeout=timeout))):
        try:
            r = fn()
        except Exception as e:
            r = {"ok": False, "err": str(e)[:150]}
        txt = str((r or {}).get("out") or (r or {}).get("say") or "").strip()
        _low = txt.lower()
        _bad = any(b in _low for b in _BAD)
        _ch = _changed()
        if _ch is None:
            _ch = _changed_in(txt)
        _ok = bool(r.get("ok") and txt and not _bad and (_ch is True))
        tried.append("%s:%s%s" % (nm, "ok" if _ok else "no",
                                  "" if _ch is None else (":changed" if _ch else ":nochange")))
        if _ok:
            return {"ok": True, "verified": True, "engine": nm, "out": txt, "tried": tried}
        if r.get("ok") and txt and not _bad:
            return {"ok": False, "verified": False, "engine": nm, "out": txt, "tried": tried,
                    "err": "sestra returned text, but no file was changed (no evidence)"}
        if _bad:
            log("SISTER_CODE_VERIFY_V1: %s odbijen (blokada/read-only)" % nm)
    try:
        r = claude_ask(prompt, timeout=timeout)
        txt = str((r or {}).get("answer") or (r or {}).get("out") or "").strip()
        tried.append("claude:%s" % ("ok" if (r.get("ok") and txt) else "no"))
        if r.get("ok") and txt:
            _cch = _changed_in(txt)
            if _cch is True:
                return {"ok": True, "verified": True, "engine": "claude", "out": txt, "tried": tried}
            return {"ok": False, "verified": False, "engine": "claude", "out": txt, "tried": tried,
                    "err": "claude returned text, no file was changed (no evidence)"}
    except Exception as e:
        tried.append("claude:err")
    return {"ok": False, "err": "sestre nisu vratile rjesenje", "tried": tried}


