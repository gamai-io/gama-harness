"""Extracted from gama_harness (gama_sandbox_tools); live harness context resolved at call time."""


def sandbox_wrap_cmd(harness, cmd, cwd=None):
    """SANDBOX_V1: bwrap (workspace/readonly/net) for shell commands; bypass for network/installs."""
    h = harness
    _CUR_SID_V = h._CUR_SID_V
    _SANDBOX_BYPASS = h._SANDBOX_BYPASS
    _SBX_ORIG = h._SBX_ORIG
    _bench_net_forced = h._bench_net_forced
    _cwd_effective = h._cwd_effective
    _fix_timeout_cd = h._fix_timeout_cd
    _no_limit = h._no_limit
    _re = h._re
    _sandbox_mode = h._sandbox_mode
    _sandbox_wrap_mask_args = h._sandbox_wrap_mask_args
    _superadmin = h._superadmin
    log = h.log
    os = h.os
    time = h.time
    try:  # SUPERADMIN_NO_BWRAP_V1 (20.12.2026): superadmin/all-access = like opencode, without bwrap layer
        if _no_limit() or _superadmin(str(_CUR_SID_V.get() or "")):
            return cmd
    except Exception:
        pass
    try:
        _cf = _fix_timeout_cd(cmd)
        if _cf != cmd:
            log("SHELL_TIMEOUT_CD_FIX_V1: timeout cd -> cd && timeout")
            cmd = _cf
    except Exception:
        pass
    try:  # SANDBOX_ORIG_V1: zapamti ORIGINALNU komandu za CHANGES (bwrap omot krije ciljeve)
        _SBX_ORIG.cmd = str(cmd or "")
        _SBX_ORIG.ts = time.time()
    except Exception:
        pass
    try:
        _m = _sandbox_mode()
        if _m in ("0", "off", "false", "no", ""):
            return cmd
        _c = str(cmd or "")
        # SECRET_CMD_GUARD_V1 (2026-11-28): shell ne smije citati tajne ni njihov hash.
        try:
            if _re.search(r"(?i)(/tmp/opencode|ok_token|workspace/\.kaggle|/etc/gama-harness\.env|"
                          r"workspace/\.ssh|providers\.json|harness\.json)", _c) and \
                    _re.search(r"(?i)(cat|less|more|head|tail|grep|sha256sum|md5sum|strings|base64|xxd|od|cp|scp|awk|sed)", _c):
                log("SECRET_CMD_GUARD_V1: odbijena komanda nad tajnom", "warn")
                return "echo 'BLOCKED: pristup tajnama nije dozvoljen' >&2; exit 3"
        except Exception:
            pass
        # SHELL_GREP_GUARD_V1 (2026-11-27): agent ran
        # `grep -rln "def saberi" /tmp ~ /home` -> >90 s, timeout, then the same again.
        # Rekurzivni grep po kucnim~ stablima se ogranicava (iskljuceni teski folderi + 15 s).
        try:
            if _re.search(r"\bgrep\b", _c) and _re.search(r"\s-[A-Za-z]*[rR]", _c) \
               and not _re.search(r"--exclude-dir|--include", _c):
                # SHELL_GREP_GUARD_SAFE_V1: ubaci exclude flagove u grep segment (ne na kraj
                _mg = _re.search(r"(?<![\w-])grep\b[^|;&\n>]*", _c)
                if _mg:
                    _seg = _mg.group(0).rstrip()
                    _ins = _seg + " --exclude-dir=node_modules --exclude-dir=.git --exclude-dir=_bak_archive" \
                                 " --exclude-dir=.venv --exclude-dir=venv --exclude-dir=__pycache__ "
                    _c = _c[:_mg.start()] + _ins + _c[_mg.end():].lstrip()
                    if not _re.search(r"(?:^|&&|;|\|)\s*timeout\b", _c):
                        _c = "timeout 15 " + _c
                    log("SHELL_GREP_GUARD_V1: ogranicen rekurzivni grep (15s + exclude)")
        except Exception:
            pass
        try:  # GREP_CD_FIX_V2: `timeout 15 cd repo && grep` -> `cd repo && timeout 15 grep`
            _cfg = _fix_timeout_cd(_c)
            if _cfg != _c:
                _c = _cfg
        except Exception:
            pass
        _bench_no_net = _bench_net_forced()
        if _bench_no_net:
            _m = "workspace"  # BENCH_NO_NET_FORCED_V1: uvijek --unshare-net u mjerenju
        try:
            if (not _bench_no_net) and _m in ("net",) and _re.search(r"(?i)(python3?\s+-m\s+(pytest|unittest)|\bpytest\b|\bgo\s+test\b|\bcargo\s+test\b|\bnpm\s+(run\s+)?test\b|\bjest\b|\bnode\s+--test\b)", _c):
                return cmd
        except Exception:
            pass
        if not _c or _SANDBOX_BYPASS.search(_c):
            return cmd if _c == str(cmd or "") else _c
        _cf2 = _fix_timeout_cd(_c) if _bench_no_net else _c  # GREP_CD_FIX_V2
        if _cf2 != _c:
            _c = _cf2
        # requests) gets the "net" level — without this it failed in the sandbox with "no network".
        try:
            _NET_TOK = r"(?i)(https?://|urllib|requests\.|httpx|aiohttp|socket\.|getaddrinfo|ftplib|smtplib|websocket|curl\s|wget\s|pip\s+install|huggingface|api\.|\.com/|\.ba/|\.org/)"
            if _bench_no_net:
                raise RuntimeError("bench_no_net")
            if _re.search(_NET_TOK, _c):
                _m = "net"
            else:
                for _sp in _re.findall(r"[^\s'\";|&<>]+\.(?:py|sh|js|ts|rb|pl|php)", _c)[:4]:
                    _fp = _sp if os.path.isabs(_sp) else os.path.join(os.path.abspath(cwd or os.getcwd()), _sp)
                    try:
                        if os.path.isfile(_fp) and os.path.getsize(_fp) < 4_000_000:
                            with open(_fp, "r", encoding="utf-8", errors="ignore") as _sf:
                                if _re.search(_NET_TOK, _sf.read(400_000)):
                                    _m = "net"
                                    log("SANDBOX_NET_SCRIPT_V1: %s koristi mrezu -> net" % os.path.basename(_fp))
                                    break
                    except Exception:
                        continue
        except Exception:
            pass
        _b = __import__("shutil").which("bwrap")
        if not _b:
            return cmd
        _cwd = os.path.abspath(cwd or _cwd_effective())
        _a = ["bwrap", "--ro-bind", "/", "/", "--dev", "/dev", "--proc", "/proc",
              "--bind", "/tmp", "/tmp", "--bind", "/var/tmp", "/var/tmp"]
        _a += _sandbox_wrap_mask_args()
        if _m != "readonly":
            _a += ["--bind", _cwd, _cwd]
        if _m != "net":
            _a += ["--unshare-net"]
        _a += ["--setenv", "HOME", str(os.environ.get("HOME") or "~")]
        _a += ["--chdir", _cwd, "--", "/bin/bash", "-c", _c]
        import shlex as _sh
        _wrapped = " ".join(_sh.quote(x) for x in _a)
        try:
            log("SANDBOX_V1: %s (%s)" % (_m, _c[:80]))
        except Exception:
            pass
        return _wrapped
    except Exception:
        return cmd


def sandbox_shell(harness, args):
    h = harness
    _SANDBOX_ETC_ALLOW = h._SANDBOX_ETC_ALLOW
    _SANDBOX_HIDE_TREES = h._SANDBOX_HIDE_TREES
    _SANDBOX_MASK_DIRS = h._SANDBOX_MASK_DIRS
    _SANDBOX_MASK_FILES = h._SANDBOX_MASK_FILES
    _SANDBOX_MASK_GLOBS = h._SANDBOX_MASK_GLOBS
    _add_noninteractive_defaults = h._add_noninteractive_defaults
    _env_scrub = h._env_scrub
    _info_leak_block = h._info_leak_block
    _sandbox_cwd_mode = h._sandbox_cwd_mode
    _truncate_middle = h._truncate_middle
    json = h.json
    log = h.log
    os = h.os
    shutil = h.shutil
    subprocess = h.subprocess
    time = h.time
    args = args or {}
    cmd = str(args.get("cmd") or "").strip()
    if not cmd:
        return {"ok": False, "err": "cmd je obavezan"}
    _ilb_s = _info_leak_block(cmd)
    if _ilb_s:
        log("INFO_LEAK_GUARD_V1: blokiran sandbox_shell %s" % cmd[:120])
        return {"ok": False, "err": _ilb_s, "blocked": "policy_info_leak", "engine": "sandbox"}
    try:
        timeout = max(1, min(300, int(args.get("timeout") or 60)))
    except Exception:
        timeout = 60
    net = bool(args.get("net"))
    cwd, _cwd_meta = _sandbox_cwd_mode(args.get("cwd") or "/tmp")
    if not cwd:
        return {"ok": False, "err": _cwd_meta}
    _cwd_rw = bool(_cwd_meta) if not isinstance(_cwd_meta, str) else False
    env = {"PATH": "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin",
           "HOME": "/tmp", "LANG": "C.UTF-8", "LC_ALL": "C.UTF-8"}
    _add_noninteractive_defaults(env)  # NONINTERACTIVE_SHELL_ENV_V1 (sandbox is always non-PTY)
    bwrap = shutil.which("bwrap")
    srt = shutil.which("srt")
    _srt_tmp = None
    if bwrap:
        # SANDBOX_CONFINE_V2 (2026-10-23, N-01): own user namespace without caps (uid/gid
        # eksplicitni cwd (RW). Time kredencijali pod workspace/home nisu vidljivi untrusted kodu.
        argv = [bwrap, "--ro-bind", "/", "/", "--dev", "/dev", "--proc", "/proc",
                "--die-with-parent", "--new-session", "--unshare-user",
                "--uid", "65534", "--gid", "65534",
                "--unshare-ipc", "--unshare-uts", "--unshare-pid",
                "--tmpfs", "/run"]
        argv += ["--ro-bind", "/proc/sys", "/proc/sys"]
        for _mf in _SANDBOX_MASK_FILES:
            try:
                if os.path.exists(_mf) and not os.path.isdir(_mf):
                    argv += ["--ro-bind", "/dev/null", _mf]
            except Exception:
                pass
        for _md in _SANDBOX_MASK_DIRS:
            try:
                if os.path.isdir(_md):
                    argv += ["--tmpfs", _md]
            except Exception:
                pass
        try:
            import glob as _sbx_glob
            for _mp in _SANDBOX_MASK_GLOBS:
                for _mf in _sbx_glob.glob(_mp):
                    try:
                        if os.path.isdir(_mf):
                            argv += ["--tmpfs", _mf]
                        elif os.path.isfile(_mf):
                            argv += ["--ro-bind", "/dev/null", _mf]
                    except Exception:
                        pass
        except Exception:
            pass
        # .claude/.codex/.config/opencode, .bash_history, .ssh/.aws/.gnupg/.kube/.docker).
        for _ht in _SANDBOX_HIDE_TREES:
            argv += ["--tmpfs", _ht]
        # SANDBOX_CWD_V1: /tmp ostaje sandbox-lokalni tmpfs; workspace se binduje RW.
        argv += ["--tmpfs", "/tmp"]
        if cwd != "/tmp":
            # D3_COMPUTE_RO_V1: allowlisted workspace = RW; other /tmp dirs = RO compute.
            argv += (["--bind", cwd, cwd] if _cwd_rw else ["--ro-bind", cwd, cwd])
        argv += ["--tmpfs", "/etc"]
        for _ef in _SANDBOX_ETC_ALLOW:
            try:
                if os.path.exists(_ef):
                    argv += ["--ro-bind", _ef, _ef]
            except Exception:
                pass
        if not net:
            argv += ["--unshare-net"]
        argv += ["--chdir", cwd, "--clearenv"]
        for _ek, _ev in env.items():  # NONINTERACTIVE_SHELL_ENV_V1: prenesi i defaulte u bwrap env
            argv += ["--setenv", str(_ek), str(_ev)]
        argv += ["--", "/bin/bash", "-lc", cmd]
        engine = "bwrap"
    elif srt:
        # N-02 (2026-10-23): srt fallback must carry the same masks and must not silently lose
        # net semantiku. srt ne dopusta wildcard "allow all", pa net=true odbijamo (fail-closed).
        if net:
            return {"ok": False, "engine": "srt", "net": True,
                    "err": "sandbox_shell: srt fallback does not support net=true; rejected (use bwrap)"}
        _deny = ["~", "/home", "/etc/gama-harness.env", "/etc/gama-hc-token.env"]
        _deny += [p for p in _SANDBOX_MASK_FILES]
        _deny += [p for p in _SANDBOX_MASK_DIRS]
        _deny += [p for p in _SANDBOX_MASK_GLOBS]
        _allow_write = ["/tmp"]
        if cwd != "/tmp" and _cwd_rw:
            _allow_write.append(cwd)
        _cfg = {"network": {"allowedDomains": [], "deniedDomains": ["*"]},
                "filesystem": {"denyRead": _deny, "allowRead": [],
                               "allowWrite": _allow_write,
                               "denyWrite": [".env", ".git/hooks", ".git/config"]}}
        try:
            import tempfile as _sbx_tempfile
            _fd, _srt_tmp = _sbx_tempfile.mkstemp(prefix="gama_srt_", suffix=".json", dir="/tmp")
            with os.fdopen(_fd, "w", encoding="utf-8") as _f:
                json.dump(_cfg, _f)
            os.chmod(_srt_tmp, 0o600)
        except Exception as e:
            return {"ok": False, "engine": "srt", "net": net,
                    "err": "sandbox_shell srt config: %s" % str(e)[:160]}
        argv = [srt, "-s", _srt_tmp, "-c", cmd]
        engine = "srt"
    else:
        return {"ok": False, "blocked": "sandbox_required",
                "err": "neither bwrap nor srt available — sandbox_shell unavailable"}
    t0 = time.time()
    try:
        r = subprocess.run(argv, capture_output=True, text=True, timeout=timeout, cwd=cwd, env=env)
        return {"ok": r.returncode == 0, "rc": r.returncode,
                "out": _env_scrub(_truncate_middle(r.stdout or "", 8000)),
                "err": _env_scrub(_truncate_middle(r.stderr or "", 4000)),
                "ms": int((time.time() - t0) * 1000), "engine": engine, "net": net, "cwd": cwd}
    except subprocess.TimeoutExpired:
        return {"ok": False, "err": "timeout after %ss" % timeout, "timeout": timeout,
                "ms": int((time.time() - t0) * 1000), "engine": engine, "net": net}
    except Exception as e:
        return {"ok": False, "err": "sandbox_shell: %s" % str(e)[:200], "engine": engine}
    finally:
        if _srt_tmp:
            try:
                os.unlink(_srt_tmp)
            except Exception:
                pass


