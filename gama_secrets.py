#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gama_secrets.py — SECRETS_ENV_V1.

Harness secrets live in /etc/gama-harness.env (chmod 600), NOT in harness.json.
The service gets them via systemd EnvironmentFile; standalone scripts (evals,
final_test, phone, introspect, resources, perception) call ensure_loaded()
or `import gama_secrets` so their env gets populated.

Nothing overwrites an existing env variable (setdefault), so systemd
EnvironmentFile and shell env always take precedence.
"""
import os

ENVFILE = os.environ.get("GAMA_HARNESS_ENVFILE", "/etc/gama-harness.env")
_LOADED = [False]


def load_envfile(path=None, override=False):
    """Load KEY=VALUE from the env file into os.environ. Returns the number loaded."""
    path = path or ENVFILE
    n = 0
    try:
        with open(path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                k = k.strip()
                v = v.strip().strip('"').strip("'")
                if not k:
                    continue
                if override or k not in os.environ or not os.environ.get(k):
                    os.environ[k] = v
                    n += 1
    except Exception:
        pass
    _LOADED[0] = True
    return n


def ensure_loaded():
    if not _LOADED[0]:
        load_envfile()
    return _LOADED[0]


def get(*names, default=""):
    """First non-empty env variable from names (or default)."""
    ensure_loaded()
    for nm in names:
        v = os.environ.get(nm)
        if v:
            return v
    return default


HC_TOKEN_ENVS = ("GAMA_HC_TOKEN", "GAMA_HARNESS_TOKEN", "HARNESS_HC_TOKEN", "HARNESS_TOKEN")
HARNESS_TOKEN_ENVS = ("GAMA_HARNESS_TOKEN", "GAMA_HC_TOKEN", "HARNESS_TOKEN", "HARNESS_HC_TOKEN")


def hc_token():
    return get(*HC_TOKEN_ENVS)


def harness_token():
    return get(*HARNESS_TOKEN_ENVS)


# On import, immediately populate env (best-effort) so all os.environ.get() calls work.
load_envfile()

if __name__ == "__main__":
    n = load_envfile()
    print("envfile=%s loaded=%d" % (ENVFILE, n))
    for nm in ("GAMA_HC_TOKEN", "GAMA_HARNESS_TOKEN", "GAMA_BUS_SECRET",
               "GAMACODE_GATEWAY_TOKEN", "GAMA_WAHA_KEY", "GAMA_LLM_KEY", "GAMA_VISION_KEY"):
        v = os.environ.get(nm) or ""
        print("  %-24s %s" % (nm, ("*" * min(8, len(v)) + ".." + str(len(v))) if v else "MISSING"))
