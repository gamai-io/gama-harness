"""Extracted from gama_harness (gama_hooks_norm); live harness context resolved at call time."""


def hooks_norm(harness, data, source="workspace"):
    """Normalizuj hooks.json -> {event: [{matcher, argv, timeout_s, on_error, source}]}."""
    _h = harness
    _HOOK_ALIASES = _h._HOOK_ALIASES
    _HOOK_DEFAULT_TIMEOUT = _h._HOOK_DEFAULT_TIMEOUT
    _HOOK_EVENTS = _h._HOOK_EVENTS
    _HOOK_HTTP_MAX_TIMEOUT = _h._HOOK_HTTP_MAX_TIMEOUT
    _HOOK_HTTP_TIMEOUT = _h._HOOK_HTTP_TIMEOUT
    _shlex = _h._shlex
    out = {}
    if not isinstance(data, dict):
        return out
    h = data.get("hooks") if isinstance(data.get("hooks"), dict) else data
    if not isinstance(h, dict):
        return out
    for ev in _HOOK_EVENTS:
        items = list(h.get(ev) or [])
        for _al in _HOOK_ALIASES.get(ev, ()):  # CORE_B_HOOK_ALIASES: pre_tool/session_end itd.
            _more = h.get(_al)
            if isinstance(_more, list):
                items.extend(_more)
        if not isinstance(items, list):
            continue
        chain = []
        flat = []

        def _expand(_items, _inherit="", _depth=0):
            if _depth > 8:
                return
            for _it in _items:
                if not isinstance(_it, dict):
                    continue
                _m = str(_it.get("matcher") or _inherit or "")
                _nested = _it.get("hooks")
                _has_cmd = _it.get("command") is not None or _it.get("cmd") is not None
                _typ = str(_it.get("type") or "").strip().lower()
                if isinstance(_nested, list) and not _has_cmd and _typ in ("", "group", "hooks"):
                    _expand(_nested, _m, _depth + 1)
                    continue
                _c = dict(_it)
                if _m and not _c.get("matcher"):
                    _c["matcher"] = _m
                flat.append(_c)
        _expand(items)
        for it in flat:
            cmd = it.get("command") if it.get("command") is not None else it.get("cmd")
            args_field = it.get("args")
            if isinstance(cmd, str):
                if isinstance(args_field, (list, tuple)):
                    import os as _os_a
                    if _os_a.path.isfile(cmd):
                        argv = [cmd]
                    else:
                        try:
                            argv = _shlex.split(cmd)
                        except Exception:
                            argv = [cmd]
                    argv = argv + [str(x) for x in args_field]
                else:
                    try:
                        argv = _shlex.split(cmd)
                    except Exception:
                        argv = []
            elif isinstance(cmd, (list, tuple)):
                argv = [str(x) for x in cmd]
                if isinstance(args_field, (list, tuple)):
                    argv = argv + [str(x) for x in args_field]
            else:
                argv = []
            # CORE_D_HTTP_HOOKS: {type:"http", url, method?, headers?, timeout_ms?} pored argv.
            hp = it.get("http") if isinstance(it.get("http"), dict) else None
            if hp is None and str(it.get("type") or "").strip().lower() == "http":
                hp = it
            http_cfg = None
            if isinstance(hp, dict) and str(hp.get("url") or "").strip():
                _hm = str(hp.get("method") or "POST").strip().upper()
                if _hm not in ("GET", "POST", "PUT", "PATCH"):
                    _hm = "POST"
                _hdr = {str(k): str(v) for k, v in (hp.get("headers") or {}).items()} \
                    if isinstance(hp.get("headers"), dict) else {}
                try:
                    _hto = float(hp.get("timeout_ms") or (_HOOK_HTTP_TIMEOUT * 1000)) / 1000.0
                except Exception:
                    _hto = _HOOK_HTTP_TIMEOUT
                _hto = max(0.1, min(_HOOK_HTTP_MAX_TIMEOUT, _hto))
                http_cfg = {"url": str(hp.get("url")).strip(), "method": _hm,
                            "headers": _hdr, "timeout_s": _hto}
            _typ = str(it.get("type") or "").strip().lower()
            if _typ not in ("", "command", "http"):
                continue  # prompt/agent hook types are not executed here
            if argv:
                import os as _os_v
                _first = argv[0]
                _base = _os_v.path.basename(_first).lower()
                _bad_shell = {"sh", "bash", "dash", "zsh", "ksh", "cmd", "cmd.exe", "powershell",
                              "powershell.exe", "pwsh", "env", "busybox", "xargs", "setsid", "nohup", "timeout"}
                if _base in _bad_shell:
                    continue
                if any(any(ord(ch) < 32 for ch in str(x)) for x in argv):
                    continue
                if _os_v.path.isabs(_first) and not (_os_v.path.isfile(_first) and _os_v.access(_first, _os_v.X_OK)):
                    continue
            if not argv and not http_cfg:
                continue
            try:
                to = float(it.get("timeout_s") or it.get("timeout") or _HOOK_DEFAULT_TIMEOUT)
            except Exception:
                to = _HOOK_DEFAULT_TIMEOUT
            to = max(0.1, min(60.0, to))
            if http_cfg:
                to = http_cfg["timeout_s"]
            oe = str(it.get("on_error") or it.get("onFailure") or "").strip().lower()
            _oe_def = "block" if ev == "PreToolUse" else "allow"  # HOOK_FAILCLOSED_V1: PreToolUse default block
            chain.append({"matcher": str(it.get("matcher") or ""),
                          "argv": argv, "http": http_cfg, "timeout_s": to, "source": source,
                          "on_error": ("block" if (oe in ("block", "deny", "fail_closed", "closed") or (oe == "" and _oe_def == "block")) else "allow")})
        out[ev] = chain
    return out


