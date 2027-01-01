"""Extracted from gama_harness (_info_leak_block) into gama_core.security.info_leak_block; live harness context resolved at call time."""


def _info_leak_block(harness, cmd):
    h = harness
    _CUR_SID_V = h._CUR_SID_V
    _CUR_TOKEN_V = h._CUR_TOKEN_V
    _ENV_LEAK_RE = h._ENV_LEAK_RE
    _is_owner_token = h._is_owner_token
    _no_limit = h._no_limit
    _owner_active = h._owner_active
    _owner_token_ok = h._owner_token_ok
    _re = h._re
    _superadmin = h._superadmin
    _token_admin_ok = h._token_admin_ok
    fold = getattr(h, 'fold', None)
    os = h.os
    try:
        if _owner_active():
            return ""
        if _no_limit() or _superadmin(str(_CUR_SID_V.get() or "")):
            return ""  # SUPERADMIN_FULL_INFO_V1: superadmin token = full access like opencode
        if str(os.environ.get("GAMA_ALLOW_ENV", "0")).strip().lower() in ("1", "true", "on", "yes"):
            _env_ok = False
            try:
                _et = str(_CUR_TOKEN_V.get() or "")
                _env_ok = bool(_et and (_token_admin_ok(_et) or _is_owner_token(_et) or _owner_token_ok(_et)))
            except Exception:
                _env_ok = False
            if _env_ok:
                return ""
        c = fold(str(cmd or "")).lower() if "fold" in vars(harness) else str(cmd or "").lower()
        # ENV_DUMP_GUARD_V3: pokriva i quote/heredoc varijante (bash -lc 'printenv', python - <<PY os.environ).
        for tok in ("printenv", "/environ", "os.environ", "process.env", r"process\.env", "getenv(", "environb",
                    "compgen -v", "export -p", "declare -x", "declare -a x"):
            if tok in c:
                return "POLICY_INFO_LEAK: citanje environmenta/kljuceva/identiteta je blokirano (GAMA_ALLOW_ENV=1 samo za admin)"
        if _re.search(r"(^|[\s;|&\"'`(])env([\s;|&\"'`)]|$)", c):
            return "POLICY_INFO_LEAK: citanje environmenta/kljuceva/identiteta je blokirano (GAMA_ALLOW_ENV=1 samo za admin)"
        if _re.search(r"(^|[\s;|&\"'`(])set([\s;|&\"'`)]|$)", c):
            return "POLICY_INFO_LEAK: citanje environmenta/kljuceva/identiteta je blokirano (GAMA_ALLOW_ENV=1 samo za admin)"
        if _ENV_LEAK_RE.search(c):
            return "POLICY_INFO_LEAK: citanje environmenta/kljuceva/identiteta je blokirano (GAMA_ALLOW_ENV=1 samo za admin)"
    except Exception:
        pass
    return ""

