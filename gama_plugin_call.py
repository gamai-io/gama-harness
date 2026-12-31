"""Extracted from gama_harness (gama_plugin_call); live harness context resolved at call time."""


def plugin_call(harness, full, args):
    """Call plugin tool. Always return dict; error/timeout = {ok:false}, never exception."""
    h = harness
    PLUGIN_DIR = h.PLUGIN_DIR
    PLUGIN_TOOLS = h.PLUGIN_TOOLS
    _CUR_SID_V = h._CUR_SID_V
    _PLUGIN_LOCK = h._PLUGIN_LOCK
    _PLUGIN_MAX_OUT = h._PLUGIN_MAX_OUT
    _budget_precheck = h._budget_precheck
    _no_limit = h._no_limit
    _plugin_bwrap_cmd = h._plugin_bwrap_cmd
    _plugin_log = h._plugin_log
    _plugin_maybe_reload = h._plugin_maybe_reload
    _plugin_resolve_cmd = h._plugin_resolve_cmd
    _plugin_run_killpg = h._plugin_run_killpg
    _plugin_sandbox_on = h._plugin_sandbox_on
    _plugin_validate_args = h._plugin_validate_args
    json = h.json
    os = h.os
    subprocess = h.subprocess
    time = h.time
    t0 = time.time()
    _plugin_maybe_reload()
    with _PLUGIN_LOCK:  # PLUGIN_HOT_RELOAD_RACE_V1: citaj konzistentan snapshot
        _spec0 = PLUGIN_TOOLS.get(str(full))
        spec = dict(_spec0) if isinstance(_spec0, dict) else None
    if not spec:
        return {"ok": False, "err": "unknown plugin tool '%s'" % full}
    try:
        _bpm = _budget_precheck([{"role": "user", "content": json.dumps({"tool": full, "args": args},
                                                                        ensure_ascii=False)}],
                                model=None, sid=(_CUR_SID_V.get() or None), max_out=512)
        if _bpm:
            _bpm.update({"plugin": spec.get("plugin"), "tool": str(full)})
            return _bpm
    except Exception:
        pass
    a = dict(args or {})
    confirm = bool(a.pop("confirm", False)) or _no_limit()
    se = spec.get("side_effect") or "none"
    _tn = str(spec.get("tool") or str(full).rsplit("__", 1)[-1] or "").strip().lower()
    _name_gate = _tn in ("shell", "run", "exec", "bash")
    if (se in ("write", "send", "destructive") or _name_gate) and not confirm:
        _plugin_log("gate: %s odbijen (side_effect=%s, name_gate=%s bez confirm:true)"
                    % (full, se, _name_gate))
        return {"ok": False, "gated": True, "plugin": spec.get("plugin"), "side_effect": se,
                "name_gate": _name_gate,
                "err": "Plugin '%s' has side_effect=%s%s; confirmation required: retry the call with confirm:true."
                       % (full, se, " (run/shell alat)" if _name_gate else "")}
    verr = _plugin_validate_args(spec.get("schema") or {}, a)
    if verr:
        return {"ok": False, "plugin": spec.get("plugin"), "err": "argumenti: %s" % verr}
    pname = spec.get("plugin") or "unknown"
    pdir = os.path.join(PLUGIN_DIR, pname)
    cwd = os.path.join("/tmp", "plugin-%s" % pname)
    try:
        os.makedirs(cwd, exist_ok=True)
    except Exception:
        cwd = "/tmp"
    cmd = _plugin_resolve_cmd(pdir, list(spec.get("command") or []))
    if not cmd:
        return {"ok": False, "plugin": pname, "err": "plugin '%s' has no command" % pname}
    env = {"PATH": os.environ.get("PATH") or "/usr/local/bin:/usr/bin:/bin",
           "LANG": os.environ.get("LANG") or "C.UTF-8",
           "HOME": "/tmp"}
    for _k, _pth in (("GAMA_HARNESS_TOKEN", "/etc/gama-harness.env"),
                     ("GAMA_HC_TOKEN", "/etc/gama-hc-token.env"),
                     ("GAMA_BRAIN_TOKEN", "/etc/memory.token")):
        _v = os.environ.get(_k)
        if not _v and os.path.exists(_pth):
            try:
                for _ln in open(_pth, encoding="utf-8", errors="replace"):
                    if _ln.startswith(_k + "="):
                        _v = _ln.split("=", 1)[1].strip()
                        break
            except Exception:
                pass
        if _v:
            env[_k] = _v
    tmo = float(spec.get("timeout_s") or 20)
    _run_cmd = cmd
    _sandboxed = False
    _perms0 = spec.get("permissions") or {}
    _pp_par = None
    _pp_ch = None
    try:  # PERMISSION_PROFILES_PLUGIN_V1: plugin is a child of the active profile (no escalation)
        import gama_permission_profiles as _PPplg, gama_permission_modes as _PMplg
        _pp_par = _PPplg.get_active_profile() or _PMplg.current_profile(str(_CUR_SID_V.get() or ""))
        if isinstance(_pp_par, dict):
            _pp_par = {k: v for k, v in _pp_par.items() if k != "ok"}
            _pp_ch = _PPplg.child_profile(_pp_par, kind="plugin")
            _pdec = _PPplg.check_tool(_pp_ch, str(full), args or {})
            if str(_pdec.get("effect") or "") == "deny":
                return {"ok": False, "denied": "permission_profile", "plugin": spec.get("plugin"),
                        "tool": str(full), "reason": _pdec.get("reason"),
                        "err": "PERMISSION_PROFILE plugin deny: %s" % _pdec.get("reason")}
    except Exception as _ppe:
        return {"ok": False, "denied": "permission_profile_error", "plugin": spec.get("plugin"),
                "tool": str(full), "err": "PERMISSION_PROFILE error (fail-closed): %s" % str(_ppe)[:120]}
    _pp_restricted = bool(isinstance(_pp_par, dict) and ((not _pp_par.get("network")) or _pp_par.get("fs_roots_enforced")))
    if isinstance(_pp_par, dict):
        _mnet0 = bool(_perms0.get("net")) or str(os.environ.get("GAMA_PLUGIN_SANDBOX_NET", "0")).strip().lower() in ("1", "true", "on", "yes")
        if _mnet0 and not bool(_pp_par.get("network")):
            return {"ok": False, "denied": "permission_profile", "plugin": spec.get("plugin"),
                    "tool": str(full), "profile": _pp_par,
                    "err": "PERMISSION_PROFILE: plugin network is disabled by parent profile"}
        if _pp_par.get("fs_roots_enforced") and isinstance(_pp_ch, dict) and _perms0.get("fs_roots"):
            _allow_r0 = [os.path.realpath(x) for x in (_pp_ch.get("fs_roots") or [])]
            for _mr0 in (_perms0.get("fs_roots") or []):
                _mrr0 = os.path.realpath(str(_mr0))
                if not any(_mrr0 == a or _mrr0.startswith(a.rstrip("/") + "/") for a in _allow_r0):
                    return {"ok": False, "denied": "permission_profile", "plugin": spec.get("plugin"),
                            "tool": str(full), "profile": _pp_ch,
                            "err": "PERMISSION_PROFILE: plugin fs_roots outside parent profile"}
    if _plugin_sandbox_on() and not _perms0.get("self_sandbox"):
        try:
            _perms = dict(_perms0)
            _net = bool(_perms.get("net")) or \
                   str(os.environ.get("GAMA_PLUGIN_SANDBOX_NET", "0")).strip().lower() in ("1", "true", "on", "yes")
            if isinstance(_pp_par, dict):
                _net = _net and bool(_pp_par.get("network"))
                if _pp_par.get("fs_roots_enforced") and isinstance(_pp_ch, dict):
                    _allow_r = [os.path.abspath(x) for x in (_pp_ch.get("fs_roots") or [])]
                    _m_r = [os.path.abspath(x) for x in (_perms.get("fs_roots") or [])]
                    if _m_r:
                        _perms["fs_roots"] = [r for r in _m_r if any(
                            r == a or r.startswith(a.rstrip("/") + "/") for a in _allow_r)]
                    else:
                        _perms["fs_roots"] = _allow_r
            _bw = _plugin_bwrap_cmd(cmd, cwd, pdir, net=_net, fs_roots=_perms.get("fs_roots") or [], extra_env=env)
            if _bw:
                _run_cmd = _bw
                _sandboxed = True
        except Exception:
            _run_cmd = cmd
            _sandboxed = False
    try:
        _rc, _out, _err = _plugin_run_killpg(_run_cmd, cwd, env, json.dumps(a, ensure_ascii=False), tmo)
    except subprocess.TimeoutExpired:
        _plugin_log("timeout: %s (%ss, killpg)" % (full, tmo), "warning")
        return {"ok": False, "plugin": pname, "timeout": True, "timeout_s": tmo,
                "err": "plugin '%s' timeout (%ss)" % (pname, tmo),
                "ms": int((time.time() - t0) * 1000)}
    except FileNotFoundError:
        if _sandboxed:
            if _pp_restricted:
                return {"ok": False, "plugin": pname,
                        "err": "plugin sandbox unavailable; refusing unsandboxed fallback under restricted profile",
                        "ms": int((time.time() - t0) * 1000)}
            try:
                _rc, _out, _err = _plugin_run_killpg(cmd, cwd, env, json.dumps(a, ensure_ascii=False), tmo)
                _sandboxed = False
            except subprocess.TimeoutExpired:
                _plugin_log("timeout: %s (%ss, killpg, unsandboxed)" % (full, tmo), "warning")
                return {"ok": False, "plugin": pname, "timeout": True, "timeout_s": tmo,
                        "err": "plugin '%s' timeout (%ss)" % (pname, tmo),
                        "ms": int((time.time() - t0) * 1000)}
            except Exception as _e2:
                return {"ok": False, "plugin": pname, "err": "plugin '%s': %s" % (pname, str(_e2)[:160]),
                        "ms": int((time.time() - t0) * 1000)}
        else:
            return {"ok": False, "plugin": pname, "err": "plugin '%s': command not found (%s)" % (pname, cmd[0][:80]),
                    "ms": int((time.time() - t0) * 1000)}
    except Exception as e:
        return {"ok": False, "plugin": pname, "err": "plugin '%s' error: %s" % (pname, str(e)[:160]),
                "ms": int((time.time() - t0) * 1000)}
    out = (_out or "")[:_PLUGIN_MAX_OUT].strip()
    ms = int((time.time() - t0) * 1000)
    if _rc != 0 and not out:
        return {"ok": False, "plugin": pname, "rc": _rc,
                "err": "plugin '%s' izlaz %d: %s" % (pname, _rc, (_err or "")[:200]),
                "ms": ms}
    try:
        res = json.loads(out) if out else {}
    except Exception:
        return {"ok": False, "plugin": pname, "rc": _rc, "err": "plugin did not return JSON",
                "stdout_head": out[:200], "ms": ms}
    if isinstance(res, dict):
        r = dict(res)
        r.setdefault("ok", True)
    else:
        r = {"ok": True, "result": res}
    r["plugin"] = pname
    r["tool"] = spec.get("tool")
    r["side_effect"] = se
    r["ms"] = ms
    r["sandboxed"] = bool(_sandboxed)
    return r


