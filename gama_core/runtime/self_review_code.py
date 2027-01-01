"""Extracted from gama_harness (gama_self_review_code); live harness context resolved at call time."""


def self_review_code(harness, text, traj=None):
    """SELF_REVIEW_V1: deterministic syntax gate (py_compile) + kratki LLM review diff-a.
    Vraca (issues, diff_text, files). issues = [(sev, kind, path, detail)]."""
    h = harness
    _CODE_VERIFY_TL = h._CODE_VERIFY_TL
    _EDIT_JOURNAL = h._EDIT_JOURNAL
    llm_chat = h.llm_chat
    os = h.os
    subprocess = h.subprocess
    sys = h.sys
    issues = []
    files = []
    diff_txt = ""
    try:
        _t0 = float(getattr(_CODE_VERIFY_TL, "t0", 0) or 0)
        with _EDIT_JOURNAL.lock:
            items = [dict(x) for x in (_EDIT_JOURNAL.items or []) if float(x.get("ts") or 0) >= _t0]
        seen = set()
        _diffs = []
        for it in items:
            pth = str(it.get("path") or "")
            if not pth or pth in seen:
                continue
            seen.add(pth)
            files.append(pth)
            try:
                import difflib as _dl
                _diffs.append("".join(_dl.unified_diff(
                    str(it.get("before") or "").splitlines(True), str(it.get("after") or "").splitlines(True),
                    fromfile="a/" + pth, tofile="b/" + pth, n=2)))
            except Exception:
                pass
            if pth.endswith(".py") and os.path.isfile(pth):
                try:
                    r = subprocess.run([sys.executable, "-m", "py_compile", pth],
                                       capture_output=True, text=True, timeout=25)
                    if r.returncode != 0:
                        issues.append(("P0", "syntax", pth, ((r.stderr or "") + (r.stdout or ""))[-900:]))
                except Exception:
                    pass
        diff_txt = "\n".join(_diffs)[:6000]
        try:
            _sr_lines = int(os.environ.get("GAMA_SELF_REVIEW_LLM_LINES", "0") or 0)
        except Exception:
            _sr_lines = 0
        _need_llm = bool(issues) or (_sr_lines > 0 and diff_txt.count("\n") > _sr_lines)
        if diff_txt and _need_llm and str(os.environ.get("GAMA_SELF_REVIEW", "1")).lower() not in ("0", "false", "off", "no"):
            try:
                _rv = llm_chat([
                    {"role": "system", "content": "Ti si strogi code reviewer. Diff je VEC primijenjen i testovi su "
                                                  "pokrenuti. Prijavi SAMO objektivne P0 defekte: syntax error, runtime "
                                                  "crash, sigurnost, gubitak podataka ili nesklad sa testovima. NE "
                                                  "komentarisi namjeru izmjene, stil ni poslovnu logiku ako je testirana. "
                                                  "Ako nema takvih, vrati tacno 'OK'. Max 3 linije, svaka 'P0: ...', bez uvoda."},
                    {"role": "user", "content": "DIFF:\n" + diff_txt}
                ], timeout=30)
                _txt = str(((_rv.get("message") or {}).get("content")) or "").strip()
                for _ln in _txt.splitlines():
                    _ln = _ln.strip()
                    if _ln.upper().startswith("P0:") and len(issues) < 6:
                        issues.append(("P0", "review", "-", _ln[3:].strip()[:400]))
            except Exception:
                pass
    except Exception:
        pass
    return issues, diff_txt, files


