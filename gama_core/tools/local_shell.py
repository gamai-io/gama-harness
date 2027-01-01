"""Extracted from gama_harness (gama_local_shell); live harness context resolved at call time."""


def local_shell_raw(harness, cmd, timeout=600, cwd=None, bg=False):
    """LOCAL_SHELL_V1: actual execution on harness host (no fleet).
    SANDBOX_EXEC_V1: bwrap when available (GAMA_REQUIRE_SANDBOX=1 fails closed otherwise).
    NATIVE_TOOLS_2_V1: bg=True (or cmd ends with &) -> background process in registry."""
    h = harness
    _CUR_SID_V = h._CUR_SID_V
    _TEST_MASK_RE = h._TEST_MASK_RE
    _TOOL_CALL_ID_V = h._TOOL_CALL_ID_V
    _TOOL_DEADLINE_V = h._TOOL_DEADLINE_V
    _bench_net_block = h._bench_net_block
    _cwd_effective = h._cwd_effective
    _env_scrub = h._env_scrub
    _external_profile = h._external_profile
    _fastio_shell_cached = h._fastio_shell_cached
    _fastio_shell_store = h._fastio_shell_store
    _info_leak_block = h._info_leak_block
    _noninteractive_shell_env = h._noninteractive_shell_env
    _nt_spawn = h._nt_spawn
    _pgid_register = h._pgid_register
    _pgid_unregister = h._pgid_unregister
    _profile = h._profile
    _require_sandbox_enabled = h._require_sandbox_enabled
    _sandbox_cmd_list = h._sandbox_cmd_list
    _sandbox_required_block = h._sandbox_required_block
    _self_restart_block = h._self_restart_block
    _shell_env_scrub = h._shell_env_scrub
    _sid_last_dir_get = h._sid_last_dir_get
    _stash_note = h._stash_note
    _truncate_middle = h._truncate_middle
    _work_keep_note = h._work_keep_note
    emit_event = h.emit_event
    log = h.log
    os = h.os
    threading = h.threading
    time = h.time
    import subprocess as _sp
    _c0 = str(cmd or "").strip()
    _ilb0 = _info_leak_block(_c0)
    if _ilb0:
        log("INFO_LEAK_GUARD_V1: blokiran local_shell %s" % _c0[:120])
        return {"ok": False, "err": _ilb0, "blocked": "policy_info_leak", "node": "local"}
    _netb0 = _bench_net_block(_c0)  # BENCH_NO_NET_V1
    if _netb0:
        return _netb0
    _srb0 = _self_restart_block(_c0)  # SELF_RESTART_GUARD_V1 (fail-safe na izvrsnom sloju)
    if _srb0:
        log("SELF_RESTART_GUARD_V1: blokiran local_shell %s" % _c0[:120])
        return {"ok": False, "err": _srb0, "blocked": "self_restart", "node": "local"}
    _cwd_eff = str(cwd or "").strip() or _sid_last_dir_get() or _cwd_effective()

    if not os.path.isdir(_cwd_eff):
        _cwd_eff = _cwd_effective()
    try:  # STASH_GUARD_V1: record `git stash` also in the local_shell path (run/shell tools)
        _stash_note(_c0, _cwd_eff)
    except Exception:
        pass
    try:
        _work_keep_note(_c0, _cwd_eff)
    except Exception:
        pass
    if (bg or _c0.endswith("&")) and len(_c0) > 1:
        if _c0.endswith("&"):
            _c0 = _c0[:-1].strip()
        if not _c0:
            return {"ok": False, "err": "empty command", "node": "local"}
        try:
            _sbx_bg = _sandbox_cmd_list(_c0, _cwd_eff)
        except Exception:
            _sbx_bg = None
        if not _sbx_bg and _require_sandbox_enabled():
            return _sandbox_required_block(_c0, _cwd_eff)
        if _sbx_bg:
            _r = _nt_spawn(argv=_sbx_bg, cwd=_cwd_eff, env_clean=True)
        else:
            _r = _nt_spawn(argv=["/bin/sh", "-c", _c0], cwd=_cwd_eff, env_clean=True)
        _r["node"] = "local"
        _r["sandboxed"] = bool(_sbx_bg)
        return _r
    try:
        _sbx_l = _sandbox_cmd_list(_c0, _cwd_eff) if not bg else None
    except Exception:
        _sbx_l = None
    if _require_sandbox_enabled():
        if not _sbx_l:
            return _sandbox_required_block(_c0, _cwd_eff)
    else:
        # FASTIO_SHELL_CACHE_V1: read-only command + cache -> instant (no subprocess).
        _fc = _fastio_shell_cached(_c0, cwd=_cwd_eff)   # CWD_CACHE_V1: kes po (cmd, cwd)
        if _fc is not None:
            return {"ok": True, "rc": 0, "out": _env_scrub(_truncate_middle(_fc, 20000)), "node": "local",
                    "cached": True, "cwd": _cwd_eff,
                    "masked": bool(_TEST_MASK_RE.search(_c0))}
    _p = None
    _sid_pg = ""
    try:
        _sid_pg = str(_CUR_SID_V.get() or "")
    except Exception:
        _sid_pg = ""
    try:
        import signal as _sig
        _tmo_s = max(0.1, float(timeout if timeout is not None else 600))
        try:  # TOOL_DEADLINE_V1: outer hard wall deadline propagates into local shell
            _dl_t = _TOOL_DEADLINE_V.get()
            if _dl_t:
                _rem_t = float(_dl_t) - time.monotonic()
                if _rem_t <= 0:
                    return {"ok": False, "err": "timeout %ss" % timeout, "node": "local", "cwd": _cwd_eff,
                            "timeout": True, "killed_pgid": 0, "out": ""}
                _tmo_s = min(_tmo_s, max(0.05, _rem_t))
        except Exception:
            pass
        if _sbx_l:
            log("SANDBOX_EXEC_V1: bwrap cwd=%s cmd=%s" % (_cwd_eff, _c0[:80]))
            _p = _sp.Popen(_sbx_l, shell=False, stdin=_sp.DEVNULL, stdout=_sp.PIPE, stderr=_sp.PIPE, text=True,
                           encoding="utf-8", errors="replace", cwd=_cwd_eff, env=_shell_env_scrub(),
                           start_new_session=True)
        else:
            try:
                if _profile() != "full":
                    _sbxw = h.__dict__.setdefault("_SBX_FALLBACK_WARNED", set())
                    if "warn" not in _sbxw:
                        _sbxw.add("warn")
                        log("SANDBOX_FALLBACK_V1: bwrap unavailable; using shell=True for profile=%s" % _profile(), "warn")
            except Exception:
                pass
            try:
                if _external_profile():
                    # EXTERNAL_SHELL_ENV_SCRUB_V1: desktop/external unsandboxed shell (all OS)
                    # must not inherit API keys/tokens from the harness environment.
                    _env_stream = _shell_env_scrub()
                else:
                    _env_stream = _noninteractive_shell_env()
                _env_stream["PYTHONUNBUFFERED"] = "1"
            except Exception:
                _env_stream = None
            _p = _sp.Popen(str(cmd), shell=True, stdin=_sp.DEVNULL, stdout=_sp.PIPE, stderr=_sp.PIPE, text=True,
                           encoding="utf-8", errors="replace", cwd=_cwd_eff,
                           env=_env_stream, start_new_session=True)
        _cid_pg = ""
        try:
            _cid_pg = str(_TOOL_CALL_ID_V.get() or "")
        except Exception:
            _cid_pg = ""
        _pgid_register(_p.pid, _sid_pg)
        if _cid_pg:
            _pgid_register(_p.pid, "call:" + _cid_pg)
        # SHELL_STREAM_V1: read stdout/stderr live and emit tool_output SSE events while the process runs
        _out_chunks, _err_chunks = [], []
        _n_ev = [0]
        _cap_chunks = [0]
        _ev_sid = _sid_pg

        def _pipe_reader(_pipe, _buf, _kind):
            try:
                for _line in iter(_pipe.readline, ""):
                    if _line == "":
                        break
                    if _cap_chunks[0] < int(os.environ.get("GAMA_SHELL_CAPTURE_CHARS", "2000000") or 2000000):
                        _buf.append(_line)
                        _cap_chunks[0] += len(_line)
                    if _ev_sid and _n_ev[0] < 200:
                        _n_ev[0] += 1
                        try:
                            emit_event({"type": "tool_output", "tool": "run", "stream": _kind,
                                        "text": str(_line)[:600], "sid": _ev_sid})
                        except Exception:
                            pass
            except Exception:
                pass
            finally:
                try:
                    _pipe.close()
                except Exception:
                    pass

        _th_o = threading.Thread(target=_pipe_reader, args=(_p.stdout, _out_chunks, "stdout"), daemon=True)
        _th_e = threading.Thread(target=_pipe_reader, args=(_p.stderr, _err_chunks, "stderr"), daemon=True)
        _th_o.start(); _th_e.start()
        try:
            _p.wait(timeout=_tmo_s)
            _timed_out = False
        except _sp.TimeoutExpired:
            _timed_out = True
            # PROC_GROUP_KILL_V1: hard kill the whole process group (children too), not just /bin/sh.
            try:
                os.killpg(_p.pid, _sig.SIGTERM)
            except Exception:
                try:
                    _p.terminate()
                except Exception:
                    pass
            try:
                _p.wait(timeout=0.25)
            except Exception:
                try:
                    os.killpg(_p.pid, _sig.SIGKILL)
                except Exception:
                    try:
                        _p.kill()
                    except Exception:
                        pass
                try:
                    _p.wait(timeout=0.5)
                except Exception:
                    pass
                # Never leave a surviving group behind even if the leader already exited.
                try:
                    os.killpg(_p.pid, _sig.SIGKILL)
                except Exception:
                    pass
        _j_wait = 0.25 if _timed_out else 1.0
        _th_o.join(timeout=_j_wait); _th_e.join(timeout=_j_wait)
        _out_p = "".join(_out_chunks)
        _err_p = "".join(_err_chunks)
        try:
            _pgid_unregister(_p.pid, _sid_pg)
            if _cid_pg:
                _pgid_unregister(_p.pid, "call:" + _cid_pg)
        except Exception:
            pass
        if _timed_out:
            log("PROC_GROUP_KILL_V1: timeout %ss pgid=%s sid=%s" % (_tmo_s, _p.pid, _sid_pg[:30]), "warn")
            return {"ok": False, "err": "timeout %ss" % timeout, "node": "local", "cwd": _cwd_eff,
                    "timeout": True, "killed_pgid": _p.pid,
                    "out": _env_scrub(_truncate_middle((_out_p or "") + (("\n" + _err_p) if _err_p else ""), 4000))}
        _fastio_shell_store(_c0, (_out_p or ""), cwd=_cwd_eff)
        # TRUNC_BEFORE_SCRUB_V1 (2026-11-30): scrub on 10MB output took 10s+ and crashed the service.
        _raw_full = (_out_p or "") + (("\n" + _err_p) if _err_p else "")
        _raw_out = _truncate_middle(_raw_full, 20000)
        return {"ok": _p.returncode == 0, "rc": _p.returncode,
                "out": _env_scrub(_raw_out),
                "node": "local", "cwd": _cwd_eff,
                "sandboxed": bool(_sbx_l),
                "masked": bool(_TEST_MASK_RE.search(_c0))}
    except _sp.TimeoutExpired:
        return {"ok": False, "err": "timeout %ss" % timeout, "node": "local", "cwd": _cwd_eff}
    except Exception as _e:
        return {"ok": False, "err": str(_e)[:200], "node": "local", "cwd": _cwd_eff}


