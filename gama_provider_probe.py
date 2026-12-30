"""Provider URL validation and connection probe extracted from gama_harness."""
from __future__ import annotations
import urllib.parse

try:
    import requests
except Exception:
    requests = None


def provider_validate_url(base):
    b = str(base or "").strip().rstrip("/")
    if not b:
        return "", "Base URL is required."
    if any(ch in b for ch in ("\n", "\r", "\t", " ")):
        return "", "Base URL must not contain spaces."
    try:
        u = urllib.parse.urlsplit(b)
    except Exception:
        return "", "Invalid base URL."
    if u.scheme not in ("http", "https"):
        return "", "Base URL must start with http:// or https://."
    if not u.hostname:
        return "", "Base URL needs a hostname."
    if u.username or u.password:
        return "", "Base URL must not contain credentials."
    return b, ""


def provider_test_connection(base, key, model, timeout=12, api="openai", requests_mod=None):
    _rq = requests_mod if requests_mod is not None else requests
    if _rq is None:
        return {"ok": False, "err": "requests module is not available"}
    b = str(base or "").rstrip("/")
    if not b:
        return {"ok": False, "err": "Base URL is required."}
    _kind_t = "openai"
    _PA_t = None
    try:
        import gama_provider_adapters as _PA_t
        _kind_t = _PA_t.adapter_kind({"api": api})
    except Exception:
        _PA_t = None
        _kind_t = "openai"
    if _kind_t != "openai" and _PA_t is not None:
        _def_model = "claude-sonnet-4-5" if _kind_t == "anthropic" else "gemini-2.5-flash"
        try:
            _url_t, _body_t, _hdrs_t = _PA_t.build_request(
                _kind_t, b, str(model or _def_model),
                [{"role": "user", "content": "ping"}],
                max_tokens=1, temperature=0, key=key, stream=False)
            r_n = _rq.post(_url_t, json=_body_t, headers=_hdrs_t, timeout=timeout)
            st_n = int(getattr(r_n, "status_code", 0) or 0)
            if st_n == 200:
                return {"ok": True, "status": st_n, "models": []}
            if st_n in (401, 403):
                return {"ok": False, "status": st_n,
                        "err": "Authentication failed (HTTP %d). Check the API key." % st_n}
            _em_n = ""
            try:
                _ej_n = r_n.json() or {}
                if isinstance(_ej_n, dict):
                    _er_n = _ej_n.get("error")
                    if isinstance(_er_n, dict):
                        _em_n = str(_er_n.get("message") or _er_n.get("type") or "")
                    else:
                        _em_n = str(_er_n or _ej_n.get("message") or "")
            except Exception:
                _em_n = ""
            if _em_n:
                try:
                    _em_n = _PA_t.scrub(_em_n)
                except Exception:
                    pass
            _em_n = " ".join(str(_em_n).split())[:180]
            return {"ok": False, "status": st_n,
                    "err": "Provider rejected the request (HTTP %d)%s" % (
                        st_n, (": " + _em_n) if _em_n else "")}
        except Exception as _en:
            _emsg_n = str(_en)
            try:
                _emsg_n = _PA_t.scrub(_emsg_n)
            except Exception:
                pass
            return {"ok": False, "err": "Connection failed: " + _emsg_n[:160]}
    hdrs = {"Accept": "application/json", "User-Agent": "gamacode-byok-test/1.0"}
    if key:
        hdrs["Authorization"] = "Bearer " + str(key)
    last_err = ""
    try:
        r = _rq.get(b + "/models", headers=hdrs, timeout=timeout)
        st = int(getattr(r, "status_code", 0) or 0)
        if st == 200:
            ids = []
            try:
                j = r.json() or {}
                arr = j.get("data") if isinstance(j, dict) else (j if isinstance(j, list) else [])
                if isinstance(arr, list):
                    ids = [str((x or {}).get("id") or "") for x in arr if isinstance(x, dict)][:15]
                    ids = [x for x in ids if x]
            except Exception:
                pass
            return {"ok": True, "status": st, "models": ids}
        if st in (401, 403):
            return {"ok": False, "status": st, "err": "Authentication failed (HTTP %d). Check the API key." % st}
        last_err = "HTTP %d" % st
    except Exception as _e:
        last_err = str(_e)[:160]
    try:
        body = {"model": str(model or "gpt-4o-mini"),
                "messages": [{"role": "user", "content": "ping"}],
                "max_tokens": 1, "temperature": 0}
        r2 = _rq.post(b + "/chat/completions", json=body, headers=dict(hdrs, **{"Content-Type": "application/json"}),
                           timeout=timeout)
        st2 = int(getattr(r2, "status_code", 0) or 0)
        if st2 == 200:
            return {"ok": True, "status": st2, "models": []}
        if st2 in (401, 403):
            return {"ok": False, "status": st2, "err": "Authentication failed (HTTP %d). Check the API key." % st2}
        try:
            ej = r2.json() or {}
            em = (ej.get("error") or {}).get("message") if isinstance(ej, dict) else ""
            em = str(em or "")[:180]
        except Exception:
            em = ""
        return {"ok": False, "status": st2, "err": "Provider rejected the request (HTTP %d)%s" % (st2, (": " + em) if em else "")}
    except Exception as _e2:
        return {"ok": False, "err": ("Connection failed: " + str(_e2)[:160]) if not last_err else
                ("Connection failed (%s; %s)" % (last_err, str(_e2)[:120]))}
