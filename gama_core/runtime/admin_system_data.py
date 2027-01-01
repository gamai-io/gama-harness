"""Extracted from gama_harness (_admin_system_data) into gama_core.runtime.admin_system_data; live harness context resolved at call time."""


def _admin_system_data(harness):
    """ADMIN_SYSTEM_V1: version/build/git + providers (no keys) + service for the UI System panel."""
    h = harness
    CONFIG = h.CONFIG
    DEAD_UNTIL = h.DEAD_UNTIL
    PROVIDERS = h.PROVIDERS
    _provider_list = h._provider_list
    _version = h._version
    os = h.os
    time = h.time
    try:
        import hashlib as _hl, subprocess as _sp, platform as _pl
        from urllib.parse import urlparse as _up
        base = "workspace"
        sha = ""
        try:
            with open(os.path.join(base, "gama_harness.py"), "rb") as _f:
                sha = _hl.sha256(_f.read()).hexdigest()[:16]
        except Exception:
            sha = ""
        def _git(args, tmo=10):
            try:
                r = _sp.run(["git"] + args, cwd=base, capture_output=True, text=True, timeout=tmo)
                return (r.stdout or "").strip() if r.returncode == 0 else ""
            except Exception:
                return ""
        head = _git(["rev-parse", "--short", "HEAD"])
        branch = _git(["rev-parse", "--abbrev-ref", "HEAD"])
        dirty = len([x for x in _git(["status", "--porcelain"]).splitlines() if x.strip()])
        behind = _git(["rev-list", "--count", "HEAD..local/master"])
        ahead = _git(["rev-list", "--count", "local/master..HEAD"])
        svc = ""
        try:
            svc = _sp.run(["systemctl", "is-active", "gama-harness"], capture_output=True, text=True, timeout=5).stdout.strip()
        except Exception:
            svc = ""
        provs = []
        try:
            for _p in (PROVIDERS or _provider_list("llm") or []):
                if not isinstance(_p, dict):
                    continue
                _base = str(_p.get("base") or "")
                try:
                    _host = _up(_base).netloc if _base else ""
                except Exception:
                    _host = _base[:60]
                _key = str(_p.get("key") or "")
                if _key.startswith("{env:") and _key.endswith("}"):
                    _kc = bool(os.environ.get(_key[5:-1]))
                elif _key.startswith("{file:") and _key.endswith("}"):
                    _kc = os.path.isfile(_key[6:-1])
                else:
                    _kc = bool(_key) and "placeholder" not in _key.lower()
                provs.append({"name": str(_p.get("name") or _p.get("model") or "?"),
                              "model": str(_p.get("model") or ""),
                              "tier": str(_p.get("tier") or ""),
                              "base": _host[:90],
                              "key_configured": _kc,
                              "enabled": not bool(_p.get("disabled")),
                              "dead": bool(DEAD_UNTIL.get(str(_p.get("name") or _p.get("model")), 0) > time.time())})
        except Exception:
            provs = []
        up_s = None
        try:
            _b0 = vars(harness).get("_BOOT_TS")
            if _b0:
                up_s = int(time.time() - _b0)
        except Exception:
            up_s = None
        return {"ok": True, "version": _version(), "build_sha": sha, "git_head": head,
                "branch": branch, "git_dirty": dirty, "behind_local": behind, "ahead_local": ahead,
                "service": svc, "pid": os.getpid(), "uptime_s": up_s,
                "python": _pl.python_version(), "model": str(CONFIG.get("model") or ""),
                "providers": provs, "providers_count": len(provs),
                "update_hint": "git pull --ff-only local master u workspace pa restart"}
    except Exception as _e:
        return {"ok": False, "err": str(_e)[:200]}

