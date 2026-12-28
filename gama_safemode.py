# -*- coding: utf-8 -*-
"""Safe-mode switch for GAMACODE (stdlib only).

``gama-harness --safe-mode ...`` or ``gama_safemode.apply_safe_mode()`` disables
user customizations (plugins, hooks, extra MCP, auto-skills, conversation memory
injection, hot reload) while keeping auth, model providers and built-in tools.

The table below is the single source of truth; modules also consult
``safe_mode_enabled()`` so safe mode cannot be bypassed by cached loaders.
"""
from __future__ import annotations

import argparse
import json
import os
import sys

TRUE_VALUES = ("1", "true", "on", "yes")

SAFE_MODE_ENV = {
    "GAMA_SAFE_MODE": "1",
    "GAMA_EXTRA_MCP": "0",
    "GAMA_EXT_MCP": "0",
    "GAMA_HTTP_HOOKS": "0",
    "GAMA_HOOKS_FILE": "",
    "GAMA_SKILL_AUTO": "0",
    "GAMA_CONV_MEMORY": "0",
    "GAMA_PLUGIN_HOT_RELOAD": "0",
}

DISABLED_FEATURES = (
    "plugins",
    "hooks",
    "extra_mcp",
    "skills_auto",
    "conversation_memory",
    "plugin_hot_reload",
    "interop_rules",
)


def safe_mode_enabled(env=None):
    """True when GAMA_SAFE_MODE is enabled."""
    src = os.environ if env is None else env
    try:
        return str(src.get("GAMA_SAFE_MODE", "") or "").strip().lower() in TRUE_VALUES
    except Exception:
        return False


def apply_safe_mode(env=None):
    """Apply safe-mode environment values; returns a copy of applied mapping.

    When ``env`` is a dict the mapping is updated in place (useful in tests);
    otherwise ``os.environ`` is updated.
    """
    target = os.environ if env is None else env
    for key, value in SAFE_MODE_ENV.items():
        target[key] = value
    return dict(SAFE_MODE_ENV)


def safe_mode_report(env=None):
    """JSON-serializable description (never contains secrets)."""
    src = os.environ if env is None else env
    return {
        "ok": True,
        "safe_mode": safe_mode_enabled(src),
        "disabled": list(DISABLED_FEATURES),
        "env": {k: str(src.get(k, "")) for k in SAFE_MODE_ENV},
    }


def main(argv=None):
    raw = list(sys.argv[1:] if argv is None else argv)
    if "--exec" in raw:
        i = raw.index("--exec")
        cmd = raw[i + 1:]
        if cmd and cmd[0] == "--":
            cmd = cmd[1:]
        if not cmd:
            print("greska: --exec trazi komandu", file=sys.stderr)
            return 2
        apply_safe_mode()
        os.execvpe(cmd[0], cmd, os.environ)
    ap = argparse.ArgumentParser(prog="gama-safemode",
                                 description="Print or apply GAMACODE safe-mode environment")
    ap.add_argument("--apply", action="store_true",
                    help="apply safe mode to the current process (for wrappers/tests)")
    ap.add_argument("--json", action="store_true", help="machine-readable output")
    args = ap.parse_args(raw)
    if args.apply:
        apply_safe_mode()
    rep = safe_mode_report()
    if args.json:
        print(json.dumps(rep, ensure_ascii=False, indent=1))
    else:
        print("safe_mode=%s disabled=%s" % (rep["safe_mode"], ",".join(rep["disabled"])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
