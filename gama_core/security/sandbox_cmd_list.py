"""Extracted from gama_harness (gama_sandbox_cmd_list); live harness context resolved at call time."""


def sandbox_cmd_list(harness, cmd, cwd):
    """SANDBOX_EXEC_V1: bwrap workspace-write sandbox for non-owner shell execution."""
    h = harness
    _CUR_SID_V = h._CUR_SID_V
    _GAMA_OUT_DIR = h._GAMA_OUT_DIR
    _GAMA_REPOS_DIR = h._GAMA_REPOS_DIR
    _mem_scope = h._mem_scope
    _no_limit = h._no_limit
    _sandbox_wrap_mask_args = h._sandbox_wrap_mask_args
    _superadmin = h._superadmin
    try:
        import os as _osb
        _mode = str(_osb.environ.get("GAMA_SANDBOX_EXEC", "auto") or "auto").strip().lower()
        _strict = _mode in ("strict", "all")
        if not _strict:
            if _no_limit() or _superadmin(str(_CUR_SID_V.get() or "")):
                return None  # SUPERADMIN_FULL_SHELL_V2: superadmin = unsandboxed like opencode
        import shutil as _shsb
        if _mode in ("0", "false", "off", "no", "never"):
            return None
        if _mode == "auto":
            try:
                _own_s, _, _ = _mem_scope()
            except Exception:
                _own_s = True
            if _own_s:
                return None  # owner/admin/internal: unsandboxed by default
        if not _strict and _osb.environ.get("GAMA_SANDBOX_BYPASS", "0").strip().lower() in ("1", "true", "on", "yes"):
            return None
        _bw = _shsb.which("bwrap")
        if not _bw:
            return None
        if not cwd or not _osb.path.isdir(str(cwd)):
            return None
        _args = [_bw, "--ro-bind", "/", "/", "--dev", "/dev", "--proc", "/proc", "--die-with-parent"]
        _args += _sandbox_wrap_mask_args()
        _binds = []
        _cwdr = _osb.path.realpath(str(cwd))

        def _sbx_writable(_p):
            try:
                _rp = _osb.path.realpath(str(_p))
            except Exception:
                return False
            if _rp.startswith("/tmp/"):
                return True
            return any(_rp == r or _rp.startswith(r.rstrip("/") + "/") for r in (_GAMA_OUT_DIR, _GAMA_REPOS_DIR))

        for _p in (str(cwd) if _sbx_writable(_cwdr) else "", "/tmp", "/tmp", _GAMA_OUT_DIR):
            try:
                if _p and _osb.path.isdir(_p) and _p not in _binds:
                    _binds.append(_p)
                    _args += ["--bind", _p, _p]
            except Exception:
                pass
        _net = str(_osb.environ.get("GAMA_SANDBOX_NET", "0") or "0").strip().lower()
        if _net not in ("1", "true", "on", "yes"):
            _args += ["--unshare-net"]
        _args += ["--chdir", str(cwd), "/bin/bash", "-lc", str(cmd)]
        return _args
    except Exception:
        return None


