"""Extracted from gama_harness (gama_plugin_bwrap_cmd); live harness context resolved at call time."""


def plugin_bwrap_cmd(harness, cmd, cwd, pdir, net=False, fs_roots=None, extra_env=None):
    """PLUGIN_SANDBOX_V2: ro root + rw plugin dir + rw /tmp + manifest net/fs_roots.

    Returns None if bwrap is unavailable -> caller falls back to old behavior.
    """
    h = harness
    os = h.os
    shutil = h.shutil
    import glob as _glob
    _bwrap = shutil.which("bwrap") or ("/usr/bin/bwrap" if os.path.exists("/usr/bin/bwrap") else "")
    if not _bwrap:
        return None
    _a = [_bwrap, "--die-with-parent", "--unshare-all", "--dev", "/dev", "--proc", "/proc",
          "--ro-bind", "/proc/sys", "/proc/sys",
          "--ro-bind", "/", "/", "--bind", "/tmp", "/tmp", "--tmpfs", "/run"]
    if net:
        _a += ["--share-net"]
    # rw: plugin dir (evidence/runs/db) i cwd
    for _rw in (str(pdir), str(cwd)):
        if _rw and os.path.exists(_rw):
            _a += ["--bind", _rw, _rw]
    for _r in (fs_roots or []):
        try:
            _r = str(_r)
            if not _r or not os.path.exists(_r):
                continue
            if os.path.abspath(_r).startswith(os.path.abspath(str(pdir))) or os.path.abspath(_r).startswith("/tmp"):
                continue
            if _r == "/etc" or _r.startswith("/etc/"):
                continue  # ne otkrivaj tajne iz /etc
            _a += ["--ro-bind", _r, _r]
        except Exception:
            continue
    for _sec in ("/etc/gama-harness.env", "/etc/gama-hc-token.env"):
        if os.path.exists(_sec):
            _a += ["--ro-bind", "/dev/null", _sec]
    for _sec in _glob.glob("/etc/gama-hc-token*") + _glob.glob("/etc/gama-*.env"):
        if os.path.exists(_sec) and _sec not in ("/etc/gama-harness.env",):
            _a += ["--ro-bind", "/dev/null", _sec]
    for _d in ("~/.ssh", "workspace/.aws", "workspace/.config/gcloud", "workspace/.gnupg"):
        if os.path.isdir(_d):
            _a += ["--tmpfs", _d]
    _cwd = str(cwd or "/tmp")
    _a += ["--chdir", _cwd, "--clearenv"]
    _ev = dict(extra_env or {})
    if "PATH" not in _ev:
        _ev["PATH"] = os.environ.get("PATH") or "/usr/local/bin:/usr/bin:/bin"
    if "LANG" not in _ev:
        _ev["LANG"] = os.environ.get("LANG") or "C.UTF-8"
    if "HOME" not in _ev:
        _ev["HOME"] = "/tmp"
    for _k, _v in _ev.items():
        if _v is not None:
            _a += ["--setenv", str(_k), str(_v)]
    _a += ["--"]
    return _a + list(cmd)


