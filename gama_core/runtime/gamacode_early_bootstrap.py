"""Extracted from gama_harness (_gamacode_early_bootstrap) into gama_core.runtime.gamacode_early_bootstrap; live harness context resolved at call time."""


def _gamacode_early_bootstrap(harness):
    """Frozen/packaged app bootstrap: resolve the app dir, create config.env on first run,
    and load config.env into the environment (without overriding existing variables)."""
    h = harness
    os = h.os
    sys = h.sys
    __file__ = h.__file__
    try:
        if getattr(sys, "frozen", False):
            base = os.path.dirname(os.path.abspath(sys.executable))
        else:
            base = os.path.dirname(os.path.abspath(__file__))
    except Exception:
        base = os.getcwd()
    try:
        envf = os.environ.get("GAMACODE_ENV") or os.path.join(base, "config.env")
        if (not os.path.exists(envf)) and os.path.exists(os.path.join(base, ".env")):
            envf = os.path.join(base, ".env")
        if not os.path.exists(envf) and getattr(sys, "frozen", False):
            try:
                import secrets as _sec
                _tok = _sec.token_urlsafe(32)
                _lines = [
                    "# GAMACODE / GAMA Harness configuration (keep private)",
                    "HARNESS_PORT=7125",
                    "GAMA_HARNESS_PORT=7125",
                    "GAMA_HOST=127.0.0.1",
                    "GAMA_PROFILE=external",
                    "GAMA_HARNESS_TOKEN=" + _tok,
                    "GAMA_REQUIRE_TOKEN_LOOPBACK=1",
                    "GAMA_AUTH_TOKENS=1",
                    "GAMA_SESS_ISOLATION=1",
                    "GAMA_APPROVALS_FLOW=1",
                    "GAMA_REDACT_OUT=1",
                    "GAMA_FASTPATH=0",
                    "HARNESS_LLM_BASE=https://api.openai.com/v1",
                    "HARNESS_LLM_KEY=replace-with-your-api-key",
                    "HARNESS_MODEL=gpt-4o-mini",
                    "GAMA_EXTRA_MCP=",
                ]
                with open(envf, "w", encoding="utf-8") as _f:
                    _f.write("\n".join(_lines) + "\n")
                try:
                    os.chmod(envf, 0o600)
                except Exception:
                    pass
            except Exception:
                pass
        if os.path.exists(envf):
            try:
                os.environ.setdefault("GAMA_HARNESS_ENVFILE", envf)
                with open(envf, "r", encoding="utf-8-sig", errors="replace") as _f:
                    for _ln in _f:
                        _ln = _ln.strip()
                        if not _ln or _ln.startswith("#") or "=" not in _ln:
                            continue
                        _k, _v = _ln.split("=", 1)
                        _k = _k.strip()
                        _v = _v.strip().strip('"').strip("'")
                        if _k and _k not in os.environ:
                            os.environ[_k] = _v
            except Exception:
                pass
    except Exception:
        pass
    try:
        if getattr(sys, "frozen", False) and base and base not in sys.path:
            sys.path.insert(0, base)
    except Exception:
        pass
    return base

