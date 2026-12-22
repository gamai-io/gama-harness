#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gama_governor.py — JEDINSTVEN FLOTA/OPTERECENJE GUVERNER (GAMA_GOVERNOR_V1).

Jedan mali, samostalan modul (stdlib; `requests` samo ako postoji) koji SVI
pokretaci (harness, swarm, DAG, farma) koriste da izbjegnu zagusenje:
  - snapshot()      -> {nodes:{ime:{load,cpu,ram,...}}, pressure, ...}
  - cap_workers(want, floor=2) -> smanji broj radnika prema pritisku
  - pick_bulk()     -> izaberi bulk izvrsilac (vast_vllm ako je zdrav, inace lokalno/cloud)
  - healthy()       -> da li je guverner/sistem upotrebljiv (bez izuzetka)

Ne dira nijedan drugi fajl i NIKAD ne puca ako je fleet most nedostupan
(tada se koristi lokalni /proc fallback).

Env (sve opciono, imaju default):
  GAMA_GOV_BRIDGE            http://127.0.0.1:7200
  GAMA_GOV_BRIDGE_TIMEOUT    15    (sek; inventar moze potrajati zbog sporih cvorova)
  GAMA_GOV_TTL               5     (sek, kes snapshot-a)
  GAMA_GOV_WARN              0.60  (pritisak od kojeg se rezu radnici)
  GAMA_GOV_HIGH              0.80
  GAMA_GOV_CRIT              0.92
  GAMA_GOV_FLOOR             2     (minimalni dozvoljeni broj radnika)
  GAMA_GOV_VLLM_URL          http://127.0.0.1:18090/v1
  GAMA_GOV_VLLM_MODEL        Qwen/Qwen2.5-7B-Instruct-AWQ
  GAMA_GOV_VLLM_TIMEOUT      1.5   (sek, health probe)
  GAMA_GOV_LOCAL_URL         http://127.0.0.1:11434/v1
  GAMA_GOV_LOCAL_MODEL       qwen2.5:3b

Upotreba:
  python3 gama_governor.py            -> self-test (snapshot + cap_workers(12))
  python3 gama_governor.py --json     -> snapshot kao JSON
  python3 gama_governor.py --no-bridge-> bez mreze (samo lokalno)
"""

import os
import sys
import json
import time
import socket
import threading
import urllib.request

try:  # opciono
    import requests
except Exception:  # pragma: no cover
    requests = None

# ----------------------------------------------------------------------------
# Konfiguracija (env override)
# ----------------------------------------------------------------------------
BRIDGE = os.environ.get("GAMA_GOV_BRIDGE", "http://127.0.0.1:7200").rstrip("/")
BRIDGE_TIMEOUT = float(os.environ.get("GAMA_GOV_BRIDGE_TIMEOUT", "15"))
TTL = float(os.environ.get("GAMA_GOV_TTL", "5"))
WARN = float(os.environ.get("GAMA_GOV_WARN", "0.60"))
HIGH = float(os.environ.get("GAMA_GOV_HIGH", "0.80"))
CRIT = float(os.environ.get("GAMA_GOV_CRIT", "0.92"))
DEFAULT_FLOOR = int(os.environ.get("GAMA_GOV_FLOOR", "2"))
VLLM_URL = os.environ.get("GAMA_GOV_VLLM_URL", "http://127.0.0.1:18090/v1").rstrip("/")
VLLM_MODEL = os.environ.get("GAMA_GOV_VLLM_MODEL", "lumi-9b")
VLLM_TIMEOUT = float(os.environ.get("GAMA_GOV_VLLM_TIMEOUT", "1.5"))
LOCAL_URL = os.environ.get("GAMA_GOV_LOCAL_URL", "http://127.0.0.1:11434/v1").rstrip("/")
LOCAL_MODEL = os.environ.get("GAMA_GOV_LOCAL_MODEL", "qwen2.5:3b")

# hostname -> kanonsko ime cvora (fallback ako nema mosta)
HOSTNAME_TO_NODE = {}

_CPU_LOCK = threading.Lock()
_CPUSAMPLE = {"idle": 0.0, "total": 0.0}
_CACHE = {"ts": 0.0, "data": None}
_CACHE_LOCK = threading.Lock()


# ----------------------------------------------------------------------------
# Lokalni metrici (stdlib; /proc na Linuxu, graceful na drugim OS)
# ----------------------------------------------------------------------------
def _cpu_from_proc():
    """CPU% iz /proc/stat preko delte dva uzorka. None ako nema /proc."""
    try:
        with open("/proc/stat", "r") as f:
            first = f.readline().split()
        if not first or first[0] != "cpu":
            return None
        vals = [float(x) for x in first[1:]]
        idle = vals[3] + (vals[4] if len(vals) > 4 else 0.0)
        total = sum(vals)
        with _CPU_LOCK:
            prev_idle, prev_total = _CPUSAMPLE["idle"], _CPUSAMPLE["total"]
            _CPUSAMPLE["idle"], _CPUSAMPLE["total"] = idle, total
        dt, di = total - prev_total, idle - prev_idle
        if dt > 0:
            return max(0.0, min(100.0, (1.0 - di / dt) * 100.0))
    except Exception:
        pass
    return None


def _ram_from_proc():
    """(ram_pct, ram_free_gb, ram_total_gb) iz /proc/meminfo."""
    try:
        info = {}
        with open("/proc/meminfo", "r") as f:
            for line in f:
                k, _, v = line.partition(":")
                parts = v.strip().split()
                if parts:
                    info[k.strip()] = float(parts[0])
        total = info.get("MemTotal", 0.0)
        avail = info.get("MemAvailable", info.get("MemFree", 0.0))
        if total:
            return (total - avail) / total * 100.0, avail / 1048576.0, total / 1048576.0
    except Exception:
        pass
    return 0.0, 0.0, 0.0


def _local_snapshot():
    """{host, os, cores, load, cpu, ram, ram_free_gb, ram_total_gb} lokalnog cvora."""
    cores = os.cpu_count() or 1
    try:
        load = float(os.getloadavg()[0])
    except Exception:
        load = 0.0
    cpu = _cpu_from_proc()
    ram_pct, ram_free, ram_total = _ram_from_proc()
    if cpu is None or cpu <= 0.0:
        cpu = min(100.0, (load / cores) * 100.0)
    try:
        host = socket.gethostname()
    except Exception:
        host = "?"
    return {
        "host": host,
        "os": sys.platform,
        "cores": cores,
        "load": round(load, 3),
        "cpu": round(cpu, 1),
        "ram": round(ram_pct, 1),
        "ram_free_gb": round(ram_free, 1),
        "ram_total_gb": round(ram_total, 1),
    }


def _node_name_for_host(host):
    h = (host or "").lower()
    if h in HOSTNAME_TO_NODE:
        return HOSTNAME_TO_NODE[h]
    for k, v in HOSTNAME_TO_NODE.items():
        if h.startswith(k) or k.startswith(h):
            return v
    return None


# ----------------------------------------------------------------------------
# Fleet most
# ----------------------------------------------------------------------------
def _http_json(url, body, timeout):
    data = json.dumps(body).encode()
    headers = {"Content-Type": "application/json"}
    if requests is not None:
        r = requests.post(url, data=data, headers=headers, timeout=timeout)
        return r.json()
    req = urllib.request.Request(url, data=data, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode())


def _fetch_inventory(timeout=None):
    """results dict iz mosta ili None (nikad ne puca)."""
    try:
        d = _http_json(BRIDGE + "/fleet", {"cmd": "inventory"}, timeout or BRIDGE_TIMEOUT)
        res = d.get("results")
        return res if isinstance(res, dict) else None
    except Exception:
        return None


def _vllm_alive():
    """Kratki health probe Vast vLLM-a (nikad ne puca)."""
    try:
        url = VLLM_URL + "/models"
        if requests is not None:
            r = requests.get(url, timeout=VLLM_TIMEOUT)
            return bool(r.ok)
        with urllib.request.urlopen(url, timeout=VLLM_TIMEOUT) as resp:
            return 200 <= getattr(resp, "status", 200) < 300
    except Exception:
        return False


# ----------------------------------------------------------------------------
# Snapshot
# ----------------------------------------------------------------------------
def local_pressure(local=None):
    """0..1 koliko je LOKALNI cvor zauzet (max od load/cores, ram%, cpu%)."""
    m = local or _local_snapshot()
    cores = float(m.get("cores") or 1) or 1.0
    vals = [0.0]
    try:
        vals.append(float(m.get("load") or 0.0) / cores)
    except Exception:
        pass
    try:
        vals.append(float(m.get("ram") or 0.0) / 100.0)
    except Exception:
        pass
    try:
        vals.append(float(m.get("cpu") or 0.0) / 100.0)
    except Exception:
        pass
    return round(min(1.0, max(vals)), 3)


def snapshot(ttl=None, use_bridge=True):
    """Per-cvor {load,cpu,ram} + lokalni pressure. Kesirano TTL sekundi."""
    now = time.time()
    with _CACHE_LOCK:
        if _CACHE["data"] is not None and (now - _CACHE["ts"]) < float(ttl if ttl is not None else TTL):
            return _CACHE["data"]

    local = _local_snapshot()
    nodes = {}
    bridge_ok = False

    if use_bridge:
        inv = _fetch_inventory()
        if inv:
            bridge_ok = True
            for name, d in inv.items():
                if not isinstance(d, dict):
                    continue
                cores = d.get("cores")
                nodes[name] = {
                    "ok": bool(d.get("ok", True)),
                    "host": d.get("host") or name,
                    "os": d.get("os"),
                    "cores": cores,
                    "load": None,          # inventar ne salje load
                    "cpu": None,           # ni CPU% (samo za lokalni cvor znamo)
                    "ram": None,
                    "ram_total_gb": d.get("ram_gb"),
                    "src": "bridge",
                }

    # lokalni cvor: uvijek tacni load/cpu/ram
    lname = _node_name_for_host(local["host"]) or "local"
    lnode = nodes.get(lname, {})
    lnode.update({
        "ok": True,
        "host": local["host"],
        "os": local.get("os"),
        "cores": local["cores"],
        "load": local["load"],
        "cpu": local["cpu"],
        "ram": local["ram"],
        "ram_total_gb": local["ram_total_gb"],
        "src": "local",
    })
    nodes[lname] = lnode

    pressure = local_pressure(local)
    data = {
        "ok": True,
        "bridge": bridge_ok,
        "local_node": lname,
        "local": local,
        "nodes": nodes,
        "pressure": pressure,
        "ts": int(time.time()),
    }
    with _CACHE_LOCK:
        _CACHE["ts"] = time.time()
        _CACHE["data"] = data
    return data


# ----------------------------------------------------------------------------
# Odluke guvernera
# ----------------------------------------------------------------------------
def cap_workers(want, floor=None, with_reason=False):
    """Smanji `want` radnika prema lokalnom pritisku. Vraca int (ili dict).

    WARN<=p<HIGH  -> ~60% | HIGH<=p<CRIT -> ~35% | p>=CRIT -> floor.
    Nikad manje od `floor`, nikad vise od `want`.
    """
    floor = DEFAULT_FLOOR if floor is None else int(floor)
    try:
        want = int(want)
    except Exception:
        want = 0
    want = max(0, want)
    if want <= floor:
        out = want if with_reason else want
        return {"capped": out, "want": want, "pressure": snapshot()["pressure"],
                "level": "low", "floor": floor} if with_reason else out

    p = snapshot()["pressure"]
    if p >= CRIT:
        capped, level = floor, "crit"
    elif p >= HIGH:
        capped, level = max(floor, int(round(want * 0.35))), "high"
    elif p >= WARN:
        capped, level = max(floor, int(round(want * 0.60))), "warn"
    else:
        capped, level = want, "ok"
    capped = max(floor, min(want, capped))
    if with_reason:
        return {"capped": capped, "want": want, "pressure": p, "level": level, "floor": floor}
    return capped


def pick_bulk(probe=True):
    """Izaberi bulk izvrsilac: vast_vllm (ako je zdrav) > lokalno > cloud."""
    snap = snapshot()
    vast = snap["nodes"].get("vast")
    vast_up = bool(vast and vast.get("ok"))
    if vast_up and (not probe or _vllm_alive()):
        return {"ok": True, "target": "vast_vllm", "url": VLLM_URL,
                "model": VLLM_MODEL, "pressure": snap["pressure"]}
    # Vast nije up: lokalno ako kontrolni sloj nije pod pritiskom
    if snap["pressure"] < HIGH:
        return {"ok": True, "target": "local", "url": LOCAL_URL,
                "model": LOCAL_MODEL, "pressure": snap["pressure"]}
    return {"ok": True, "target": "cloud", "url": None,
            "model": None, "pressure": snap["pressure"]}


def healthy(detail=False):
    """Da li je sistem upotrebljiv (bez izuzetka). bool, ili dict ako detail=True."""
    try:
        snap = snapshot()
        p = snap["pressure"]
        d = {
            "ok": p < CRIT,
            "pressure": p,
            "bridge": snap["bridge"],
            "local_node": snap["local_node"],
            "nodes": len(snap["nodes"]),
            "level": ("crit" if p >= CRIT else "high" if p >= HIGH
                      else "warn" if p >= WARN else "ok"),
        }
        return d if detail else bool(d["ok"])
    except Exception as e:  # apsolutno nikad ne pucaj
        if detail:
            return {"ok": False, "err": str(e)[:150]}
        return False


# ----------------------------------------------------------------------------
# Self-test / CLI
# ----------------------------------------------------------------------------
def _main():
    args = sys.argv[1:]
    use_bridge = "--no-bridge" not in args
    if "--json" in args:
        print(json.dumps(snapshot(use_bridge=use_bridge), ensure_ascii=False, indent=1))
        return
    snap = snapshot(use_bridge=use_bridge)
    print("=== GAMA_GOVERNOR_V1 self-test ===")
    print("bridge=%s  local_node=%s  pressure=%.3f  healthy=%s"
          % (snap["bridge"], snap["local_node"], snap["pressure"], healthy()))
    print("nodes (%d):" % len(snap["nodes"]))
    for name, n in sorted(snap["nodes"].items()):
        print("  - %-9s ok=%-5s load=%-6s cpu=%-6s ram=%-6s cores=%s src=%s"
              % (name, n.get("ok"), n.get("load"), n.get("cpu"),
                 n.get("ram"), n.get("cores"), n.get("src")))
    print("cap_workers(12) =", cap_workers(12))
    print("cap_workers(12) detail =", json.dumps(cap_workers(12, with_reason=True), ensure_ascii=False))
    print("pick_bulk() =", json.dumps(pick_bulk(), ensure_ascii=False))


if __name__ == "__main__":
    _main()
