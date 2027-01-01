"""Extracted from gama_harness (gama_policy_load); live harness context resolved at call time."""


def policy_load(harness, force=False):
    """Load global policy.json + project <cwd>/.gama/policy.json (mtime cache).

    PROJECT_POLICY_V1 (2026-11-12): project rules are MERGED with global ones.
    Order is deny > ask > allow; project cannot override global deny
    (deny lists are unioned, and global deny is checked before project rules).
    """
    h = harness
    POLICY_FILE = h.POLICY_FILE
    _POLICY = h._POLICY
    _POLICY_DEFAULT = h._POLICY_DEFAULT
    _POLICY_ERR = h._POLICY_ERR
    _POLICY_LOCK = h._POLICY_LOCK
    _POLICY_MTIME = h._POLICY_MTIME
    json = h.json
    os = h.os
    try:
        mt = os.path.getmtime(POLICY_FILE)
    except Exception:
        mt = None
    _ppath = ""
    _pmt = None
    try:
        _pbase = str(os.environ.get("GAMA_PROJECT_DIR") or os.getcwd())
        _ppath = os.path.join(_pbase, ".gama", "policy.json")
        _pmt = os.path.getmtime(_ppath)
    except Exception:
        _ppath = ""
        _pmt = None
    _ckey = (mt, _ppath, _pmt)
    with _POLICY_LOCK:
        if not force and _ckey == _POLICY_MTIME["v"]:
            return _POLICY
        data = None
        err = ""
        if mt is not None:
            try:
                with open(POLICY_FILE, "r", encoding="utf-8", errors="replace") as fh:
                    data = json.load(fh)
            except Exception as e:
                err = "policy.json: %s" % str(e)[:160]
        if not isinstance(data, dict):
            data = json.loads(json.dumps(_POLICY_DEFAULT))
            if mt is not None and not err:
                err = "policy.json nije objekat; koristim default"

        def _rules_of(_d):
            _rs = []
            try:
                for _r in (_d.get("rules") or []):
                    if not isinstance(_r, dict):
                        continue
                    _rt = str(_r.get("tool") or "").strip()
                    _rp = str(_r.get("pattern") or "*").strip() or "*"
                    _rd = str(_r.get("decision") or "").strip().lower()
                    if _rt and _rd in ("allow", "deny", "ask"):
                        _rs.append({"tool": _rt, "pattern": _rp, "decision": _rd})
            except Exception:
                pass
            return _rs

        try:
            _rules = _rules_of(data)
            _deny = [str(x) for x in (data.get("deny") or []) if str(x).strip()]
            _ask = [str(x) for x in (data.get("ask") or []) if str(x).strip()]
            _read_tools = [str(x) for x in (data.get("read_tools") or _POLICY_DEFAULT["read_tools"])
                           if str(x).strip()]
            _allow_read = bool(data.get("allow_read", True))
            # PROJECT_POLICY_V1: merge project (missing/invalid -> ignore, fail-open local)
            if _ppath and _pmt is not None:
                _pd = None
                try:
                    with open(_ppath, "r", encoding="utf-8", errors="replace") as _pfh:
                        _pd = json.load(_pfh)
                except Exception as _pe:
                    _pd = None
                    err = (err + " | " if err else "") + "project policy: %s" % str(_pe)[:120]
                if isinstance(_pd, dict):
                    _rules = _rules + _rules_of(_pd)
                    for _v in (_pd.get("deny") or []):
                        if str(_v).strip() and str(_v) not in _deny:
                            _deny.append(str(_v))
                    for _v in (_pd.get("ask") or []):
                        if str(_v).strip() and str(_v) not in _ask:
                            _ask.append(str(_v))
                    for _v in (_pd.get("read_tools") or []):
                        if str(_v).strip() and str(_v) not in _read_tools:
                            _read_tools.append(str(_v))
            out = {
                "version": int(data.get("version") or 1),
                "rules": _rules,
                "deny": _deny,
                "ask": _ask,
                "allow_read": _allow_read,
                "read_tools": _read_tools,
            }
        except Exception as e:
            out = json.loads(json.dumps(_POLICY_DEFAULT))
            err = "policy.json sema: %s" % str(e)[:160]
        _POLICY.clear()
        _POLICY.update(out)
        _POLICY_MTIME["v"] = _ckey
        _POLICY_ERR["v"] = err
        return _POLICY


