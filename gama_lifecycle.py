#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""LIFECYCLE upravljanje GAMA servisima (allowlist, bez shell=True).

Samo stdlib. Ne dira gama_harness.py i ne restartuje servis sam od sebe.
Dozvoljene su iskljucivo jedinice iz ALLOWED (uz alias i .service/.timer sufiks);
sve ostalo vraca {ok: False}. Komande idu direktno kroz systemctl (shell=False),
sa tvrdim timeoutom od 30 s. `--dry-run` samo ispise komandu koju bi pokrenuo.

Primjeri:
    python3 gama_lifecycle.py status gama-harness --json
    python3 gama_lifecycle.py restart harness --dry-run
    python3 gama_lifecycle.py logs gama-harness --lines 100
"""
from __future__ import annotations

import argparse
import json
import shlex
import subprocess
import sys

TIMEOUT = 30

# Kanonski naziv -> stvarna systemd jedinica.
ALLOWED = {
    "gama-harness": "gama-harness.service",
    "gama-opencode-web": "gama-opencode-web.service",
    "gama-fleet-most": "gama-fleet-most.service",
    "gama-health-watchdog.timer": "gama-health-watchdog.timer",
    "memory-forward": "memory-forward.service",
}

ALIASES = {
    "harness": "gama-harness",
    "opencode-web": "gama-opencode-web",
    "opencode": "gama-opencode-web",
    "fleet-most": "gama-fleet-most",
    "health-watchdog": "gama-health-watchdog.timer",
    "brain-forward": "memory-forward",
}

ACTIONS = ("status", "start", "stop", "restart", "logs")


def resolve(unit):
    """Vrati kanonski kljuc iz ALLOWED ili None ako jedinica nije dozvoljena."""
    if not isinstance(unit, str):
        return None
    u = unit.strip()
    if not u:
        return None
    u = ALIASES.get(u, u)
    if u in ALLOWED:
        return u
    for key, real in ALLOWED.items():
        if u == real:
            return key
    for suffix in (".service", ".timer"):
        if u.endswith(suffix) and u[: -len(suffix)] in ALLOWED:
            return u[: -len(suffix)]
    return None


def _run(cmd, dry_run=False):
    """Pokreni komandu bez shell-a. dry_run vraca opis bez izvrsavanja."""
    if dry_run:
        return {"ok": True, "dry_run": True, "cmd": list(cmd)}
    try:
        p = subprocess.run(
            cmd, shell=False, capture_output=True, text=True, timeout=TIMEOUT
        )
    except FileNotFoundError:
        return {"ok": False, "cmd": list(cmd), "err": "systemctl nije nadjen"}
    except subprocess.TimeoutExpired:
        return {"ok": False, "cmd": list(cmd), "err": "timeout %ds" % TIMEOUT}
    except Exception as e:  # noqa: BLE001 - svaka greska se vrati kao objekat
        return {"ok": False, "cmd": list(cmd), "err": str(e)}
    return {
        "ok": p.returncode == 0,
        "rc": p.returncode,
        "out": p.stdout or "",
        "errout": p.stderr or "",
        "cmd": list(cmd),
    }


def _parse_show(text):
    state, since = "unknown", ""
    for line in (text or "").splitlines():
        if "=" not in line:
            continue
        key, val = line.split("=", 1)
        key, val = key.strip(), val.strip()
        if key == "ActiveState":
            state = val or "unknown"
        elif key == "ActiveEnterTimestamp":
            since = val
    return state, since


def status(unit, dry_run=False):
    key = resolve(unit)
    if key is None:
        return {"ok": False, "unit": str(unit), "err": "unit nije u allowlisti"}
    cmd = ["systemctl", "show", ALLOWED[key],
           "-p", "ActiveState", "-p", "ActiveEnterTimestamp", "--no-pager"]
    if dry_run:
        return {"ok": True, "unit": key, "dry_run": True, "cmd": cmd}
    r = _run(cmd)
    if not r.get("ok"):
        return {
            "ok": False,
            "unit": key,
            "cmd": cmd,
            "err": r.get("err") or (r.get("errout") or "").strip() or "systemctl greska",
        }
    state, since = _parse_show(r.get("out"))
    return {
        "ok": True,
        "unit": key,
        "active": state == "active",
        "state": state,
        "since": since,
    }


def _action(verb, unit, dry_run=False):
    key = resolve(unit)
    if key is None:
        return {"ok": False, "unit": str(unit), "err": "unit nije u allowlisti"}
    cmd = ["systemctl", verb, ALLOWED[key]]
    if dry_run:
        return {"ok": True, "unit": key, "action": verb, "dry_run": True, "cmd": cmd}
    r = _run(cmd)
    res = {"ok": bool(r.get("ok")), "unit": key, "action": verb, "cmd": cmd,
           "rc": r.get("rc")}
    if not res["ok"]:
        res["err"] = r.get("err") or (r.get("errout") or "").strip() or "systemctl greska"
    return res


def start(unit, dry_run=False):
    return _action("start", unit, dry_run)


def stop(unit, dry_run=False):
    return _action("stop", unit, dry_run)


def restart(unit, dry_run=False):
    return _action("restart", unit, dry_run)


def logs(unit, lines=50, dry_run=False):
    key = resolve(unit)
    if key is None:
        return {"ok": False, "unit": str(unit), "err": "unit nije u allowlisti"}
    try:
        n = max(1, min(int(lines), 2000))
    except (TypeError, ValueError):
        n = 50
    cmd = ["systemctl", "status", ALLOWED[key], "-n", str(n), "--no-pager"]
    if dry_run:
        return {"ok": True, "unit": key, "dry_run": True, "cmd": cmd}
    r = _run(cmd)
    # systemctl status vraca 3 za neaktivnu jedinicu, a to nije greska citanja.
    ok = (not r.get("err")) and r.get("rc") in (0, 3)
    res = {"ok": bool(ok), "unit": key, "lines": n, "out": r.get("out") or "",
           "rc": r.get("rc"), "cmd": cmd}
    if not res["ok"]:
        res["err"] = r.get("err") or (r.get("errout") or "").strip() or "systemctl greska"
    return res


def all_status(dry_run=False):
    """[{unit, active, since}] za sve dozvoljene jedinice."""
    out = []
    for key in ALLOWED:
        s = status(key, dry_run=dry_run)
        out.append({
            "unit": key,
            "active": bool(s.get("active")),
            "since": s.get("since", ""),
        })
    return out


def _print(r, as_json):
    if as_json:
        print(json.dumps(r, ensure_ascii=False))
        return
    if r.get("dry_run"):
        print("DRY-RUN: " + shlex.join(r.get("cmd") or []))
        return
    if not r.get("ok"):
        print("%s: GRESKA: %s" % (r.get("unit", "?"), r.get("err", "nepoznato")))
        return
    if r.get("action"):
        print("%s: %s OK" % (r["unit"], r["action"]))
    elif "lines" in r:
        print(r.get("out", ""))
    else:
        print("%s: %s%s" % (
            r.get("unit", "?"),
            "active" if r.get("active") else "inactive",
            (" since " + r["since"]) if r.get("since") else "",
        ))


def main(argv=None):
    ap = argparse.ArgumentParser(
        prog="gama_lifecycle",
        description="GAMA lifecycle (allowlist systemd jedinica, bez shell=True)",
    )
    ap.add_argument("action", choices=list(ACTIONS))
    ap.add_argument("unit")
    ap.add_argument("--dry-run", action="store_true", help="samo ispisi komandu")
    ap.add_argument("--json", action="store_true", help="masinski izlaz")
    ap.add_argument("--lines", type=int, default=50, help="broj linija za logs")
    a = ap.parse_args(argv)

    if a.action == "status":
        r = status(a.unit, dry_run=a.dry_run)
    elif a.action == "logs":
        r = logs(a.unit, lines=a.lines, dry_run=a.dry_run)
    else:
        r = _action(a.action, a.unit, dry_run=a.dry_run)

    _print(r, a.json)
    return 0 if r.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
