#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gama_vnc.py — VNC LIVE layer: who has RFB :5900 and whether a websockify URL exists.

probe(node) -> {"node","ip","ok","vnc","port","family","ms"}
  TCP connect to :5900 (timeout 2 s); IPv4 then IPv6 fallback (remote1 listens
  only on [::]). "ok" = the probe itself was executed, "vnc" = port accepts a connection.

url(node) -> string or None
  Returns the novnc/websockify URL only if the local websockify is alive AND if
  the node is the actual target of that websockify (WS_TARGET). websockify has a fixed
  target at startup, so a URL must not be falsely offered for another node.

Usage:
  python3 gama_vnc.py list [--json]
  python3 gama_vnc.py grid [--json]
  python3 gama_vnc.py url <node> [--json]
"""
from __future__ import annotations

import argparse
import json
import os
import socket
import time
from concurrent.futures import ThreadPoolExecutor

NODES = {}

NODES6 = {}


def _load_ipv6_overrides():
    for item in os.environ.get("GAMA_VNC_IPV6", "").split(","):
        item = item.strip()
        if "=" in item:
            name, addr = item.split("=", 1)
            if name.strip():
                NODES6[name.strip().lower()] = addr.strip()


_load_ipv6_overrides()

VNC_PORT = 5900
TIMEOUT = 2.0
WS_HOST = os.environ.get("GAMA_VNC_WS_HOST", "127.0.0.1")
WS_PORT = int(os.environ.get("GAMA_VNC_WS_PORT", "6080"))
WS_TARGET = os.environ.get("GAMA_VNC_TARGET", "local").strip().lower()

WS_MAP = {}


def _load_ws_map():
    for item in os.environ.get("GAMA_VNC_WS_MAP", "").split(","):
        item = item.strip()
        if "=" not in item or ":" not in item.split("=", 1)[1]:
            continue
        name, hp = item.split("=", 1)
        host, port = hp.rsplit(":", 1)
        try:
            WS_MAP[name.strip().lower()] = (host.strip(), int(port))
        except ValueError:
            continue


_load_ws_map()


def _connect(ip, port, timeout, family):
    s = socket.socket(family, socket.SOCK_STREAM)
    s.settimeout(timeout)
    try:
        s.connect((ip, port))
        return True, None
    except OSError as exc:
        return False, str(exc)
    finally:
        s.close()


def probe(node, port=VNC_PORT, timeout=TIMEOUT):
    name = (node or "").strip().lower()
    started = time.monotonic()
    ip = NODES.get(name)
    ip6 = NODES6.get(name)
    if not ip and not ip6:
        return {"node": name, "ip": None, "ok": False, "vnc": False,
                "port": port, "family": None, "ms": 0, "err": "unknown node"}
    errors = []
    if ip:
        ok, err = _connect(ip, port, timeout, socket.AF_INET)
        if ok:
            return {"node": name, "ip": ip, "ok": True, "vnc": True,
                    "port": port, "family": "ipv4", "ms": _ms(started)}
        errors.append("ipv4: " + str(err))
    if ip6:
        ok, err = _connect(ip6, port, timeout, socket.AF_INET6)
        if ok:
            return {"node": name, "ip": ip6, "ok": True, "vnc": True,
                    "port": port, "family": "ipv6", "ms": _ms(started)}
        errors.append("ipv6: " + str(err))
    return {"node": name, "ip": ip or ip6, "ok": True, "vnc": False,
            "port": port, "family": None, "ms": _ms(started),
            "err": "; ".join(errors) or "no address"}


def _ms(started):
    return int((time.monotonic() - started) * 1000)


def _local_ws_alive():
    ok, err = _connect(WS_HOST, WS_PORT, TIMEOUT, socket.AF_INET)
    return ok, err


def url(node):
    name = (node or "").strip().lower()
    if name not in NODES:
        return None
    if name in WS_MAP:
        host, port = WS_MAP[name]
        alive, _ = _connect(host, port, TIMEOUT, socket.AF_INET)
        if not alive:
            return None
        return ("http://%s:%d/vnc.html?autoconnect=1&resize=scale&path=websockify"
                % (host, port))
    alive, _ = _local_ws_alive()
    if not alive:
        return None
    if name != WS_TARGET:
        return None
    return ("http://%s:%d/vnc.html?autoconnect=1&resize=scale&path=websockify"
            % (WS_HOST, WS_PORT))


def grid(nodes=None, timeout=TIMEOUT):
    names = list(nodes) if nodes else list(NODES.keys())
    with ThreadPoolExecutor(max_workers=min(8, max(1, len(names)))) as pool:
        results = list(pool.map(lambda n: probe(n, timeout=timeout), names))
    online = sum(1 for r in results if r["ok"])
    vnc = sum(1 for r in results if r["vnc"])
    return {"ok": online == len(results), "online": online, "total": len(results),
            "vnc": vnc, "nodes": results}


def _fmt(r):
    flag = "VNC" if r["vnc"] else "---"
    fam = r.get("family") or ""
    tail = "" if r.get("ok") else "  " + str(r.get("err") or "")
    return "%-14s %-16s %-4s %-5s %5dms%s" % (
        r["node"], r.get("ip") or "-", flag, fam, r.get("ms") or 0, tail)


def _parse_nodes(value):
    return [x.strip() for x in (value or "").split(",") if x.strip()] or None


def main(argv=None):
    ap = argparse.ArgumentParser(prog="gama_vnc")
    sub = ap.add_subparsers(dest="cmd", required=True)

    for name, helptext in (("list", "probe svih cvorova"), ("grid", "grid matrica")):
        p = sub.add_parser(name, help=helptext)
        p.add_argument("--nodes", default="")
        p.add_argument("--timeout", type=float, default=TIMEOUT)
        p.add_argument("--json", action="store_true")

    u = sub.add_parser("url", help="websockify URL za cvor")
    u.add_argument("node")
    u.add_argument("--json", action="store_true")

    a = ap.parse_args(argv)

    if a.cmd == "url":
        u_url = url(a.node)
        res = {"node": a.node.strip().lower(), "url": u_url,
               "ws_host": WS_HOST, "ws_port": WS_PORT, "ws_target": WS_TARGET}
        if a.json:
            print(json.dumps(res, ensure_ascii=False))
        elif u_url:
            print(u_url)
        else:
            print("nema URL-a: websockify na %s:%d nije ziv ili target nije %r"
                  % (WS_HOST, WS_PORT, a.node.strip().lower()))
        return 0 if u_url else 1

    r = grid(_parse_nodes(a.nodes), timeout=a.timeout)
    if a.json:
        print(json.dumps(r, ensure_ascii=False))
    else:
        for item in r["nodes"]:
            print(_fmt(item))
        print("vnc %d/%d, online %d/%d" % (r["vnc"], r["total"], r["online"], r["total"]))
    return 0 if r["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
