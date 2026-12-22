# -*- coding: utf-8 -*-
"""gama_onboard — interaktivni/neinteraktivni onboarding wizard za GAMA Harness.

Stdlib-only. Koristi gama_config.init_env_file + doctor_checks.
Tajne (token, API kljucevi) se nikad ne ispisuju.

Upotreba:
    python3 gama_onboard.py --yes --env-file /tmp/test.env
    gama-harness onboard            (kad se spoji u gama_harness main)
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from typing import Dict, List, Optional

DEFAULT_ENV = "/etc/gama-harness.env"
DEFAULT_PROFILE = "external"
DEFAULT_PORT = 7125
DEFAULT_MODEL = "deepseek/deepseek-v4-pro"
DEFAULT_LLM_BASE_DIRECT = "https://api.deepseek.com/v1"
DEFAULT_LLM_BASE_DEEPINFRA = "https://api.deepinfra.com/v1/openai"
PROFILES = ("external", "owner", "general", "code", "business")
PROVIDER_KEY = "DEEPSEEK_API_KEY"  # default za direct DeepSeek model

NEXT_STEPS = (
    "sudo systemctl restart gama-harness",
    "gama-harness doctor",
    'gama-harness run "..."',
)


def _build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="gama-harness onboard",
                                 description="GAMA Harness onboarding wizard (env + doctor)")
    ap.add_argument("--env-file", default=DEFAULT_ENV)
    ap.add_argument("--profile", choices=list(PROFILES), default=DEFAULT_PROFILE)
    ap.add_argument("--port", type=int, default=DEFAULT_PORT)
    ap.add_argument("--model", default=DEFAULT_MODEL)
    ap.add_argument("--llm-base", default="")
    ap.add_argument("--api-key", default="",
                    help="opciono: upisi provider API kljuc u env (0600); vrijednost se nikad ne ispisuje")
    ap.add_argument("--provider", choices=["auto", "deepseek", "deepinfra"], default="auto")
    ap.add_argument("--validate", action="store_true",
                    help="provjeri API kljuc live probe-om na provider /models (kratko)")
    ap.add_argument("--force", action="store_true",
                    help="azuriraj postojeci env fajl (tajne/token se cuvaju)")
    ap.add_argument("--yes", "-y", action="store_true", help="bez pitanja (neinteraktivno)")
    ap.add_argument("--json", action="store_true", help="masinski izlaz (JSON)")
    return ap


def _ask(label: str, default: str) -> str:
    try:
        v = input("%s [%s]: " % (label, default)).strip()
    except EOFError:
        v = ""
    return v or default


def _prompt(args: argparse.Namespace) -> None:
    """Interaktivno popuni args (prazan unos = default)."""
    while True:
        p = _ask("Profil (%s)" % "/".join(PROFILES), args.profile).lower()
        if p in PROFILES:
            args.profile = p
            break
        print("  nepoznat profil: %s" % p)
    while True:
        v = _ask("Port", str(args.port))
        try:
            n = int(v)
            if 1 <= n <= 65535:
                args.port = n
                break
        except ValueError:
            pass
        print("  port mora biti cijeli broj 1..65535")
    args.model = _ask("Model", args.model)
    args.env_file = _ask("Env fajl", args.env_file)
    if not args.api_key:
        try:
            import getpass
            v = getpass.getpass("API kljuc (opciono, prazno = preskoci): ").strip()
        except Exception:
            v = ""
        if v:
            args.api_key = v


def _provider_for(model: str, want: str = "auto") -> str:
    if want in ("deepseek", "deepinfra"):
        return want
    m = str(model or "").lower()
    return "deepinfra" if m.startswith("deepinfra") else "deepseek"


def _provider_key_name(provider: str) -> str:
    return "DEEPINFRA_API_KEY" if provider == "deepinfra" else "DEEPSEEK_API_KEY"


def _default_base_for(provider: str) -> str:
    return DEFAULT_LLM_BASE_DEEPINFRA if provider == "deepinfra" else DEFAULT_LLM_BASE_DIRECT


def _write_env_key(env_file: str, key_name: str, key_val: str) -> None:
    """Upisi/azuriraj KEY=VALUE u env fajl (0600), bez ispisivanja vrijednosti."""
    lines = []
    if os.path.isfile(env_file):
        with open(env_file, encoding="utf-8", errors="replace") as f:
            lines = f.read().splitlines()
    replaced = False
    out = []
    for ln in lines:
        st = ln.strip()
        if st.startswith("export "):
            st = st[7:].strip()
        if st.startswith(key_name + "="):
            if not replaced:
                out.append("%s=%s" % (key_name, key_val))
                replaced = True
            continue
        out.append(ln)
    if not replaced:
        out.append("%s=%s" % (key_name, key_val))
    tmp = env_file + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write("\n".join(out).rstrip("\n") + "\n")
    try:
        os.chmod(tmp, 0o600)
    except OSError:
        pass
    os.replace(tmp, env_file)


def _validate_key(provider: str, api_key: str, base: str, timeout: float = 8.0) -> Dict[str, object]:
    """Live probe: GET {base}/models sa Authorization; nikad ne loguje kljuc."""
    import urllib.error
    import urllib.request
    url = (base or _default_base_for(provider)).rstrip("/") + "/models"
    req = urllib.request.Request(url, headers={"Authorization": "Bearer " + api_key})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return {"ok": 200 <= int(r.status) < 300, "status": int(r.status)}
    except urllib.error.HTTPError as e:
        return {"ok": False, "status": int(e.code), "err": str(e.reason)[:80]}
    except Exception as e:
        return {"ok": False, "status": 0, "err": type(e).__name__}


def _has_provider_key(env_file: str, parse_env_file) -> bool:
    if str(os.environ.get(PROVIDER_KEY) or "").strip():
        return True
    if os.path.isfile(env_file):
        return bool(str(parse_env_file(env_file).get(PROVIDER_KEY) or "").strip())
    return False


def _run(args: argparse.Namespace) -> int:
    here = os.path.dirname(os.path.abspath(__file__))
    if here not in sys.path:
        sys.path.insert(0, here)
    import gama_config  # noqa: E402

    env_file = args.env_file
    existed = os.path.isfile(env_file)
    out: Dict[str, object] = {"env": env_file, "created": False, "updated": False}

    if existed and not args.force:
        msg = ("env fajl vec postoji: %s — nista nije promijenjeno. "
               "Za azuriranje koristi --force (postojeci token i kljucevi se cuvaju)." % env_file)
        if args.json:
            out.update({"ok": False, "err": msg, "checks": gama_config.doctor_checks(env_file)})
            print(json.dumps(out, ensure_ascii=False, indent=1))
        else:
            print("[FAIL] %s" % msg, file=sys.stderr)
        return 1

    _provider = _provider_for(args.model, getattr(args, "provider", "auto"))
    _base = (args.llm_base or "").strip() or _default_base_for(_provider)
    try:
        res = gama_config.init_env_file(
            env_file, profile=args.profile, port=args.port, model=args.model,
            llm_base=_base, force=args.force)
    except ValueError as e:
        if args.json:
            out.update({"ok": False, "err": str(e)})
            print(json.dumps(out, ensure_ascii=False, indent=1))
        else:
            print("[FAIL] init env: %s" % e, file=sys.stderr)
        return 1

    out["created"] = bool(res.get("created"))
    out["updated"] = bool(res.get("changed")) and not out["created"]

    # ONBOARD_KEY_V1: kljuc se upisuje u env SAMO ako je eksplicitno dat (--api-key ili
    # interaktivni unos); env-sourced kljuc se nikad ne kopira u fajl. Vrijednost se ne ispisuje.
    _key_name = _provider_key_name(_provider)
    _api_key = str(getattr(args, "api_key", "") or "").strip()
    _key_written = False
    _val_res = None
    if _api_key:
        try:
            _write_env_key(env_file, _key_name, _api_key)
            _key_written = True
            out["key_written"] = _key_name
        except Exception as _ke:
            out["key_write_err"] = type(_ke).__name__
        if getattr(args, "validate", False):
            _val_res = _validate_key(_provider, _api_key, _base)

    checks: List[Dict[str, str]] = list(gama_config.doctor_checks(env_file))
    _env_parsed = gama_config.parse_env_file(env_file) if os.path.isfile(env_file) else {}
    _have_key = bool(str(_env_parsed.get(_key_name) or "").strip() or os.environ.get(_key_name))
    if _have_key:
        checks.append({"level": "OK", "label": "provider key",
                       "detail": "%s postavljen (provider=%s)" % (_key_name, _provider)})
    else:
        checks.append({"level": "WARN", "label": "provider key",
                       "detail": "%s nije postavljen (dodaj --api-key ili u %s; podrzani su i "
                                 "DEEPSEEK_API_KEY/DEEPINFRA_API_KEY)" % (_key_name, env_file)})
    if _val_res is not None:
        if _val_res.get("ok"):
            checks.append({"level": "OK", "label": "key probe",
                           "detail": "HTTP %s (%s)" % (_val_res.get("status"), _provider)})
        else:
            checks.append({"level": "WARN", "label": "key probe",
                           "detail": "probe nije prosao: HTTP %s %s" % (
                               _val_res.get("status"), str(_val_res.get("err") or "")[:60])})
    ok = not any(c.get("level") == "FAIL" for c in checks)

    if args.json:
        s = res.get("settings") or {}
        out.update({
            "ok": ok, "checks": checks,
            "settings": {k: s.get(k) for k in ("profile", "host", "port", "model", "llm_base",
                                               "permission_mode", "external")},
            "token_length": res.get("token_length"),
            "key_written": (out.get("key_written") if _key_written else None),
            "next_steps": list(NEXT_STEPS),
        })
        print(json.dumps(out, ensure_ascii=False, indent=1))
    else:
        s = res.get("settings") or {}
        print("GAMA onboard: %s (nov=%s, azuriran=%s)" % (env_file, out["created"], out["updated"]))
        print("  profile=%s host=%s port=%s model=%s" % (
            s.get("profile"), s.get("host"), s.get("port"), s.get("model") or "-"))
        print("")
        for c in checks:
            print("[%s] %s: %s" % (c.get("level"), c.get("label"), c.get("detail")))
        print("")
        print("Sljedeci koraci:")
        for step in NEXT_STEPS:
            print("  %s" % step)
    return 0 if ok else 1


def onboard(argv: Optional[List[str]] = None) -> int:
    ap = _build_parser()
    args = ap.parse_args(argv)
    try:
        interactive = (not args.yes) and (not args.json) and sys.stdin is not None and sys.stdin.isatty()
        if interactive:
            _prompt(args)
        return _run(args)
    except KeyboardInterrupt:
        print("\nprekinuto", file=sys.stderr)
        return 2
    except Exception as e:  # neocekivano
        print("gama onboard ERROR: %s: %s" % (type(e).__name__, e), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(onboard())
