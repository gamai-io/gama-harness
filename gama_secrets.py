#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gama_secrets.py — SECRETS_ENV_V1.

Tajne harness-a zive u /etc/gama-harness.env (chmod 600), NE u harness.json.
Servis ih dobija preko systemd EnvironmentFile; samostalne skripte (evals,
final_test, phone, introspect, resources, perception) zovu ensure_loaded()
ili `import gama_secrets` pa im env bude popunjen.

Nista ne prepisuje vec postojecu env varijablu (setdefault), pa systemd
EnvironmentFile i shell env uvijek imaju prednost.
"""
import os

ENVFILE = os.environ.get("GAMA_HARNESS_ENVFILE", "/etc/gama-harness.env")
_LOADED = [False]


def load_envfile(path=None, override=False):
    """Ucitaj KEY=VALUE iz env fajla u os.environ. Vraca broj ucitanih."""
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
    """Prva neprazna env varijabla iz names (ili default)."""
    ensure_loaded()
    for nm in names:
        v = os.environ.get(nm)
        if v:
            return v
    return default


# hc token i harness (X-Token) token su isti; podrzana oba imena.
HC_TOKEN_ENVS = ("GAMA_HC_TOKEN", "GAMA_HARNESS_TOKEN", "HARNESS_HC_TOKEN", "HARNESS_TOKEN")
HARNESS_TOKEN_ENVS = ("GAMA_HARNESS_TOKEN", "GAMA_HC_TOKEN", "HARNESS_TOKEN", "HARNESS_HC_TOKEN")


def hc_token():
    return get(*HC_TOKEN_ENVS)


def harness_token():
    return get(*HARNESS_TOKEN_ENVS)


# Pri importu odmah popuni env (best-effort) da svi os.environ.get() rade.
load_envfile()

if __name__ == "__main__":
    n = load_envfile()
    print("envfile=%s loaded=%d" % (ENVFILE, n))
    for nm in ("GAMA_HC_TOKEN", "GAMA_HARNESS_TOKEN", "GAMA_BUS_SECRET",
               "GAMACODE_GATEWAY_TOKEN", "GAMA_WAHA_KEY", "GAMA_LLM_KEY", "GAMA_VISION_KEY"):
        v = os.environ.get(nm) or ""
        print("  %-24s %s" % (nm, ("*" * min(8, len(v)) + ".." + str(len(v))) if v else "MISSING"))
