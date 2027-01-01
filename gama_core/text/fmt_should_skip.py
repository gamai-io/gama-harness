"""Extracted from gama_harness (_fmt_should_skip) into gama_core.text.fmt_should_skip; live harness context resolved at call time."""


def _fmt_should_skip(harness, path):
    """FMT_SKIP_BIG_REPO_V1 (2026-11-29): do not reformat files in large projects.
    Proof: the SWE-bench patch for astropy also contained pure formatting (`.format(...)` wrapped,
    extra blank lines) — that is noise that can easily break tests and make review harder.
    Skip: site-packages, a folder with >30 .py files, a file >1500 lines, or GAMA_FMT_ON_EDIT=0."""
    h = harness
    os = h.os
    try:
        if str(os.environ.get("GAMA_FMT_ON_EDIT", "1")).strip().lower() in ("0", "false", "off", "no"):
            return True
        _p = str(path or "")
        if "site-packages" in _p or "dist-packages" in _p or "/.venv" in _p:
            return True
        _d = os.path.dirname(os.path.abspath(_p)) or "."
        try:
            _n = len([f for f in os.listdir(_d) if f.endswith(".py")])
            if _n > 30:
                return True
        except Exception:
            pass
        try:
            with open(_p, "r", encoding="utf-8", errors="ignore") as _f:
                if _f.read().count("\n") > 1500:
                    return True
        except Exception:
            pass
    except Exception:
        return False
    return False

