"""Extracted from gama_harness (gama_provider_settings); live harness context resolved at call time."""


def provider_settings_action(harness, payload):
    h = harness
    _PROVIDER_FILE_LOCK = h._PROVIDER_FILE_LOCK
    _PROVIDER_LOCAL_KEY = h._PROVIDER_LOCAL_KEY
    _llm_key_ok = h._llm_key_ok
    _provider_apply_active = h._provider_apply_active
    _provider_base_local = h._provider_base_local
    _provider_clear_cooldown = h._provider_clear_cooldown
    _provider_detect_local = h._provider_detect_local
    _provider_file_path = h._provider_file_path
    _provider_settings_state = h._provider_settings_state
    _provider_test_connection = h._provider_test_connection
    _provider_validate_url = h._provider_validate_url
    _provider_write_file = h._provider_write_file
    _resolve_provider_key = h._resolve_provider_key
    json = h.json
    os = h.os
    re = h.re
    urllib = h.urllib
    payload = payload if isinstance(payload, dict) else {}
    action = str(payload.get("action") or "save").strip().lower()
    path = _provider_file_path()
    if action == "test":
        # PROVIDER_TEST_OUTSIDE_LOCK_V1: network probe must not hold the provider file lock
        cur = []
        with _PROVIDER_FILE_LOCK:
            try:
                if os.path.exists(path):
                    data = json.load(open(path, encoding="utf-8-sig"))
                    if isinstance(data, list):
                        cur = [x for x in data if isinstance(x, dict) and x.get("base") and x.get("model")]
            except Exception:
                cur = []
        name = str(payload.get("name") or "").strip()
        base = str(payload.get("base") or "").strip()
        model = str(payload.get("model") or "").strip()
        key = str(payload.get("key") or "").strip()
        old = next((x for x in cur if x.get("name") == name), None)
        if not base and old:
            base = str(old.get("base") or "")
        if not model and old:
            model = str(old.get("model") or "")
        _old_base_t = str((old or {}).get("base") or "").strip().rstrip("/")
        if not key and old and str(base or "").strip().rstrip("/") == _old_base_t:
            key = _resolve_provider_key(old.get("key"))
        if not key and old and str(base or "").strip().rstrip("/") != _old_base_t and not _provider_base_local(base):
            return {"ok": False, "err": "API key is required when changing the provider base URL."}
        if not key and _provider_base_local(base):
            key = _PROVIDER_LOCAL_KEY
        okb, errb = _provider_validate_url(base)
        if errb:
            return {"ok": False, "err": errb}
        _api_t = str(payload.get("api") or payload.get("kind") or "").strip().lower()
        if old and _api_t not in ("openai", "anthropic", "claude", "gemini", "google"):
            _api_t = str(old.get("api") or old.get("kind") or "")
        _api_t = ("anthropic" if _api_t in ("anthropic", "claude")
                  else ("gemini" if _api_t in ("gemini", "google") else "openai"))
        return _provider_test_connection(okb, key, model, api=_api_t)
    with _PROVIDER_FILE_LOCK:
        cur = []
        try:
            if os.path.exists(path):
                data = json.load(open(path, encoding="utf-8-sig"))
                if isinstance(data, list):
                    cur = [x for x in data if isinstance(x, dict) and x.get("base") and x.get("model")]
        except Exception:
            cur = []
        if action in ("detect_local", "detect-local", "local_models"):
            return _provider_detect_local(str(payload.get("base") or "").strip())
        if action == "delete":
            name = str(payload.get("name") or "").strip()
            if not name:
                return {"ok": False, "err": "Provider name is required."}
            new = [x for x in cur if x.get("name") != name]
            if len(new) == len(cur):
                return {"ok": False, "err": "Provider not found."}
            _provider_write_file(new)
            _provider_apply_active(new)
            _provider_clear_cooldown(name=name)
            return {"ok": True, "deleted": name, **_provider_settings_state()}
        if action == "activate":
            name = str(payload.get("name") or "").strip()
            hit = [x for x in cur if x.get("name") == name]
            if not hit:
                return {"ok": False, "err": "Provider not found."}
            new = hit + [x for x in cur if x.get("name") != name]
            _provider_write_file(new)
            _provider_apply_active(new)
            _provider_clear_cooldown(name=name)
            return {"ok": True, "active": name, **_provider_settings_state()}
        # save / upsert
        raw_name = str(payload.get("name") or "").strip()
        base_in = str(payload.get("base") or "").strip()
        model = str(payload.get("model") or "").strip()[:200]
        key_in = str(payload.get("key") or "").strip()
        if not raw_name:
            raw_name = urllib.parse.urlsplit(base_in).hostname or "provider"
        name = re.sub(r"[^A-Za-z0-9._-]+", "-", raw_name)[:40].strip(".-_") or "provider"
        if not model:
            return {"ok": False, "err": "Model is required."}
        base, errb = _provider_validate_url(base_in)
        if errb:
            return {"ok": False, "err": errb}
        old = next((x for x in cur if x.get("name") == name), None)
        key = key_in
        if not key and old and str(base or "").strip().rstrip("/") == str(old.get("base") or "").strip().rstrip("/"):
            key = _resolve_provider_key(old.get("key"))
        if not key:
            if _provider_base_local(base):
                key = _PROVIDER_LOCAL_KEY
            else:
                return {"ok": False, "err": "API key is required."}
        if not _provider_base_local(base) and not _llm_key_ok(key):
            return {"ok": False, "err": "API key looks too short (minimum 8 characters)."}
        entry = {
            "name": name,
            "base": base,
            "key": key,
            "model": model,
            "tier": str(payload.get("tier") or "main"),
            "enabled": True,
        }
        _api_in = str(payload.get("api") or payload.get("kind") or "").strip().lower()
        if _api_in in ("anthropic", "claude", "gemini", "google", "openai"):
            entry["api"] = ("anthropic" if _api_in in ("anthropic", "claude")
                            else ("gemini" if _api_in in ("gemini", "google") else "openai"))
        elif old and str(old.get("api") or "") in ("anthropic", "gemini", "openai"):
            entry["api"] = str(old.get("api"))
        if _provider_base_local(base):
            entry["kind"] = "local"
        new = [entry] + [x for x in cur if x.get("name") != name]
        _provider_write_file(new)
        _provider_apply_active(new)
        _provider_clear_cooldown(name=name, base=base)
        return {"ok": True, "saved": name, "active": name, **_provider_settings_state()}


