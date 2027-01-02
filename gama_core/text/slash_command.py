"""Extracted from gama_harness (gama_slash_command); live harness context resolved at call time."""


def slash_command(harness, sid, text):
    """Return dict response for /clear,/model,/status,/cost,/context,/mcp,/permissions,/help or None."""
    h = harness
    CONFIG = h.CONFIG
    MCP_TOOLS = h.MCP_TOOLS
    SESSIONS = h.SESSIONS
    TOOLS = h.TOOLS
    _BOOT_TS = h._BOOT_TS
    _PUBMEM = h._PUBMEM
    _SESS_DELETED = h._SESS_DELETED
    _SLASH_NAMES = h._SLASH_NAMES
    _conv_mem_forget_sid = h._conv_mem_forget_sid
    _profile = h._profile
    _sess_deque = h._sess_deque
    _sess_persist = h._sess_persist
    _session_cost_24h = h._session_cost_24h
    _session_limit_usd = h._session_limit_usd
    _slash_mcp_names = h._slash_mcp_names
    _slash_model_get = h._slash_model_get
    _slash_model_set = h._slash_model_set
    _toolset_current = h._toolset_current
    threading = h.threading
    time = h.time
    s = str(text or "").strip()
    if not s.startswith("/") or len(s) < 2:
        return None
    head, _, rest = s.partition(" ")
    name = head[1:].strip().lower()
    args = rest.strip()
    if name not in _SLASH_NAMES:
        return None

    def _r(say, **kw):
        out = {"ok": True, "say": say, "fastpath": "slash", "engine": "slash", "command": name}
        out.update(kw)
        return out

    if name == "clear":
        try:
            _d = _sess_deque(sid)
            _n = len(_d)
            _d.clear()
        except Exception:
            _n = 0
        try:
            SESSIONS.pop(str(sid), None)
            _SESS_DELETED.add(str(sid))
        except Exception:
            pass
        try:
            if _PUBMEM is not None:
                _PUBMEM.clear_session(str(sid or ""))
        except Exception:
            pass
        try:
            _conv_mem_forget_sid(sid)  # CLEAR_FORGETS_CONV_MEMORY_V1
        except Exception:
            pass
        try:
            _sess_persist()
        except Exception:
            pass
        try:  # SESSION_TOMBSTONES_V1 (batch193)
            from gama_core.sessions.sess_tombstones import save_tombstones as _save_tombstones
            _save_tombstones(h)
        except Exception:
            pass
        return _r("Kontekst sesije je obrisan (%d poruka)." % _n, cleared=True)
    if name == "model":
        if args:
            _slash_model_set(sid, args)
            return _r("Model za ovu sesiju: %s" % args, model=args)
        _m = _slash_model_get(sid) or str(CONFIG.get("model") or "deepseek-flash")
        return _r("Model za ovu sesiju: %s" % _m, model=_m)
    if name == "status":
        _up = int(time.time() - _BOOT_TS) if _BOOT_TS else 0
        _th = int(threading.active_count())
        _ses = len(SESSIONS)
        _tools = len(TOOLS) + len(MCP_TOOLS)
        return _r("Status: uptime=%ds, threadova=%d, sesija=%d, alata=%d." % (_up, _th, _ses, _tools),
                  uptime_s=_up, threads=_th, sessions=_ses, tools=_tools)
    if name == "cost":
        try:
            _c = float(_session_cost_24h(sid))
        except Exception:
            _c = 0.0
        try:
            _lim = float(_session_limit_usd())
        except Exception:
            _lim = 0.0
        return _r("Potrosnja ove sesije (24h): %.6f USD (limit %.6f USD)." % (_c, _lim),
                  session_cost_usd=_c, session_limit_usd=_lim)
    if name == "context":
        _chars = 0
        _n = 0
        try:
            for _m in list(_sess_deque(sid)):
                _n += 1
                _chars += len(str((_m or {}).get("content") or ""))
        except Exception:
            pass
        _tok = int(_chars / 4)
        return _r("Kontekst: %d poruka, ~%d znakova, ~%d tokena." % (_n, _chars, _tok),
                  messages=_n, chars=_chars, tokens_est=_tok)
    if name == "mcp":
        _names = _slash_mcp_names()
        return _r("MCP serveri (%d): %s" % (len(_names), ", ".join(_names) if _names else "(nema)"),
                  servers=_names, count=len(_names))
    if name == "permissions":
        try:
            _ts = _toolset_current()
        except Exception:
            _ts = None
        _pol = "allowlist (%d alata)" % len(_ts) if _ts else "unrestricted (svi alati)"
        _mut = "mutating alati traze potvrdu/token; objava nikad bez izricite naredbe"
        return _r("Dozvole: profil=%s, alat-politika=%s. %s." % (_profile(), _pol, _mut),
                  profile=_profile(), toolset=_pol)
    if name == "help":
        # HELP_FULL_V1 (2026-11-12): pun HELP_TABLE iz gama_slash.py (47 komandi),
        _MAX = 4000
        _tbl = None
        try:
            import gama_slash as _GS
            _tbl = getattr(_GS, "HELP_TABLE", None)
        except Exception:
            _tbl = None
        if _tbl:
            _q = (args or "").strip().split()[0].lstrip("/").lower() if (args or "").strip() else ""
            if _q:
                _hit = None
                for _row in _tbl:
                    if str((_row or {}).get("name") or "").lstrip("/").lower() == _q:
                        _hit = _row
                        break
                if _hit is None:
                    return _r("Nepoznata komanda: /%s (vidi /help)" % _q, command=name, count=0)
                _say = "%s - %s\nPrimjer: %s" % (
                    str(_hit.get("name") or ""), str(_hit.get("description") or ""),
                    str(_hit.get("example") or ("/" + _q)))
                return _r(_say[:_MAX], command=name, count=1, table=[_hit], help_for=_q)
            _lines = []
            for _row in _tbl:
                _nm = str((_row or {}).get("name") or "").strip()
                _ds = str((_row or {}).get("description") or "").strip()
                if _nm:
                    _lines.append(("%s - %s" % (_nm, _ds)).strip())
            _say = "Komande (%d):\n" % len(_lines) + "\n".join(_lines)
            if len(_say) > _MAX:
                _keep, _used = [], 0
                for _ln in _lines:
                    if _used + len(_ln) + 1 > _MAX - 50:
                        break
                    _keep.append(_ln)
                    _used += len(_ln) + 1
                _say = "Komande (%d, skraceno):\n" % len(_lines) + "\n".join(_keep)
            return _r(_say[:_MAX], commands=_lines, table=_tbl, count=len(_tbl))
        _cmds = ["/clear - obrisi kontekst sesije", "/model [ime] - postavi/prikazi model",
                 "/status - uptime, threadovi, sesije, alati", "/cost - potrosnja sesije (24h)",
                 "/context - procjena tokena konteksta", "/mcp - lista MCP servera",
                 "/permissions - sazetak dozvola", "/help - ova lista"]
        return _r("Komande:\n" + "\n".join(_cmds), commands=_cmds)
    return None


