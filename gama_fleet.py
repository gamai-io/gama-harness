#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gama_fleet.py — SINGLE FLEET REGISTRY (GAMA_FLEET_V1).

For each node it knows: name, OS, hostname, Tailscale IP, LAN IP, user/access, role,
services, CLI and HOW IT IS CALLED (HC / SSH / bridge). No dependencies.

Usage:
  python3 gama_fleet.py          -> print table
  python3 gama_fleet.py info <name>
  python3 gama_fleet.py status   -> live who via Oracle bridge :7200
"""
import os
import sys
import json
import urllib.request


DAEMONS_FILE = os.environ.get("GAMA_DAEMONS_FILE", "/etc/gama-daemons.json")


def daemons(node=None):
    """Return the daemon registry (GAMA_DAEMONS_V1)."""
    try:
        import json as _j
        d = _j.load(open(DAEMONS_FILE, encoding="utf-8"))
    except Exception as e:
        return {"ok": False, "err": str(e)[:120]}
    if node:
        d = {node: d.get(node, [])}
    return {"ok": True, "nodes": d,
            "count": sum(len(v) for v in d.values())}


MOST = os.environ.get("GAMA_FLEET_MOST", "http://127.0.0.1:7200")

# Public release: fleet nodes are user-configured (no internal hosts).
FLEET = {}

NODES = list(FLEET.keys())
OFFLINE_NODES = [k for k, v in FLEET.items() if v.get("offline")]
ACTIVE_NODES = [k for k in FLEET if k not in OFFLINE_NODES]
WINDOWS = [k for k, v in FLEET.items() if "windows" in v["os"].lower()]
LINUX = [k for k, v in FLEET.items() if "linux" in v["os"].lower()]
ANDROID = [k for k, v in FLEET.items() if "android" in v["os"].lower()]
CONTROL = ["contabo", "oracle"]
WORKERS = ["crusoe-smoke", "crusoe-cpu1", "gama-lab-fra"]


def summary_text():
    lines = ["FLOTA (%d cvorova, %d offline). HC komanda na svakom: :7100; fan-out preko Oracle mosta %s/fleet ({\"cmd\":..,\"to\":..})."
             % (len(ACTIVE_NODES), len(OFFLINE_NODES), MOST)]
    for n, v in FLEET.items():
        tag = " [OFFLINE: %s]" % v.get("offline_reason") if v.get("offline") else ""
        lines.append("- %s = %s (%s) | rola: %s | zoves: %s%s"
                     % (n, v["host"], v["os"], v["role"], v["access"], tag))
    return "\n".join(lines)


def info(name):
    n = str(name or "").strip().lower()
    for k, v in FLEET.items():
        if n == k or n in (v.get("host", "").lower(), v.get("ts", "")):
            return {"ok": True, "ime": k, **v}
    return {"ok": False, "err": "nepoznat cvor: %s" % name, "cvorovi": NODES}


def status(timeout=30):
    try:
        tok = os.environ.get("GAMA_HC_TOKEN") or os.environ.get("GAMA_HARNESS_TOKEN") or ""
        if not tok:
            for p in ("/etc/gama-hc-token.env", "/etc/gama-harness.env"):
                try:
                    with open(p, encoding="utf-8", errors="ignore") as f:
                        for ln in f:
                            if ln.strip().startswith("GAMA_HC_TOKEN="):
                                tok = ln.split("=", 1)[1].strip().strip('"').strip("'")
                                break
                    if tok:
                        break
                except Exception:
                    pass
        hdrs = {"Content-Type": "application/json"}
        if tok:
            hdrs["X-Token"] = tok
        d = {}
        for base in ("http://127.0.0.1:7200", MOST):
            try:
                req = urllib.request.Request(base.rstrip("/") + "/fleet",
                                             data=json.dumps({"cmd": "who", "tok": tok}).encode(),
                                             headers=hdrs)
                d = json.loads(urllib.request.urlopen(req, timeout=timeout).read().decode())
                if d.get("results"):
                    break
            except Exception:
                continue
        res = d.get("results") or {}
        out = {}
        for k in NODES:
            meta = FLEET.get(k, {})
            if meta.get("offline"):
                out[k] = {"ok": False, "offline": True,
                          "err": meta.get("offline_reason", "offline"),
                          "host": meta.get("host"), "os": meta.get("os"),
                          "rola": meta.get("role")}
                continue
            v = res.get(k) or {}
            out[k] = {"ok": bool(v.get("ok")), "host": v.get("host"), "os": v.get("os"),
                      "rola": meta.get("role")}
        return {"ok": True,
                "online": sum(1 for k, x in out.items() if x["ok"] and k not in OFFLINE_NODES),
                "ukupno": len(ACTIVE_NODES), "offline": OFFLINE_NODES,
                "fails": d.get("fails") or [], "cvorovi": out}
    except Exception as e:
        return {"ok": False, "err": str(e)[:150]}


def main():
    a = sys.argv[1:]
    if not a:
        print(summary_text()); return
    if a[0] == "info" and len(a) > 1:
        print(json.dumps(info(a[1]), ensure_ascii=False, indent=1)); return
    if a[0] == "status":
        print(json.dumps(status(), ensure_ascii=False, indent=1)); return
    print(summary_text())


if __name__ == "__main__":
    main()
