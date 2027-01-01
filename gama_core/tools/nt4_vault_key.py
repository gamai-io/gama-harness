"""Extracted from gama_harness (_nt4_vault_key) into gama_core.tools.nt4_vault_key; live harness context resolved at call time."""


def _nt4_vault_key(harness):
    """GAMA_VAULT_KEY from env or /etc/gama-harness.env; if missing, generate and write (600)."""
    h = harness
    _NT4_ENVFILE = h._NT4_ENVFILE
    _NT4_LCK = h._NT4_LCK
    _env_file_set = h._env_file_set
    os = h.os
    _k = str(os.environ.get("GAMA_VAULT_KEY") or "").strip()
    if _k:
        return _k
    with _NT4_LCK["key"]:
        _k = str(os.environ.get("GAMA_VAULT_KEY") or "").strip()
        if _k:
            return _k
        try:
            if os.path.exists(_NT4_ENVFILE):
                for _ln in open(_NT4_ENVFILE, encoding="utf-8").read().splitlines():
                    if _ln.strip().startswith("GAMA_VAULT_KEY="):
                        _k = _ln.split("=", 1)[1].strip().strip('"').strip("'")
                        break
        except Exception:
            _k = ""
        if _k:
            os.environ["GAMA_VAULT_KEY"] = _k
            return _k
        try:
            from cryptography.fernet import Fernet
            _k = Fernet.generate_key().decode("ascii")
            if os.geteuid() != 0:
                _env_file_set("GAMA_VAULT_KEY", _k)
            else:
                _pre = ""
                if os.path.exists(_NT4_ENVFILE):
                    _pre = open(_NT4_ENVFILE, encoding="utf-8").read()
                with open(_NT4_ENVFILE, "a", encoding="utf-8") as _f:
                    if _pre and not _pre.endswith("\n"):
                        _f.write("\n")
                    _f.write("GAMA_VAULT_KEY=%s\n" % _k)
                try:
                    os.chmod(_NT4_ENVFILE, 0o600)
                except Exception:
                    pass
        except Exception:
            return ""
        os.environ["GAMA_VAULT_KEY"] = _k
        return _k

