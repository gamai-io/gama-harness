# -*- coding: utf-8 -*-
"""MODULARIZACIJA FAZA 2: redakcija tajni (1:1 iz gama_harness.py)."""
import os
import re
import re as _re

_SECRET_RE = _re.compile(r"(hf_[A-Za-z0-9]{20,}|pypi-[A-Za-z0-9_\-]{20,}|glpat-[A-Za-z0-9_\-]{16,}|sk-[A-Za-z0-9_\-]{12,}|oc_sk_[A-Za-z0-9_\-]{8,}|ghp_[A-Za-z0-9]{20,}|xox[baprs]-[A-Za-z0-9\-]{10,}|AKIA[0-9A-Z]{16}|-----BEGIN [A-Z ]*PRIVATE KEY-----)", _re.I)

_ENV_NAME_RE = _re.compile(r"(TOKEN|SECRET|PASSW|PASSWORD|PASS|DSN|AUTH|CRED|API_?KEY|PRIVATE_?KEY|ACCESS_?KEY)", _re.I)

_ENV_LINE_RE = _re.compile(r"^\s*([A-Za-z_][A-Za-z0-9_]{0,100})\s*=\s*(.+?)\s*$")

_CRED_URL_RE = _re.compile(r"([a-z][a-z0-9+.-]*://[^\s/:@]+):([^\s/@]+)@", _re.I)

_INTERNAL_IP_RE = _re.compile(r"\b(?:100\.(?:6[4-9]|[7-9]\d|1[01]\d|12[0-7])\.\d{1,3}\.\d{1,3}|192\.168\.\d{1,3}\.\d{1,3}|10\.\d{1,3}\.\d{1,3}\.\d{1,3})\b")

_SECRET_VALUES = []
_SECRET_CACHE_TS = 0.0


def _secret_values():
    """REDACT_TTL_V1: reload secrets every 60s from env + CONFIG + providers.json."""
    global _SECRET_VALUES, _SECRET_CACHE_TS
    import time as _tm
    now = _tm.time()
    if _SECRET_VALUES and (now - _SECRET_CACHE_TS) < 60:
        return _SECRET_VALUES
    vals = []
    try:
        for k, v in list(os.environ.items()):
            if not v or len(str(v)) < 8:
                continue
            if _ENV_NAME_RE.search(str(k)) or _SECRET_RE.search(str(v)):
                vals.append(str(v))
    except Exception:
        pass
    try:  # include providers.json keys and CONFIG secrets
        import json as _js
        _p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "providers.json")
        def _walk(o, k=""):
            if isinstance(o, dict):
                for kk, vv in o.items():
                    _walk(vv, str(kk))
            elif isinstance(o, list):
                for vv in o:
                    _walk(vv, k)
            elif isinstance(o, str) and len(o) >= 8 and (_ENV_NAME_RE.search(k) or _SECRET_RE.search(o)):
                vals.append(o)
        if os.path.isfile(_p):
            with open(_p, "r", encoding="utf-8", errors="replace") as _f:
                _walk(_js.load(_f))
    except Exception:
        pass
    _SECRET_VALUES = sorted(set(vals), key=len, reverse=True)[:120]
    _SECRET_CACHE_TS = now
    return _SECRET_VALUES

def _env_scrub(s):
    """ENV_SCRUB_V1: redaktuj env-assignment linije, kredencijale u URL-ovima i poznate tajne vrijednosti."""
    try:
        txt = str(s or "")
        out_lines = []
        for ln in txt.splitlines():
            m = _ENV_LINE_RE.match(ln)
            if m and (_ENV_NAME_RE.search(m.group(1)) or _SECRET_RE.search(m.group(2))
                      or _re.match(r"^[A-Za-z0-9+/=_-]{32,}$", m.group(2))
                      or _re.match(r"^[0-9a-fA-F]{32,}$", m.group(2))):
                out_lines.append("%s=[REDACTED]" % m.group(1))
                continue
            out_lines.append(ln)
        txt = "\n".join(out_lines)
        _lines2 = txt.splitlines()
        _env_like = sum(1 for _l in _lines2 if _ENV_LINE_RE.match(_l) and _re.match(r"^[A-Z_][A-Z0-9_]{2,}=", _l.lstrip()))
        if _env_like >= 4:
            _out2 = []
            for _l in _lines2:
                _m2 = _ENV_LINE_RE.match(_l)
                if _m2 and _re.match(r"^[A-Z_][A-Z0-9_]{2,}=", _l.lstrip()):
                    _out2.append("%s=[REDACTED]" % _m2.group(1))
                else:
                    _out2.append(_l)
            txt = "\n".join(_out2)
        txt = _INTERNAL_IP_RE.sub("[internal-address]", txt)
        # REDACT_LINEAR_V1 (2026-11-30): regex was quadratic on long outputs (10MB -> 10s+).
        if len(txt) > 200000:
            txt = txt[:200000] + "\n... [REDACT_TRUNC]"
        if "://" in txt:
            txt = _CRED_URL_RE.sub(r"\1:[REDACTED]@", txt)
        for v in _secret_values():
            if v and v in txt:
                txt = txt.replace(v, "[REDACTED]")
        return txt
    except Exception:
        return s

# SECRET_KV_INLINE_V1 (2026-12-02): prose/JSON with "lozinka: X", "password=X", "token: Y"
_SECRET_KV_INLINE_RE = re.compile(
    r"(?i)\b(password|passwd|pwd|lozinka|lozinku|pristupna\s+sifra|pristupna\s+\u0161ifra|secret|api[_-]?key|apikey|token|access[_-]?key)"
    r"([\"']?)(\s*[:=]\s*)"
    r"(?!(?:\[REDACTED\]))"
    r"(\"[^\"\n]{4,}\"|'[^'\n]{4,}'|[^\s,;\"'}\]]{4,})"
)


def _kv_inline_repl(m):
    return "%s%s%s[REDACTED]" % (m.group(1), m.group(2), m.group(3))


def _secret_scrub(s):
    """SECRET_SCRUB_V1 + ENV_SCRUB_V1: ukloni kljuceve/tokene i env dumpove iz odgovora."""
    try:
        _o = _env_scrub(s)
        _o = _SECRET_RE.sub("[REDACTED]", _o)
        _o = _SECRET_KV_INLINE_RE.sub(_kv_inline_repl, _o)
        try:
            _o = re.sub(r"(?i)bearer\s+[A-Za-z0-9._\-]{16,}", "Bearer [REDACTED]", _o)
            for _pat, _rep in _REDACT_RULES:
                _o = _pat.sub(_rep, _o)
        except Exception:
            pass
        return _o
    except Exception:
        return s

_REDACT_RULES = (
    (re.compile(r"hf_[A-Za-z0-9]{20,}"), "[REDACTED]"),
    (re.compile(r"pypi-[A-Za-z0-9_\-]{20,}"), "[REDACTED]"),
    (re.compile(r"glpat-[A-Za-z0-9_\-]{16,}"), "[REDACTED]"),
    (re.compile(r"sk-ant-[A-Za-z0-9_\-]{16,}"), "[REDACTED]"),
    (re.compile(r"sk-[A-Za-z0-9_\-]{16,}"), "[REDACTED]"),
    (re.compile(r"github_pat_[A-Za-z0-9_]{20,}"), "[REDACTED]"),
    (re.compile(r"ghp_[A-Za-z0-9]{20,}"), "[REDACTED]"),
    (re.compile(r"AKIA[0-9A-Z]{16}"), "[REDACTED]"),
    (re.compile(r"xox[baprs]-[A-Za-z0-9\-]{10,}"), "[REDACTED]"),
    (re.compile(r"(?i)bearer\s+[A-Za-z0-9._\-]{16,}"), "Bearer [REDACTED]"),
)

_REDACT_KV_RE = re.compile(
    r"(?i)(password|passwd|secret|api[_-]?key|token)(\s*[:=]\s*)[\"'][^\"']{6,}[\"']"
)

_REDACT_HINTS = (
    "hf_", "pypi-", "glpat-", "sk-", "ghp_", "github_pat_", "akia", "xox", "bearer",
    "password", "passwd", "secret", "api_key", "api-key", "apikey", "token",
)

def _redact_kv_repl(m):
    return '%s%s"[REDACTED]"' % (m.group(1), m.group(2))

def _redact_secrets(text):
    """Return text with masked secrets; GAMA_REDACT_OUT=0 disables masking."""
    if not isinstance(text, str):
        return text
    if str(os.environ.get("GAMA_REDACT_OUT", "1")).strip().lower() in ("0", "false", "no", "off"):
        return text
    low = text.lower()
    if not any(_h in low for _h in _REDACT_HINTS):
        return text
    out = text
    for _pat, _rep in _REDACT_RULES:
        out = _pat.sub(_rep, out)
    return _REDACT_KV_RE.sub(_redact_kv_repl, out)

def _sanitize_tool_result(res):
    """Recursively apply _secret_scrub (tokens + env/key-value + known secrets) to tool results."""
    if isinstance(res, str):
        return _secret_scrub(res)
    if isinstance(res, dict):
        for _k in list(res.keys()):
            res[_k] = _sanitize_tool_result(res[_k])
        return res
    if isinstance(res, list):
        for _i in range(len(res)):
            res[_i] = _sanitize_tool_result(res[_i])
        return res
    if isinstance(res, tuple):
        return tuple(_sanitize_tool_result(_v) for _v in res)
    return res
