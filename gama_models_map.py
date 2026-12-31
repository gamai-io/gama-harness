"""Extracted from gama_harness (gama_models_map); live harness context resolved at call time."""


def models_map(harness):
    """provider -> {base,key} iz opencode configa (+ zen iz env)."""
    h = harness
    DATA_DIR = h.DATA_DIR
    _MODELS = h._MODELS
    _gamacode_keys_FILE = h._gamacode_keys_FILE
    _resolve_provider_key = h._resolve_provider_key
    _strip_jsonc = h._strip_jsonc
    json = h.json
    log = h.log
    os = h.os
    if _MODELS[0] is not None: return _MODELS[0]
    out={}
    try:
        cfgs=[os.path.join(os.path.expanduser("~"),".config","opencode","opencode.jsonc"),
              "workspace/config/opencode.jsonc"]
        cfg=None
        for c in cfgs:
            if os.path.exists(c):
                try:
                    with open(c, encoding="utf-8") as _cf:
                        cfg=json.loads(_strip_jsonc(_cf.read()))
                    break
                except Exception: pass
        for name,pv in ((cfg or {}).get("provider") or {}).items():
            opt=pv.get("options") or {}
            base=str(opt.get("baseURL") or opt.get("baseUrl") or "").rstrip("/")
            _k = str(opt.get("apiKey") or "")
            # OPENCODE_KEY_FILE_V1 (2026-12-05): {file:/path} u opencode.jsonc
            if _k.startswith("{file:") and _k.endswith("}"):
                _fp = _k[6:-1]
                try:
                    with open(_fp, encoding="utf-8") as _kf:
                        _k = _kf.read().strip()
                except Exception as _ke:
                    # ROOTLESS_KEY_FALLBACK_V1 (20.12.2026): rootless harness (User=gama)
                    _k = ""
                    try:
                        if str(_fp).startswith("workspace/"):
                            _alt = os.path.join(os.path.expanduser("~"), str(_fp)[len("workspace/"):])
                            with open(_alt, encoding="utf-8") as _kf:
                                _k = _kf.read().strip()
                    except Exception:
                        pass
                    if not _k:
                        log("models_map key fajl nedostupan (%s): %s" % (_fp, str(_ke)[:80]), "warn")
            if base: out[name]={"base":base,"key":_k}
    except Exception as e:
        log("models_map greska: %s"%str(e)[:120],"error")
    try:
        _pp_path = os.path.join(DATA_DIR, "providers.json")
        if os.path.exists(_pp_path):
            _pp_data = json.load(open(_pp_path, encoding="utf-8-sig"))
            _pp_list = _pp_data if isinstance(_pp_data, list) else (_pp_data.get("providers") or [])
            for _pp in _pp_list:
                if not isinstance(_pp, dict):
                    continue
                _pn = str(_pp.get("name") or "")
                if not _pn:
                    continue
                _pb = str(_pp.get("base") or "").rstrip("/")
                _pk = _resolve_provider_key(_pp.get("key"))
                _cur = out.get(_pn)
                if not _pk or not _pb:
                    continue
                if not _cur:
                    out[_pn] = {"base": _pb, "key": _pk}
                else:
                    _ck = _resolve_provider_key(_cur.get("key"))
                    if not _ck:
                        out[_pn] = {"base": _cur.get("base") or _pb, "key": _pk}
    except Exception as _pfe:
        log("models_map providers fallback greska: %s" % str(_pfe)[:120], "warn")
    # opencode Zen (built-in provider) iz env/keys
    try:
        zk=""
        for fp in (_gamacode_keys_FILE, os.path.expanduser("~/.gamacode_keys.env")):
            try:
                for line in open(fp):
                    if line.startswith("OPENCODE_ZEN_KEY=") or line.startswith("OPENCODE_GO_KEY="):
                        zk=line.split("=",1)[1].strip(); break
            except Exception: pass
            if zk: break
        if zk: out.setdefault("opencode",{"base":"https://opencode.ai/zen/v1","key":zk})
    except Exception: pass
    _MODELS[0]=out
    return out


