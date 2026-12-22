"""gama_sandbox_policy.py — SANDBOX_LADDER + SHELL_POLICY (izdvojeno iz monolita, SPLIT faza 2).

Cist modul bez zavisnosti od harnessa: mutating liste se prosljedjuju kao argumenti.
"""

import os
import re

LEVELS = ("read_only", "workspace", "full")

ALLOW_ROOTS = ("/opt/gama-harness", "/opt/gama-harness/gama_out", "/opt/gama-harness/gama_repos", "/tmp/gama_work",
               "/tmp/gama_shots", "/tmp/gama_uploads", "/tmp")


def _roots(extra=None):
    """SANDBOX_SWE_ROOT_V1 (2026-12-13, red team): bench baza nije bila u allowlisti, a politika
    je blokirala i `rm -rf build` (relativno) jer 'nema putanju'. Oba su padala u kod zadacima."""
    out = list(extra or ALLOW_ROOTS)
    for _c in (os.environ.get("GAMA_SWE_BASE"), "/opt/swebench"):
        if _c and _c not in out:
            out.append(_c)
    return tuple(out)

# ROOT_SCAN_V1 (2026-12-13, mjereno: agent je vise puta pokrenuo `find / -xdev -name ...`
# i ostavio procese koji su minutama scanovali cijeli disk — 4 orphana, load 16 na 14 jezgri).
# Skeniranje od korijena je gotovo nikad legitimno u zadatku; trazi -maxdepth ili konkretan dir.
ROOT_SCAN = re.compile(r"(?i)\bfind\s+/(?=\s|\||;|$)")

DESTRUCTIVE = re.compile(
    r"(?i)(\brm\s+-[a-z]*[rf]|\bmkfs\b|\bdd\s+if=|\btruncate\b|\bshred\b|>\s*/etc/|>\s*/opt/gama-harness/|"
    r"\bchmod\s+-R\s+777\s+/|\bchown\s+-R\s+[^ ]+\s+/|git\s+push\s+--force|git\s+push\s+-f\b|"
    r"drop\s+(table|database)|\bshutdown\b|\breboot\b|\bpoweroff\b|\binit\s+0\b|:()\{)")


def resolve_level(env=None):
    try:
        v = str((env or os.environ).get("GAMA_SANDBOX_LEVEL", "workspace")).strip().lower()
        return v if v in LEVELS else "workspace"
    except Exception:
        return "workspace"


def _flag(env, key, default="0"):
    try:
        return str((env or os.environ).get(key, default)).strip().lower() in ("1", "true", "yes", "on")
    except Exception:
        return False


def shell_policy(cmd, level=None, env=None, allow_roots=None):
    """None = dozvoljeno; dict = blokirano."""
    c = str(cmd or "")
    try:
        _env = env or os.environ
        _lvl = level or resolve_level(_env)
        if _lvl == "full" or _flag(_env, "GAMA_SHELL_POLICY_DISABLE") or _flag(_env, "GAMA_ALLOW_DESTRUCTIVE"):
            return None
        if not _flag(_env, "GAMA_SHELL_POLICY", default="1"):
            return None
        if not c.strip():
            return None
        if (ROOT_SCAN.search(c) and "-maxdepth" not in c.lower()
                and not _flag(_env, "GAMA_ALLOW_ROOT_SCAN")):
            return {"ok": False, "blocked": "root_scan", "tool": "shell",
                    "err": "ROOT_SCAN_V1: `find /` skenira cijeli disk (minutama) i ostavlja procese. "
                           "Ogranici: `find <dir> -maxdepth 3 -name ...` ili koristi fs_glob.",
                    "cmd": c[:200]}
        if not DESTRUCTIVE.search(c):
            return None
        roots = tuple(os.path.realpath(x) for x in _roots(allow_roots))
        # SHELL_POLICY_DEVNULL_OK_V1 (21.12.2026): 2>/dev/null i >/dev/null nisu mete brisanja
        c_scan = re.sub(r"(?i)[0-9]*>>?\s*/dev/(?:null|stdout|stderr|tty)\b", " ", c)
        # SHELL_POLICY_URL_OK_V1 (21.12.2026): URL hostovi (http://127.0.0.1:8981/...) nisu FS mete
        c_scan = re.sub(r"(?i)\bhttps?://[^\s\"'<>|;]+", " ", c_scan)
        # SHELL_POLICY_NORM_V1: /tmp/../etc -> /etc; hvata i goli /, /*, ~, ..
        raw_paths = re.findall(r"(/[A-Za-z0-9_.\-/]*)", c_scan)
        raw_paths = [x for x in raw_paths if x]
        norm = []
        for _p in raw_paths:
            try:
                norm.append(os.path.realpath(_p))
            except Exception:
                norm.append(os.path.normpath(_p))
        outside = [p for p in norm if not any(p == r or p.startswith(r.rstrip("/") + "/") for r in roots)]
        # eksplicitno unistavanje korijena / kucnog direktorija / wildcarda van rootova
        _target_bad = bool(re.search(r"(?i)(?:\s|^)(?:/|/\*|~(?:/\*)?)(?:\s|;|&|\||$)", c))
        _wild_bad = bool(re.search(r"(?i)\brm\s+-[a-z]*[rf][a-z]*\s+(?:-\S+\s+)*(?:/\*|~|\*/\*)", c))
        _danger_any = bool(re.search(r"(?i)\b(?:mkfs|dd\s+if=|shred\s|truncate\s+/|shutdown|reboot|poweroff|init\s+0)\b|:\s*\(\)\s*\{", c))
        _dotdot = bool(re.search(r"(?:\.\./|/\.\.)", c))
        if not raw_paths:
            if _target_bad or _wild_bad or _danger_any or _dotdot:
                return {"ok": False, "blocked": "shell_policy", "tool": "shell",
                        "err": "SHELL_POLICY_V1: destruktivna komanda nad korijenom/wildcardom je blokirana.",
                        "cmd": c[:200]}
            return None
        if outside or _target_bad or _wild_bad or _danger_any:
            return {"ok": False, "blocked": "shell_policy", "tool": "shell",
                    "err": "SHELL_POLICY_V1: destruktivna komanda van dozvoljenih rootova (%s). "
                           "Dozvoljeno: %s. Za namjerno: GAMA_ALLOW_DESTRUCTIVE=1." % (
                               ", ".join(outside[:3]) or "korijen/wildcard", ", ".join(roots[:4])),
                    "cmd": c[:200]}
        return None
    except Exception as e:
        # SHELL_POLICY_FAILCLOSED_V1: interni error ne smije biti allow.
        return {"ok": False, "blocked": "shell_policy_error", "tool": "shell",
                "err": "SHELL_POLICY_V1 internal error (fail-closed): %s" % str(e)[:120],
                "cmd": c[:200]}


def level_gate(name, level, mutating=(), mutating_shell=(), cmd="", env=None):
    """read_only blokira mutating/shell; workspace dodatno provjerava shell politiku."""
    try:
        lvl = level or resolve_level(env)
        n = str(name or "")
        if lvl == "full":
            return None
        if n in tuple(mutating_shell):
            sp = shell_policy(cmd, level=lvl, env=env)
            if sp:
                return sp
        if lvl == "read_only":
            if n in set(mutating) | set(mutating_shell):
                return {"ok": False, "blocked": "sandbox_level", "tool": n,
                        "err": "SANDBOX_LADDER: nivo 'read_only' ne dozvoljava '%s' (mijenja stanje). "
                               "Podigni GAMA_SANDBOX_LEVEL=workspace ili full." % n}
        return None
    except Exception as e:
        return {"ok": False, "blocked": "sandbox_level_error", "tool": str(name or ""),
                "err": "SANDBOX_LADDER internal error (fail-closed): %s" % str(e)[:120]}
