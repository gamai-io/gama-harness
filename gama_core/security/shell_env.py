# -*- coding: utf-8 -*-
"""SHELL_ENV_EXTRACT_V1: child-process environment builders (extracted from gama_harness.py).

Pure os + passed mappings; no harness globals. Re-exported by gama_harness for compatibility.
"""
import os

# NONINTERACTIVE_SHELL_ENV_V1: defaults for non-TTY shell (pipe/capture, no interactive prompt).
_NONINTERACTIVE_SHELL_ENV = (
    ("TERM", "dumb"),
    ("NO_COLOR", "1"),
    ("COLORTERM", ""),
    ("GIT_TERMINAL_PROMPT", "0"),
    ("GIT_EDITOR", "false"),
    ("GIT_SEQUENCE_EDITOR", "false"),
    ("DEBIAN_FRONTEND", "noninteractive"),
    ("PIP_DISABLE_PIP_VERSION_CHECK", "1"),
    ("PIP_NO_INPUT", "1"),
    ("CARGO_TERM_QUIET", "true"),
)


def _add_noninteractive_defaults(env, base_env=None):
    """NONINTERACTIVE_SHELL_ENV_V1: fill env with non-interactive defaults.

    Keys already present in `env` are untouched; otherwise the value from
    `base_env` (default os.environ) is used if set, and only then the default.
    Thus existing env/override wins, and interactive PTY (which doesn't call this
    function) remains untouched.
    """
    _src = os.environ if base_env is None else base_env
    for _k, _v in _NONINTERACTIVE_SHELL_ENV:
        if _k in env:
            continue
        if _k in _src:
            try:
                env[_k] = str(_src.get(_k))
            except Exception:
                env[_k] = _v
        else:
            env[_k] = _v
    return env


def _noninteractive_shell_env(base=None):
    """NONINTERACTIVE_SHELL_ENV_V1: copy of env + non-interactive defaults where key isn't set."""
    _b = os.environ if base is None else base
    try:
        _e = dict(_b)
    except Exception:
        _e = {}
    return _add_noninteractive_defaults(_e, _b)


def _shell_env_scrub(noninteractive=True, base_env=None):
    """SANDBOX_ENV_SCRUB_V1 + NONINTERACTIVE_SHELL_ENV_V1: minimal env for sandboxed child (no GAMA_*/API keys)."""
    _src = os.environ if base_env is None else base_env
    try:
        _is_win = os.name == "nt"
        _e = {
            "PATH": (str(_src.get("PATH") or "") if _is_win else "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"),
            "HOME": str(_src.get("HOME") or _src.get("USERPROFILE") or "~"),
            "LANG": str(_src.get("LANG") or "C.UTF-8"),
            "LC_ALL": str(_src.get("LC_ALL") or "C.UTF-8"),
            "TMPDIR": str(_src.get("TMPDIR") or _src.get("TEMP") or "/tmp"),
        }
        if _is_win:
            for _wk in ("SystemRoot", "SYSTEMROOT", "COMSPEC", "ComSpec", "PATHEXT", "WINDIR",
                        "USERPROFILE", "APPDATA", "LOCALAPPDATA", "PROGRAMFILES", "PROGRAMFILES(X86)",
                        "TEMP", "TMP"):
                if _wk in _src:
                    _e[_wk] = str(_src.get(_wk))
        if noninteractive:
            # TERM default for non-TTY is "dumb" (TERM override from env still wins).
            _add_noninteractive_defaults(_e, _src)
        else:
            _e["TERM"] = str(_src.get("TERM") or "xterm")
        return _e
    except Exception:
        _e = {"PATH": "/usr/bin:/bin", "HOME": "~", "LANG": "C.UTF-8"}
        if noninteractive:
            _add_noninteractive_defaults(_e, _src)
        return _e
