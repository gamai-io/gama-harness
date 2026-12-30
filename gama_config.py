# -*- coding: utf-8 -*-
"""gama_config — typed Settings for the product (P1 strangler-fig: 489 env flags -> core set).

Read-only adapter: does not change harness behavior until imported; used for `gama doctor`
and `gama init` validation. Secrets are never returned in to_safe_dict().
"""
from __future__ import annotations

import json
import os
import sys
from dataclasses import dataclass, asdict
from typing import Dict, List, Optional

_TRUE = ("1", "true", "on", "yes", "y")
_PERM_MODES = ("default", "plan", "ask", "acceptEdits", "yolo")


def _b(env: Dict[str, str], key: str, default: bool = False) -> bool:
    v = env.get(key)
    if v is None:
        return default
    return str(v).strip().lower() in _TRUE


def _i(env: Dict[str, str], key: str, default: int) -> int:
    try:
        return int(str(env.get(key, default)).strip())
    except Exception:
        return default


@dataclass
class Settings:
    profile: str = "general"
    external: bool = False
    host: str = "127.0.0.1"
    port: int = 7125
    model: str = ""
    llm_base: str = ""
    auth_tokens: bool = False
    require_token_loopback: bool = False
    deferred_tools: bool = False
    deferred_full: bool = False
    permission_mode: str = "default"
    fs_tenant_only: bool = False
    egress_allow: str = ""
    turn_log: bool = False
    data_dir: str = "~/.gamacode"
    allow_public_bind: bool = False
    has_harness_token: bool = False
    has_llm_key: bool = False

    @classmethod
    def from_env(cls, env: Optional[Dict[str, str]] = None) -> "Settings":
        e = dict(os.environ if env is None else env)
        prof = str(e.get("GAMA_PROFILE", "") or "").strip().lower()
        ext = prof == "external" or str(e.get("GAMA_PUBLIC", "0")).strip().lower() in _TRUE
        host = str(e.get("GAMA_HOST") or e.get("HARNESS_HOST") or "").strip()
        if not host:
            host = "127.0.0.1"
        _pm_raw = str(e.get("GAMA_PERMISSION_MODE", "") or "").strip()
        if _pm_raw:
            pm = _pm_raw
        else:
            pm = str(e.get("GAMA_DEFAULT_PERMISSION_MODE") or ("acceptEdits" if ext else "default")).strip()
        keys = ("OPENROUTER_API_KEY", "DEEPSEEK_API_KEY", "DEEPINFRA_API_KEY",
                "GEMINI_API_KEY", "ANTHROPIC_API_KEY", "HARNESS_LLM_KEY")
        return cls(
            profile=prof or "general",
            external=ext,
            host=host,
            port=_i(e, "HARNESS_PORT", _i(e, "PORT", 7125)),
            model=str(e.get("HARNESS_MODEL") or e.get("GAMA_MODEL") or "").strip(),
            llm_base=str(e.get("HARNESS_LLM_BASE") or e.get("GAMA_LLM_BASE") or "").strip(),
            auth_tokens=_b(e, "GAMA_AUTH_TOKENS", False),
            require_token_loopback=_b(e, "GAMA_REQUIRE_TOKEN_LOOPBACK", ext),
            deferred_tools=_b(e, "GAMA_DEFERRED_TOOLS", False),
            deferred_full=_b(e, "GAMA_DEFERRED_FULL", False),
            permission_mode=pm,
            fs_tenant_only=_b(e, "GAMA_FS_TENANT_ONLY", ext),
            egress_allow=str(e.get("GAMA_EGRESS_ALLOW", "") or "").strip(),
            turn_log=_b(e, "GAMA_TURN_LOG", False),
            data_dir=str(e.get("GAMA_HOME") or "~/.gamacode"),
            allow_public_bind=_b(e, "GAMA_ALLOW_PUBLIC_BIND", False),
            has_harness_token=bool(str(e.get("GAMA_HARNESS_TOKEN") or "").strip()),
            has_llm_key=any(bool(str(e.get(k) or "").strip()) for k in keys),
        )

    def validate(self) -> List[str]:
        errs: List[str] = []
        if not (1 <= int(self.port) <= 65535):
            errs.append("port mora biti 1..65535")
        if self.permission_mode not in _PERM_MODES:
            errs.append("permission_mode mora biti jedan od %s" % ", ".join(_PERM_MODES))
        if self.external:
            if self.host not in ("127.0.0.1", "localhost", "::1") and not self.allow_public_bind:
                errs.append("external profil mora bindati localhost (ili GAMA_ALLOW_PUBLIC_BIND=1)")
            if not self.require_token_loopback:
                errs.append("external profil mora imati GAMA_REQUIRE_TOKEN_LOOPBACK=1")
        if self.auth_tokens and not self.has_harness_token:
            errs.append("GAMA_AUTH_TOKENS=1 ali GAMA_HARNESS_TOKEN nije postavljen")
        if self.deferred_full and not self.deferred_tools:
            errs.append("GAMA_DEFERRED_FULL=1 zahtijeva GAMA_DEFERRED_TOOLS=1")
        return errs

    def to_safe_dict(self) -> Dict[str, object]:
        d = asdict(self)
        return d


# ---------------------------------------------------------------------------
# ---------------------------------------------------------------------------

def parse_env_file(path: str) -> Dict[str, str]:
    """Procita KEY=VALUE linije (systemd EnvironmentFile stil); ignorise komentare."""
    out: Dict[str, str] = {}
    try:
        with open(path, "r", encoding="utf-8") as f:
            for ln in f:
                s = ln.strip()
                if not s or s.startswith("#") or "=" not in s:
                    continue
                k, v = s.split("=", 1)
                k = k.strip()
                if not k:
                    continue
                v = v.strip()
                if len(v) >= 2 and v[0] == v[-1] and v[0] in ("'", '"'):
                    v = v[1:-1]
                out[k] = v
    except OSError:
        pass
    return out


def _apply_env_updates(path: str, updates: Dict[str, str]) -> None:
    """Update the existing env file while preserving comments and unrelated keys."""
    lines = []
    try:
        with open(path, "r", encoding="utf-8") as f:
            lines = f.read().splitlines()
    except OSError:
        lines = ["# GAMA Harness environment — generisano sa `gama init`"]
    done = set()
    out = []
    for ln in lines:
        s = ln.strip()
        if s and not s.startswith("#") and "=" in s:
            k = s.split("=", 1)[0].strip()
            if k in updates:
                if k not in done:
                    out.append("%s=%s" % (k, updates[k]))
                    done.add(k)
                # CONFIG_DUP_KEYS_V1: duplikati istog kljuca se uklanjaju (parse_env_file
                continue
        out.append(ln)
    missing = [k for k in updates if k not in done]
    if missing:
        if out and out[-1].strip():
            out.append("")
        out.append("# --- gama init ---")
        for k in missing:
            out.append("%s=%s" % (k, updates[k]))
    data = "\n".join(out).rstrip("\n") + "\n"
    d = os.path.dirname(os.path.abspath(path)) or "."
    os.makedirs(d, exist_ok=True)
    tmp = path + ".tmp.%d" % os.getpid()
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(data)
    except Exception:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise
    os.chmod(tmp, 0o600)
    os.replace(tmp, path)


def init_env_file(path: Optional[str] = None, *, profile: Optional[str] = None,
                  port: Optional[int] = None, model: Optional[str] = None,
                  llm_base: Optional[str] = None, host: Optional[str] = None,
                  permission_mode: Optional[str] = None,
                  deferred_tools: Optional[bool] = None,
                  deferred_full: Optional[bool] = None,
                  turn_log: Optional[bool] = None,
                  token: Optional[str] = None,
                  force: bool = False) -> Dict[str, object]:
    """Prepare/update the env file with safe defaults; returns a safe dict."""
    import secrets as _secrets

    path = path or "/etc/gama-harness.env"
    existed = os.path.isfile(path)
    existing = parse_env_file(path) if existed else {}
    merged = dict(existing)
    updates: Dict[str, str] = {}

    prof = str(profile if profile is not None else existing.get("GAMA_PROFILE", "")).strip().lower()
    if not existed and not prof:
        prof = "external"
    if prof == "owner":
        prof = "general"
    if prof in ("general", "code", "business"):
        updates["GAMA_PROFILE"] = prof
    elif prof == "external":
        updates["GAMA_PROFILE"] = "external"
    elif prof:
        raise ValueError("profile mora biti external ili owner/general/code/business")

    _p = port if port is not None else _i(existing, "HARNESS_PORT", _i(existing, "PORT", 7125))
    updates["HARNESS_PORT"] = str(_p)
    if model is not None:
        updates["HARNESS_MODEL"] = str(model)
    elif "HARNESS_MODEL" not in existing:
        updates["HARNESS_MODEL"] = str(existing.get("GAMA_MODEL") or "")
    if llm_base is not None:
        updates["HARNESS_LLM_BASE"] = str(llm_base)
    if host is not None:
        updates["GAMA_HOST"] = str(host)
    elif not existed:
        updates["GAMA_HOST"] = "127.0.0.1"
    if permission_mode is not None:
        updates["GAMA_PERMISSION_MODE"] = str(permission_mode)
    elif "GAMA_PERMISSION_MODE" not in existing:
        # SAFE_DEFAULT_2181: external/public installs default to acceptEdits, not rules-only.
        updates["GAMA_PERMISSION_MODE"] = "acceptEdits" if prof == "external" else "default"
    if deferred_full is not None:
        updates["GAMA_DEFERRED_FULL"] = "1" if deferred_full else "0"
        if deferred_full and deferred_tools is None:
            deferred_tools = True
    if deferred_tools is not None:
        updates["GAMA_DEFERRED_TOOLS"] = "1" if deferred_tools else "0"
    elif "GAMA_DEFERRED_TOOLS" not in existing:
        updates["GAMA_DEFERRED_TOOLS"] = "0"
    if turn_log is not None:
        updates["GAMA_TURN_LOG"] = "1" if turn_log else "0"
    elif "GAMA_TURN_LOG" not in existing:
        updates["GAMA_TURN_LOG"] = "0"
    tok = str(token if token is not None else (existing.get("GAMA_HARNESS_TOKEN") or "")).strip()
    if not tok and (prof == "external" or existed or force or token == ""):
        tok = _secrets.token_urlsafe(32)
    if tok:
        updates["GAMA_HARNESS_TOKEN"] = tok
    if prof == "external":
        updates.setdefault("GAMA_REQUIRE_TOKEN_LOOPBACK", "1")
        updates.setdefault("GAMA_FS_TENANT_ONLY", "1")
    elif "GAMA_REQUIRE_TOKEN_LOOPBACK" not in existing:
        updates["GAMA_REQUIRE_TOKEN_LOOPBACK"] = "1"
    merged.update(updates)
    st = Settings.from_env(merged)
    errs = st.validate()
    if errs:
        raise ValueError("; ".join(errs))
    changed = bool(force or not existed or any(existing.get(k) != v for k, v in updates.items()))
    if changed:
        _apply_env_updates(path, updates)
    return {"ok": True, "env": path, "changed": changed,
            "created": not existed, "settings": st.to_safe_dict(),
            "token_length": len(tok)}


def doctor_checks(path: Optional[str] = None) -> List[Dict[str, str]]:
    """Vraca listu [{'level': 'OK'|'FAIL'|'WARN', 'label':..., 'detail':...}]."""
    checks: List[Dict[str, str]] = []
    path = path or "/etc/gama-harness.env"
    env = parse_env_file(path) if os.path.isfile(path) else {}
    source = "env fajl" if os.path.isfile(path) else "procesno okruzenje"
    if not os.path.isfile(path):
        env = dict(os.environ)
    st = Settings.from_env(env)
    errs = st.validate()
    if errs:
        for e in errs:
            checks.append({"level": "FAIL", "label": "settings", "detail": e})
    else:
        checks.append({"level": "OK", "label": "settings", "detail": "%s (%s)" % (st.profile, source)})
    if st.external:
        if st.host not in ("127.0.0.1", "localhost", "::1") and not st.allow_public_bind:
            checks.append({"level": "FAIL", "label": "external bind", "detail": "host=%s" % st.host})
        else:
            checks.append({"level": "OK", "label": "external bind", "detail": st.host})
        if not st.require_token_loopback:
            checks.append({"level": "FAIL", "label": "loopback token", "detail": "mora biti 1 za external"})
        else:
            checks.append({"level": "OK", "label": "loopback token", "detail": "obavezan"})
        if not st.has_harness_token:
            checks.append({"level": "FAIL", "label": "token", "detail": "external zahtijeva GAMA_HARNESS_TOKEN"})
    if st.has_harness_token:
        checks.append({"level": "OK", "label": "token", "detail": "postavljen"})
    elif not st.external:
        checks.append({"level": "WARN", "label": "token", "detail": "nije postavljen (owner loopback bez tokena)"})
    checks.append({"level": "OK", "label": "permission mode",
                   "detail": st.permission_mode if st.permission_mode in _PERM_MODES else "invalid: %s" % st.permission_mode})
    if st.deferred_full and not st.deferred_tools:
        checks.append({"level": "FAIL", "label": "deferred", "detail": "GAMA_DEFERRED_FULL=1 zahtijeva GAMA_DEFERRED_TOOLS=1"})
    else:
        checks.append({"level": "OK", "label": "deferred", "detail": "tools=%s full=%s" % (
            int(st.deferred_tools), int(st.deferred_full))})
    if st.has_llm_key:
        checks.append({"level": "OK", "label": "llm key", "detail": "postavljen u env"})
    else:
        checks.append({"level": "WARN", "label": "llm key", "detail": "nema kljuca u env fajlu (moze biti u systemd drop-inu)"})
    if os.path.isfile(path):
        try:
            mode = os.stat(path).st_mode & 0o777
            if mode & 0o077:
                checks.append({"level": "FAIL", "label": "env perms", "detail": "ocekivano 600, dobijeno %o" % mode})
            else:
                checks.append({"level": "OK", "label": "env perms", "detail": "%o" % mode})
        except OSError:
            pass
    return checks


def main(argv=None) -> int:
    import argparse

    ap = argparse.ArgumentParser(prog="gama-config", description="GAMA typed settings / init / doctor")
    sub = ap.add_subparsers(dest="cmd")
    p_doc = sub.add_parser("doctor", help="provjeri Settings iz env fajla")
    p_doc.add_argument("--env", default="/etc/gama-harness.env")
    p_doc.add_argument("--json", action="store_true")
    p_init = sub.add_parser("init", help="napravi/popolni env fajl")
    p_init.add_argument("--env", default="/etc/gama-harness.env")
    p_init.add_argument("--profile", default=None, choices=["external", "owner", "general", "code", "business"])
    p_init.add_argument("--port", type=int, default=None)
    p_init.add_argument("--model", default=None)
    p_init.add_argument("--llm-base", default=None)
    p_init.add_argument("--host", default=None)
    p_init.add_argument("--permission-mode", default=None)
    p_init.add_argument("--deferred-tools", type=int, choices=[0, 1], default=None)
    p_init.add_argument("--deferred-full", type=int, choices=[0, 1], default=None)
    p_init.add_argument("--turn-log", type=int, choices=[0, 1], default=None)
    p_init.add_argument("--token", default=None)
    p_init.add_argument("--force", action="store_true")
    p_init.add_argument("--json", action="store_true")
    p_show = sub.add_parser("show", help="safe Settings iz env fajla (bez tajni)")
    p_show.add_argument("--env", default="/etc/gama-harness.env")
    args = ap.parse_args(argv)

    if args.cmd == "doctor":
        checks = doctor_checks(args.env)
        if args.json:
            print(json.dumps(checks, ensure_ascii=False, indent=1))
        else:
            for c in checks:
                print("[%s] %s: %s" % (c["level"], c["label"], c["detail"]))
        return 1 if any(c["level"] == "FAIL" for c in checks) else 0
    if args.cmd == "init":
        try:
            res = init_env_file(
                args.env, profile=args.profile, port=args.port, model=args.model,
                llm_base=args.llm_base, host=args.host,
                permission_mode=args.permission_mode,
                deferred_tools=None if args.deferred_tools is None else bool(args.deferred_tools),
                deferred_full=None if args.deferred_full is None else bool(args.deferred_full),
                turn_log=None if args.turn_log is None else bool(args.turn_log),
                token=args.token, force=args.force)
        except Exception as e:
            if args.json:
                print(json.dumps({"ok": False, "err": str(e)}, ensure_ascii=False))
            else:
                print("gama init FAIL: %s" % e, file=sys.stderr)
            return 1
        if args.json:
            print(json.dumps(res, ensure_ascii=False, indent=1))
        else:
            s = res["settings"]
            print("gama init OK: %s (nov=%s, promijenjen=%s)" % (
                res["env"], res["created"], res["changed"]))
            print("  profile=%s host=%s port=%s permission_mode=%s" % (
                s["profile"], s["host"], s["port"], s["permission_mode"]))
            print("  deferred_tools=%s deferred_full=%s turn_log=%s token_len=%s" % (
                s["deferred_tools"], s["deferred_full"], s["turn_log"], res["token_length"]))
        return 0
    if args.cmd == "show":
        env = parse_env_file(args.env) if os.path.isfile(args.env) else dict(os.environ)
        print(json.dumps(Settings.from_env(env).to_safe_dict(), ensure_ascii=False, indent=1))
        return 0
    ap.print_help()
    return 0


if __name__ == "__main__":
    import sys
    raise SystemExit(main())
