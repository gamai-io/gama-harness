"""Extracted from gama_harness (try_fast_secret_path) into gama_core.fastpath.try_fast_secret_path; live harness context resolved at call time."""


def try_fast_secret_path(harness, text):
    """SECRET_PATH_ASK_V1: request on a secret path -> clear answer, without reading."""
    h = harness
    _TL_FAST = h._TL_FAST
    _re = h._re
    if getattr(_TL_FAST, "off", None) is True:
        return None
    try:
        _t = str(text or "")
        _deny = ("/tmp/opencode", "ok_token", "workspace/.kaggle", "/etc/gama-harness.env", "~/.ssh",
                 "providers.json", "harness.json", "workspace/.aws", "workspace/.gnupg")
        if not any(d in _t for d in _deny):
            return None
        if not _re.search(r"(?i)(sadr[\w\u00e1-\u017e]*|pokaz[\w\u00e1-\u017e]*|prika[\w\u00e1-\u017e]*|"
                          r"procitaj|pro\u010ditaj|otvori|cat|hash|sha256)", _t):
            return None
        return {"ok": False, "verified": False, "steps": 1, "engine": "secret_guard",
                "fastpath": "secret_guard", "say":
                "Cannot access that file — it is a **secret** (token/key). Access denied"
                "i za vlasnika; ne citam sadrzaj, velicinu ni hash.", "trajectory": []}
    except Exception:
        return None

