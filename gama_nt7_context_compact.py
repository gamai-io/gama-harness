"""Extracted from gama_harness (gama_nt7_context_compact); live harness context resolved at call time."""


def nt7_context_compact(harness, args):
    """NATIVE_TOOLS_7_V1: deterministic session summary (without LLM), write to _context/<sid>.md."""
    h = harness
    SESSIONS = h.SESSIONS
    SESSIONS_LOCK = h.SESSIONS_LOCK
    SESSION_FILE = h.SESSION_FILE
    _CTX_DECISION_RE = h._CTX_DECISION_RE
    _CTX_DIR = h._CTX_DIR
    _CTX_FILE_RE = h._CTX_FILE_RE
    _TODO_FILE = h._TODO_FILE
    _ctx_txt = h._ctx_txt
    _cur_sid_now = h._cur_sid_now
    _re = h._re
    json = h.json
    os = h.os
    time = h.time
    _a = args if isinstance(args, dict) else {}
    _sid = str(_a.get("sid") or "").strip()
    if not _sid:
        try:
            _sid = str(_cur_sid_now() or "")
        except Exception:
            _sid = ""
    _sid = (_sid or "default")[:120]
    try:
        _keep_files = max(1, min(80, int(_a.get("keep_files") or 12)))
    except Exception:
        _keep_files = 12
    try:
        _keep_msgs = max(4, min(60, int(_a.get("keep_messages") or 20)))
    except Exception:
        _keep_msgs = 20
    try:
        _maxc = max(500, min(40000, int(_a.get("max_chars") or 12000)))
    except Exception:
        _maxc = 12000
    _msgs = []
    try:
        with SESSIONS_LOCK:
            _dq = SESSIONS.get(_sid)
            if _dq:
                _msgs = [dict(m) for m in list(_dq)]
    except Exception:
        _msgs = []
    if not _msgs:
        try:
            with open(SESSION_FILE, encoding="utf-8") as _f:
                _all = json.load(_f) or {}
            _msgs = [m for m in (_all.get(_sid) or []) if isinstance(m, dict)]
        except Exception:
            _msgs = []
    _msgs = _msgs[-_keep_msgs:]
    _decisions, _files = [], []
    _ds, _fs = set(), set()
    for _m in _msgs:
        _txt = _ctx_txt(_m.get("content"))
        for _ln in str(_txt).splitlines():
            _l = _ln.strip(" -\t")
            if not _l:
                continue
            if len(_l) >= 12 and _CTX_DECISION_RE.search(_l) and _l not in _ds:
                _ds.add(_l)
                if len(_decisions) < 12:
                    _decisions.append(_l[:300])
        for _f7 in _CTX_FILE_RE.findall(str(_txt)):
            if _f7 not in _fs:
                _fs.add(_f7)
                if len(_files) < _keep_files:
                    _files.append(_f7[:240])
    _todos = []
    try:
        with open(_TODO_FILE, encoding="utf-8") as _f:
            _td = (json.load(_f) or {}).get(_sid) or {}
        _todos = [{"text": _x.get("text"), "status": _x.get("status")} for _x in (_td.get("items") or [])][:60]
    except Exception:
        _todos = []
    _L = ["# Kontekst (compact) — %s" % _sid, "",
          "- **Sesija:** `%s`" % _sid,
          "- **Kreirano:** %s" % time.strftime("%Y-%m-%d %H:%M:%S"),
          "- **Poruke:** %d (zadnjih %d)" % (len(_msgs), _keep_msgs), "",
          "## Odluke / pravila", ""]
    _L += (["- %s" % _d for _d in _decisions] if _decisions else ["- (nema izdvojenih odluka)"])
    _L += ["", "## Fajlovi", ""]
    _L += (["- `%s`" % _f for _f in _files] if _files else ["- (nema pomenutih fajlova)"])
    _L += ["", "## Todo", ""]
    _L += (["- [%s] %s" % (_t.get("status"), _t.get("text")) for _t in _todos] if _todos else ["- (nema)"])
    _L += ["", "## Zadnje poruke", ""]
    for _m in _msgs:
        _role = str(_m.get("role") or "?")
        _txt = " ".join(_ctx_txt(_m.get("content")).split())
        _L.append("- **%s:** %s" % (_role, _txt[:700] + ("…" if len(_txt) > 700 else "")))
    _md = "\n".join(_L).strip() + "\n"
    _trunc = False
    if len(_md) > _maxc:
        _md = _md[:_maxc].rstrip() + "\n\n…[skraceno na %d znakova]\n" % _maxc
        _trunc = True
    _safe = _re.sub(r"[^A-Za-z0-9_.-]+", "_", _sid).strip("._")[:80] or "default"
    try:
        os.makedirs(_CTX_DIR, mode=0o700, exist_ok=True)
        try:
            os.chmod(_CTX_DIR, 0o700)
        except Exception:
            pass
        _path = os.path.join(_CTX_DIR, "%s.md" % _safe)
        _tmp = _path + ".tmp"
        with open(_tmp, "w", encoding="utf-8") as _f:
            _f.write(_md)
        try:
            os.chmod(_tmp, 0o600)
        except Exception:
            pass
        os.replace(_tmp, _path)
    except Exception as _e:
        return {"ok": False, "sid": _sid, "err": "context write: %s" % str(_e)[:200]}
    return {"ok": True, "sid": _sid, "path": _path, "chars": len(_md), "truncated": _trunc,
            "messages": len(_msgs), "summary": {"decisions": _decisions, "files": _files, "todos": _todos},
            "counts": {"decisions": len(_decisions), "files": len(_files), "todos": len(_todos)}}


