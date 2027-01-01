"""AUTO_DIAG_LSP_V1: append real LSP diagnostics to successful edit results.

Stdlib only; gama_lsp_manager is imported lazily inside post_edit_diagnostics so
this module never imports the harness at import time.
"""
from __future__ import annotations

import math
import os

MAX_ERRORS = 10
MAX_FILE_BYTES = 512 * 1024
_BLOCKED = ("/proc", "/sys", "/dev", "/boot", "/run")
_FALSY = ("0", "false", "off", "no")
_COMPILE_LIKE = ("py_compile", "json", "tsc", "python", "lua")
_SEV = {1: "error", 2: "warning", 3: "info", 4: "hint"}


def _env_on(name: str) -> bool:
    try:
        val = str(os.environ.get(name, "1")).strip().lower()
        return val not in _FALSY
    except Exception:
        return True


def _log(harness, msg: str, level: str = "warn") -> None:
    try:
        fn = getattr(harness, "log", None)
        if callable(fn):
            fn(msg, level)
    except Exception:
        pass


def _timeout_value(timeout) -> float:
    raw = os.environ.get("GAMA_AUTO_DIAG_LSP_TIMEOUT", "3.0") if timeout is None else timeout
    try:
        val = float(raw)
    except Exception:
        val = 3.0
    if not math.isfinite(val):
        val = 3.0
    return max(0.5, min(10.0, val))


def _add_candidate(out: list, val) -> None:
    if isinstance(val, str):
        s = val.strip()
        if s:
            out.append(s)
    elif isinstance(val, dict):
        p = val.get("path") or val.get("file")
        if isinstance(p, str) and p.strip():
            out.append(p.strip())


def _extract_paths(args) -> list[str]:
    if not isinstance(args, dict):
        return []
    cands: list[str] = []
    _add_candidate(cands, args.get("path"))
    _add_candidate(cands, args.get("file"))
    for key in ("paths", "files", "edits"):
        seq = args.get(key)
        if isinstance(seq, (list, tuple)):
            for item in seq:
                _add_candidate(cands, item)
    good: list[str] = []
    seen: set[str] = set()
    for raw in cands:
        try:
            real = os.path.realpath(os.path.expanduser(raw))
            if any(real == b or real.startswith(b + "/") for b in _BLOCKED):
                continue
            if not os.path.isfile(real):
                continue
            if os.path.getsize(real) > MAX_FILE_BYTES:
                continue
            if real in seen:
                continue
            seen.add(real)
            good.append(real)
        except Exception:
            continue
    return good


def _norm_sev(val) -> str:
    if isinstance(val, bool):
        return "error"
    if isinstance(val, int):
        return _SEV.get(val, "info")
    if isinstance(val, str):
        s = val.strip().lower()
        if s.isdigit():
            return _SEV.get(int(s), "info")
        if s:
            return s
    return "error"


def _int_or_none(val):
    if val is None or isinstance(val, bool):
        return None
    try:
        return int(val)
    except Exception:
        return None


def _err_key(line, severity, message) -> tuple:
    return (line or 0, str(severity or "error").lower(), str(message or "")[:120])


def _existing_keys(errs: list) -> set:
    keys = set()
    for e in errs:
        if not isinstance(e, dict):
            continue
        keys.add(_err_key(_int_or_none(e.get("line")), _norm_sev(e.get("severity")),
                          e.get("message")))
    return keys


def _compile_line_exists(errs: list, line) -> bool:
    if line is None:
        return False
    for e in errs:
        if not isinstance(e, dict):
            continue
        src = str(e.get("source") or "").strip().lower()
        if src not in _COMPILE_LIKE:
            continue
        if _int_or_none(e.get("line")) == line:
            return True
    return False


def post_edit_diagnostics(harness, name, args, res, timeout=None):
    """Append LSP error diagnostics into res['diag']; never raises."""
    try:
        if not _env_on("GAMA_AUTO_DIAG"):
            return res
        if not _env_on("GAMA_AUTO_DIAG_LSP"):
            return res
        if not isinstance(res, dict) or res.get("ok") is not True:
            return res
        tools = getattr(harness, "_AUTO_DIAG_TOOLS", None)
        if tools is None:
            return res
        if str(name) not in tools:
            return res
        paths = _extract_paths(args)
        if not paths:
            return res
        try:
            import gama_lsp_manager as LM
        except Exception as _ie:
            _log(harness, "AUTO_DIAG_LSP_V1 skip: %s" % str(_ie)[:120], "warn")
            return res
        supported = []
        for p in paths:
            lang = LM.language_of(p)
            if lang:
                supported.append((p, lang))
        if not supported:
            return res
        to = _timeout_value(timeout)
        diag = None
        errs = None

        files_n = 0
        new_total = 0
        lsp_err_total = 0
        lsp_warn_total = 0
        any_degraded = False
        last_server = None
        last_lang = None
        last_fallback = None
        last_fallback_error = None
        fail_errs: list[str] = []
        ok_runs = 0

        for path, lang in supported:
            files_n += 1
            try:
                r = LM.diagnostics(path, timeout=to)
            except Exception as _de:
                _log(harness, "AUTO_DIAG_LSP_V1 skip: %s" % str(_de)[:160], "warn")
                return res
            if diag is None:
                diag = res.get("diag")
                if not isinstance(diag, dict):
                    diag = {"ok": True, "errors": []}
                    res["diag"] = diag
                if not isinstance(diag.get("errors"), list):
                    diag["errors"] = []
                errs = diag["errors"]
            if not isinstance(r, dict) or r.get("ok") is not True:
                if isinstance(r, dict):
                    msg = str(r.get("error") or "diagnostics failed")
                else:
                    msg = "unexpected response"
                msg = msg[:200]
                fail_errs.append(msg)
                _log(harness, "AUTO_DIAG_LSP_V1: %s %s" % (os.path.basename(path), msg), "warn")
                continue
            ok_runs += 1
            srv = r.get("server")
            if srv:
                last_server = srv
            last_lang = r.get("lang") or lang
            degraded = bool(r.get("degraded") or r.get("fallback"))
            if degraded:
                any_degraded = True
                if r.get("fallback"):
                    last_fallback = r.get("fallback")
                if r.get("error"):
                    last_fallback_error = str(r.get("error"))[:200]
            items = r.get("diagnostics")
            if not isinstance(items, list):
                items = []
            for d in items:
                if not isinstance(d, dict):
                    continue
                sev = _norm_sev(d.get("severity"))
                if sev == "warning":
                    lsp_warn_total += 1
                    continue
                if sev != "error":
                    continue
                lsp_err_total += 1
                if degraded:
                    # Degraded fallback (e.g. py_syntax) is compile-like only;
                    # record degraded status, don't duplicate auto_diag errors.
                    continue
                msg = str(d.get("message") or "")[:300]
                line = _int_or_none(d.get("line"))
                col = _int_or_none(d.get("col"))
                if col is None:
                    col = _int_or_none(d.get("character"))
                src = d.get("source") or last_server or "lsp"
                if _compile_line_exists(errs, line):
                    continue
                if _err_key(line, "error", msg) in _existing_keys(errs):
                    continue
                if new_total >= MAX_ERRORS:
                    continue
                entry = {"severity": "error", "line": line, "col": col,
                         "file": path, "source": str(src), "message": msg}
                if d.get("code") is not None:
                    entry["code"] = d.get("code")
                errs.append(entry)
                new_total += 1

        if new_total > 0:
            diag["ok"] = False
            prev = str(diag.get("hint") or "").strip()
            add = "LSP diagnostics reported %d error(s) — fix them before testing." % new_total
            if not prev:
                hint = add
            elif add in prev:
                hint = prev
            else:
                hint = (prev + " " + add)[:500]
            diag["hint"] = hint
            _log(harness, "AUTO_DIAG_LSP_V1: %d LSP error(s) appended" % new_total, "warn")

        if ok_runs:
            summary = {
                "ok": True,
                "server": last_server,
                "lang": last_lang,
                "errors": new_total,
                "errors_total": lsp_err_total,
                "warnings": lsp_warn_total,
                "degraded": any_degraded,
                "timeout_s": to,
                "files": files_n,
            }
            if any_degraded and last_fallback:
                summary["fallback"] = last_fallback
            if any_degraded and last_fallback_error:
                summary["error"] = last_fallback_error
            if fail_errs:
                summary["ok"] = False
                summary["degraded"] = True
                summary.setdefault("error", fail_errs[0][:200])
            diag["lsp"] = summary
        else:
            diag["lsp"] = {
                "ok": False,
                "degraded": True,
                "error": (fail_errs[0] if fail_errs else "diagnostics failed")[:200],
                "timeout_s": to,
            }
        return res
    except Exception as _pe:
        _log(harness, "AUTO_DIAG_LSP_V1 skip: %s" % str(_pe)[:160], "warn")
        return res
