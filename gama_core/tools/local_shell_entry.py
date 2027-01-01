"""Extracted from gama_harness (_local_shell) into gama_core.tools.local_shell_entry; live harness context resolved at call time."""


def _local_shell(harness, cmd, timeout=600, cwd=None, bg=False):
    """CHANGES_SHELL_V1 choke point (2026-12-01): EVERY shell goes through the snapshot.

    Previously the snapshot was tied to a branch in exec_tool that was not always active
    (four layers of exec_tool) -> `sed -i` from the agent did not enter CHANGES.
    """
    h = harness
    _SBX_ORIG = h._SBX_ORIG
    _ct_shell_begin = h._ct_shell_begin
    _ct_shell_finish = h._ct_shell_finish
    _ct_shell_targets = h._ct_shell_targets
    _cwd_effective = h._cwd_effective
    _local_shell_raw = h._local_shell_raw
    _sid_last_dir_get = h._sid_last_dir_get
    log = h.log
    os = h.os
    threading = h.threading
    time = h.time
    _ch = None
    _cmdch = cmd
    try:  # SHELL_CWD_EFFECTIVE_V1: snapshot must look at the SAME folder as execution
        if not cwd:
            cwd = _sid_last_dir_get() or _cwd_effective()
    except Exception:
        pass
    try:
        _orig = getattr(_SBX_ORIG, "cmd", None)
        _ots = float(getattr(_SBX_ORIG, "ts", 0) or 0)
        if _orig and (time.time() - _ots) < 5.0:
            _cmdch = _orig
        _SBX_ORIG.cmd = None
        _SBX_ORIG.ts = 0.0
    except Exception:
        pass
    try:
        if bg:
            _chbg = _ct_shell_begin(_cmdch, cwd)
            _rbg = _local_shell_raw(cmd, timeout=timeout, cwd=cwd, bg=bg)
            if not _chbg:
                try:
                    if _ct_shell_targets(_cmdch, cwd) and isinstance(_rbg, dict):
                        _rbg["rewind_untracked"] = True
                except Exception:
                    pass
                return _rbg
            try:
                _bgpid = int((_rbg or {}).get("pid") or 0)
            except Exception:
                _bgpid = 0
            if _bgpid <= 0:
                _ct_shell_finish(_chbg, _rbg)
                return _rbg

            def _watch_bg(_pid=_bgpid, _ch=_chbg):
                _t0w = time.time()
                while time.time() - _t0w < 1800:
                    if not os.path.isdir("/proc/%d" % _pid):
                        break
                    time.sleep(1.0)
                try:
                    _ct_shell_finish(_ch, {"ok": True})
                    log("BG_SHELL_TRACK_V1: change zatvoren za pid=%s" % _pid)
                except Exception:
                    pass
            try:
                _t = threading.Thread(target=_watch_bg, daemon=True, name="bg-changes")
                _t.start()
                if isinstance(_rbg, dict):
                    _rbg["rewind_tracked"] = "when_done"
            except Exception:
                _ct_shell_finish(_chbg, _rbg)
            return _rbg
        _ch = _ct_shell_begin(_cmdch, cwd)
        _r = _local_shell_raw(cmd, timeout=timeout, cwd=cwd, bg=bg)
        _ct_shell_finish(_ch, _r)
        return _r
    except Exception:
        try:
            _ct_shell_finish(_ch, {"ok": False})
        except Exception:
            pass
        raise

