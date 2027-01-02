# -*- coding: utf-8 -*-
"""GAMA Resources (GAMA_RESOURCES_V1 / RESOURCE_ROUTE_V1 / CPU_RAM_ROUTE_V1 / CONTROL_PLANE_V1 helper).

Smart scheduling by FREE resources ("like a bullet" - without blocking).

CONTROL_PLANE_V1 (07.10.2026) — scheduling policy:
- localnode + remote1 = CONTROL LAYER (harness, bot, gateway, engine, WAIS) -> preserved,
  NOT loaded with heavy/bulk work (threshold ~55-60%).
- Vast = WORKER/GPU layer -> ALL heavy/bulk/parallel work goes THERE (while within limits).

- snapshot(ttl)      -> cached dict with localnode + Vast vLLM/GPU/RAM + remote1 engine/load state.
- pick_bulk()        -> ALWAYS Vast vLLM (worker); local (localnode) ONLY if Vast is unavailable.
- pressure()         -> 0..1 how busy localnode is (load/cores, cpu, ram).
- local_capacity()   -> how many MORE local CPU tasks (max 2, and 0 when control layer is busy).
- hotness()          -> executor priority: vast_vllm > cloud > ollama_local > cpu_workers.
- local_workers()    -> local CPU workers (tmux opencode inbox) + load.
- local_dispatch()   -> send task to least loaded local worker (small tasks only).

Hard guarantee: snapshot() NEVER blocks longer than HARD_DEADLINE (default 2s) -
probes run in parallel (threads) and are collected until the deadline; result is cached for `ttl` seconds.
No mandatory dependencies: requests is optional, psutil is optional (/proc fallback).
"""
import importlib
import os
import sys
import time
import glob
import json
import socket
import threading

_OPT_UNSET = object()
_requests_cache = _OPT_UNSET
_psutil_cache = _OPT_UNSET
_OPT_LOCK = threading.RLock()


def _resolve_optional(attr, cache_key, modname, prime=None):
    """Lazily import/cache optional dependency. No eager import at module load."""
    g = globals()
    if attr in g:  # explicit override (tests/back-compat: gama_resources.requests = ...)
        return g[attr]
    cached = g[cache_key]
    if cached is not _OPT_UNSET:
        if cached is not None:
            return cached
        if sys.modules.get(modname) is None:
            return None
    with _OPT_LOCK:
        if attr in g:
            return g[attr]
        cached = g[cache_key]
        if cached is not _OPT_UNSET and cached is not None:
            return cached
        mod = None
        if cached is None:
            injected = sys.modules.get(modname)
            if injected is not None:
                mod = injected
        if mod is None:
            try:
                mod = importlib.import_module(modname)
            except Exception:
                mod = None
        if mod is not None and prime is not None:
            try:
                prime(mod)
            except Exception:
                pass
        g[cache_key] = mod
        return mod


def _requests_mod():
    return _resolve_optional("requests", "_requests_cache", "requests")


def _psutil_mod():
    return _resolve_optional("psutil", "_psutil_cache", "psutil",
                             prime=lambda m: m.cpu_percent(interval=None))


def __getattr__(name):
    if name == "requests":
        return _requests_mod()
    if name == "psutil":
        return _psutil_mod()
    raise AttributeError("module %r has no attribute %r" % (__name__, name))

# --- konfiguracija (env override) ---
VLLM_URL = os.environ.get("GAMA_VLLM_URL", "http://127.0.0.1:18090").rstrip("/")
VLLM_MODEL = os.environ.get("GAMA_VLLM_MODEL", "Qwen/Qwen2.5-7B-Instruct-AWQ")
OLLAMA_URL = os.environ.get("GAMA_OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")
OLLAMA_MODEL = os.environ.get("GAMA_OLLAMA_MODEL", "qwen2.5:3b")
MOTOR_URL = os.environ.get("GAMA_MOTOR_URL", "http://127.0.0.1:8000").rstrip("/")
LOCAL_WORKERS_GLOB = os.environ.get("GAMA_LOCAL_WORKERS_GLOB", "/tmp/gama_max/f_*")
LOCAL_TASK_RAM_GB = float(os.environ.get("GAMA_LOCAL_TASK_RAM_GB", "0.6"))  # gruba procjena po zadatku

PROBE_TIMEOUT = float(os.environ.get("GAMA_PROBE_TIMEOUT", "2"))       # po probe
HARD_DEADLINE = float(os.environ.get("GAMA_SNAPSHOT_DEADLINE", "2"))
DEFAULT_TTL = float(os.environ.get("GAMA_RESOURCES_TTL", "5"))

# OVERLOAD_GUARD_V1 / CONTROL_PLANE_V1 (07.10.2026): pragovi + HC cvorovi za GPU/load.
# KONTROLNI SLOJ (localnode/remote1) se cuva; Vast (radnik) se iskoristava.
CP_PRESSURE = float(os.environ.get("GAMA_CP_PRESSURE", "0.6"))     # localnode pressure (kontrolni sloj)
CP_RAM_PCT = float(os.environ.get("GAMA_CP_RAM", "75"))            # localnode RAM % (kontrolni sloj)
CP_CPU_PCT = float(os.environ.get("GAMA_CP_CPU", "70"))            # localnode CPU % (kontrolni sloj)
remote1_LOAD_FRAC = float(os.environ.get("GAMA_remote1_LOAD_FRAC", "0.7"))  # remote1: load1 > 0.7*nproc
WORKER_GPU_PCT = float(os.environ.get("GAMA_WORKER_GPU", "90"))    # Vast GPU util %
WORKER_VRAM_PCT = float(os.environ.get("GAMA_WORKER_VRAM", "92"))  # Vast VRAM %
WORKER_RAM_PCT = float(os.environ.get("GAMA_WORKER_RAM", "90"))    # Vast RAM %
OVERLOAD_HARD_WORKERS = int(os.environ.get("GAMA_OVERLOAD_WORKERS", "2"))    # cap radnika pod opterecenjem
LOCAL_MAX_WORKERS = int(os.environ.get("GAMA_LOCAL_MAX_WORKERS", "2"))        # max lokalnih (localnode) radnika
VAST_HC = os.environ.get("GAMA_VAST_HC", "127.0.0.1:7148")
remote1_HC = os.environ.get("GAMA_remote1_HC", "127.0.0.1:7100")
HC_TIMEOUT = float(os.environ.get("GAMA_HC_TIMEOUT", "2"))

# CPU_RAM_ROUTE_V1: uzorak za /proc/stat (delta CPU%)
_CPUSAMPLE = {"ts": 0.0, "idle": 0.0, "total": 0.0}
_CPU_LOCK = threading.Lock()
_CACHE = {"ts": 0.0, "data": None}
_CACHE_LOCK = threading.Lock()
_INFLIGHT = threading.Lock()


def _cpu_from_proc():
    """CPU% from /proc/stat via delta of two consecutive samples (non-blocking)."""
    try:
        with open("/proc/stat", "r") as f:
            first = f.readline().split()
        if not first or first[0] != "cpu":
            return None
        vals = [float(x) for x in first[1:]]
        idle = vals[3] + (vals[4] if len(vals) > 4 else 0.0)
        total = sum(vals)
        with _CPU_LOCK:
            prev_idle = _CPUSAMPLE["idle"]
            prev_total = _CPUSAMPLE["total"]
            _CPUSAMPLE["idle"] = idle
            _CPUSAMPLE["total"] = total
            _CPUSAMPLE["ts"] = time.time()
        dt = total - prev_total
        di = idle - prev_idle
        if dt > 0:
            return max(0.0, min(100.0, (1.0 - di / dt) * 100.0))
    except Exception:
        pass
    return None


def _ram_from_proc():
    """(ram_pct, free_gb, total_gb) iz /proc/meminfo."""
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


def _metrics():
    cores = os.cpu_count() or 1
    try:
        load = float(os.getloadavg()[0])
    except Exception:
        load = 0.0
    cpu_pct = None
    ram_pct = None
    ram_free_gb = 0.0
    ram_total_gb = 0.0
    _ps = _psutil_mod()
    if _ps is not None:
        try:
            cpu_pct = float(_ps.cpu_percent(interval=None))
        except Exception:
            cpu_pct = None
        try:
            vm = _ps.virtual_memory()
            ram_pct = float(vm.percent)
            ram_free_gb = float(vm.available) / 1073741824.0
            ram_total_gb = float(vm.total) / 1073741824.0
        except Exception:
            pass
    if ram_pct is None or ram_total_gb <= 0.0:
        _rp, _rf, _rt = _ram_from_proc()
        if ram_pct is None:
            ram_pct = _rp
        if ram_total_gb <= 0.0:
            ram_free_gb = _rf
            ram_total_gb = _rt
    # CPU_RAM_ROUTE_V1: pravi CPU% iz /proc/stat delte, tek onda load aproksimacija
    if cpu_pct is None or cpu_pct <= 0.0:
        cpu_pct = _cpu_from_proc()
    if cpu_pct is None or cpu_pct <= 0.0:
        cpu_pct = min(100.0, (load / cores) * 100.0)
    return {
        "load": round(load, 3),
        "cpu_pct": round(cpu_pct, 1),
        "ram_pct": round(ram_pct, 1),
        "ram_free_gb": round(ram_free_gb, 2),
        "ram_total_gb": round(ram_total_gb, 2),
        "cores": int(cores),
        "nproc": int(cores),
    }


def _probe(url):
    """GET url -> (ok, ms). Nikad ne baca; timeout PROBE_TIMEOUT."""
    t0 = time.time()
    try:
        _rq = _requests_mod()
        if _rq is not None:
            r = _rq.get(url, timeout=PROBE_TIMEOUT)
            ok = 200 <= int(r.status_code) < 400
        else:
            import urllib.request
            with urllib.request.urlopen(url, timeout=PROBE_TIMEOUT) as r:
                ok = 200 <= int(getattr(r, "status", 200)) < 400
        return ok, round((time.time() - t0) * 1000.0, 1)
    except Exception:
        return False, round((time.time() - t0) * 1000.0, 1)


def _hc_token():
    """OVERLOAD_GUARD_V1: HC token from env or harness.json (no hardcoding)."""
    try:
        import sys as _sys
        _sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import gama_secrets as _gs
        _gs.ensure_loaded()
    except Exception:
        pass
    t = os.environ.get("GAMA_HC_TOKEN") or os.environ.get("GAMA_HARNESS_TOKEN")
    if t:
        return t
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "harness.json"), "r") as f:
            return str((json.load(f) or {}).get("hc_tok") or "")
    except Exception:
        return ""


def _hc_call(hostport, cmd, timeout=None):
    """OVERLOAD_GUARD_V1: jedan TCP JSON-line poziv HC daemonu (nikad ne baca)."""
    timeout = HC_TIMEOUT if timeout is None else float(timeout)
    hp = str(hostport or "").split(":")
    if len(hp) != 2:
        return None
    try:
        s = socket.create_connection((hp[0], int(hp[1])), timeout=timeout)
    except Exception:
        return None
    try:
        s.settimeout(timeout)
        s.sendall((json.dumps({"cmd": str(cmd or ""), "tok": _hc_token()}) + "\n").encode("utf-8"))
        buf, t0 = b"", time.time()
        while (time.time() - t0) < timeout:
            chunk = s.recv(4096)
            if not chunk:
                break
            buf += chunk
            if b"\n" in buf:
                break
        line = buf.split(b"\n", 1)[0].decode("utf-8", "replace").strip()
        return json.loads(line) if line else None
    except Exception:
        return None
    finally:
        try:
            s.close()
        except Exception:
            pass


def _vast_gpu():
    """OVERLOAD_GUARD_V1 / CONTROL_PLANE_V1: Vast GPU util + VRAM% + RAM% (HC shell), cached in snapshot.

    Vast is the WORKER: we monitor GPU util, VRAM and RAM so we don't exceed limits (GPU<=90, VRAM<=92, RAM<=90).
    """
    out = {"ok": False, "gpu_ok": False, "ram_ok": False}
    r = _hc_call(VAST_HC, "shell nvidia-smi --query-gpu=utilization.gpu,memory.used,memory.total --format=csv,noheader,nounits")
    if isinstance(r, dict) and r.get("ok"):
        try:
            parts = [p.strip() for p in str(r.get("out") or "").splitlines()[0].split(",")]
            gu, used, total = float(parts[0]), float(parts[1]), float(parts[2])
            out.update({"gpu_ok": True, "gpu_util": round(gu, 1), "vram_used_mb": int(used),
                        "vram_total_mb": int(total),
                        "vram_pct": round(used / total * 100.0, 1) if total else 0.0})
        except Exception:
            pass
    rf = _hc_call(VAST_HC, "shell free -m")
    if isinstance(rf, dict) and rf.get("ok"):
        try:
            for ln in str(rf.get("out") or "").splitlines():
                if ln.strip().startswith("Mem:"):
                    f = ln.split()
                    tot, used = float(f[1]), float(f[2])
                    if tot:
                        out.update({"ram_ok": True, "ram_pct": round(used / tot * 100.0, 1),
                                    "ram_used_mb": int(used), "ram_total_mb": int(tot)})
                    break
        except Exception:
            pass
    out["ok"] = bool(out.get("gpu_ok") or out.get("ram_ok"))
    return out


def _remote1_load():
    """OVERLOAD_GUARD_V1 / CONTROL_PLANE_V1: remote1 load + nproc (control layer) via HC shell."""
    r = _hc_call(remote1_HC, "shell cat /proc/loadavg")
    if not isinstance(r, dict) or not r.get("ok"):
        return {"ok": False}
    try:
        n = str(r.get("out") or "").split()
        out = {"ok": True, "load1": float(n[0]), "load5": float(n[1])}
    except Exception:
        return {"ok": False}
    rn = _hc_call(remote1_HC, "shell nproc")
    if isinstance(rn, dict) and rn.get("ok"):
        try:
            out["nproc"] = int(str(rn.get("out") or "").strip().split()[0])
        except Exception:
            pass
    return out


def _probe_all(deadline):
    """In parallel try all endpoints + Vast GPU + remote1 load; return ({name:(ok,ms)}, {extra})."""
    import concurrent.futures as _cf
    out = {"vllm": (False, 0.0), "ollama": (False, 0.0), "motor": (False, 0.0)}
    extra = {"vast_gpu": {"ok": False}, "remote1": {"ok": False}}
    ex = _cf.ThreadPoolExecutor(max_workers=5)
    try:
        fs = {
            "vllm": ex.submit(_probe, VLLM_URL + "/v1/models"),
            "ollama": ex.submit(_probe, OLLAMA_URL + "/api/tags"),
            "motor": ex.submit(_probe, MOTOR_URL + "/health"),
            "vast_gpu": ex.submit(_vast_gpu),
            "remote1": ex.submit(_remote1_load),
        }
        remaining = deadline - time.time()
        if remaining > 0:
            _cf.wait(list(fs.values()), timeout=remaining)
        for name, f in fs.items():
            if not f.done():
                continue
            try:
                res = f.result()
            except Exception:
                res = None
            if name in out:
                out[name] = res if isinstance(res, tuple) else (False, 0.0)
            else:
                extra[name] = res if isinstance(res, dict) else {"ok": False}
    finally:
        try:
            ex.shutdown(wait=False, cancel_futures=True)
        except Exception:
            pass
    return out, extra


def _pressure_of(data):
    c = data.get("localnode") or {}
    cores = float(c.get("cores") or 1) or 1.0
    vals = [0.0]
    try:
        vals.append(float(c.get("load") or 0.0) / cores)
    except Exception:
        pass
    try:
        vals.append(float(c.get("ram_pct") or 0.0) / 100.0)
    except Exception:
        pass
    try:
        vals.append(float(c.get("cpu_pct") or 0.0) / 100.0)
    except Exception:
        pass
    return round(min(1.0, max(vals)), 3)


def snapshot(ttl=DEFAULT_TTL):
    """Kesiran snapshot resursa. Blokira <= HARD_DEADLINE sekundi."""
    now = time.time()
    with _CACHE_LOCK:
        if _CACHE["data"] is not None and (now - _CACHE["ts"]) < float(ttl):
            return _CACHE["data"]

    # sprijeci "stampedo" (vise niti odjednom pravi snapshot)
    got = False
    _INFLIGHT.acquire()
    try:
        with _CACHE_LOCK:
            if _CACHE["data"] is not None and (time.time() - _CACHE["ts"]) < float(ttl):
                return _CACHE["data"]
        deadline = time.time() + HARD_DEADLINE
        metr = _metrics()
        probes, extra = _probe_all(deadline)
        data = {
            "localnode": metr,
            "vast_vllm": {"ok": bool(probes["vllm"][0]), "ms": probes["vllm"][1]},
            "vast_motor": {"ok": bool(probes["motor"][0]), "ms": probes["motor"][1]},
            "remote1_motor": {"ok": bool(probes["motor"][0])},  # backward-compat alias
            "ollama": {"ok": bool(probes["ollama"][0])},
            "vast_gpu": extra.get("vast_gpu") or {"ok": False},
            "remote1": extra.get("remote1") or {"ok": False},
        }
        data["pressure"] = _pressure_of(data)
        data["local_capacity"] = local_capacity(metr)
        data["ts"] = int(time.time())
        with _CACHE_LOCK:
            _CACHE["ts"] = time.time()
            _CACHE["data"] = data
        got = True
        return data
    finally:
        _INFLIGHT.release()
        if not got:
            with _CACHE_LOCK:
                if _CACHE["data"] is not None:
                    return _CACHE["data"]


def local_capacity(metr=None):
    """CONTROL_PLANE_V1: how many MORE local (localnode) CPU tasks can be accepted.

    Control layer is preserved -> max LOCAL_MAX_WORKERS (default 2) and ONLY for small tasks.
    If control layer is busy (RAM>75% or CPU>70% or pressure>0.6) -> 0.
    Returns int (0 = full/don't use local).
    """
    m = metr if isinstance(metr, dict) and metr else _metrics()
    nproc = int(m.get("nproc") or m.get("cores") or 1) or 1
    load = float(m.get("load") or 0.0)
    free_gb = float(m.get("ram_free_gb") or 0.0)
    ram_pct = float(m.get("ram_pct") or 0.0)
    cpu_pct = float(m.get("cpu_pct") or 0.0)
    # kontrolni sloj zauzet -> ne dodaji lokalni posao
    if ram_pct >= CP_RAM_PCT or cpu_pct >= CP_CPU_PCT or (load / nproc) > CP_PRESSURE:
        return 0
    by_load = int(2 * nproc - load)                 # headroom do 2x oversubscribe
    by_ram = int(free_gb / LOCAL_TASK_RAM_GB) if LOCAL_TASK_RAM_GB > 0 else LOCAL_MAX_WORKERS
    return max(0, min(LOCAL_MAX_WORKERS, by_load, by_ram))


def hotness():
    """CONTROL_PLANE_V1: executor priority (hot -> cold), fixed order.

    Order is ALWAYS: vast_vllm (worker, heavy/bulk) > cloud > ollama_local > cpu_workers.
    Control layer (localnode) is NOT pushed forward; local is only a fallback.
    Returns list of dicts [{name, score, ok, capacity}] sorted (best first).
    """
    s = snapshot()
    cap = int(s.get("local_capacity") or 0)
    vt = s.get("vast_vllm") or {}
    ol = s.get("ollama") or {}
    vt_ok = bool(vt.get("ok"))
    ol_ok = bool(ol.get("ok"))
    score = {"vast_vllm": 0.90, "cloud": 0.60, "ollama_local": 0.35, "cpu_workers": 0.20}
    if not vt_ok:
        score["vast_vllm"] -= 0.80
    if not ol_ok:
        score["ollama_local"] -= 0.50
    if cap <= 0:
        score["cpu_workers"] -= 0.40
    okmap = {"vast_vllm": vt_ok, "ollama_local": ol_ok, "cpu_workers": cap > 0, "cloud": True}
    out = [{"name": k, "score": round(score[k], 3), "ok": okmap[k],
            "capacity": (cap if k == "cpu_workers" else 0)} for k in score]
    out.sort(key=lambda x: -x["score"])
    return out


def pick_bulk(local_first=None):
    """CONTROL_PLANE_V1: bulk text provider.

    ALWAYS prefer Vast vLLM (worker; heavy/bulk/parallel goes there). Local (localnode
    ollama) is used ONLY if Vast is unavailable (fallback). `local_first` is kept
    for compatibility but is IGNORED (no more 'local when free').
    """
    s = snapshot()
    if s.get("vast_vllm", {}).get("ok"):
        return {"base": VLLM_URL + "/v1", "model": VLLM_MODEL, "name": "vast_vllm"}
    if s.get("ollama", {}).get("ok"):
        return {"base": OLLAMA_URL + "/v1", "model": OLLAMA_MODEL, "name": "ollama"}
    return None


def _num_file(p):
    try:
        with open(p, "r") as f:
            d = "".join(ch for ch in f.read() if ch.isdigit())
        return int(d or 0)
    except Exception:
        return 0


def local_workers():
    """CPU_RAM_ROUTE_V1: local CPU workers (tmux opencode inbox) + load.

    Returns [{name, dir, waiting, model}] only for live ones (pos <= inbox). Stale (pos>inbox) are skipped.
    """
    out = []
    for d in sorted(glob.glob(LOCAL_WORKERS_GLOB)):
        if not os.path.isdir(d):
            continue
        pos = _num_file(os.path.join(d, "pos"))
        try:
            with open(os.path.join(d, "inbox"), "r") as f:
                lin = sum(1 for _ in f)
        except Exception:
            lin = pos
        if pos > lin:
            continue
        model = ""
        try:
            with open(os.path.join(d, "model"), "r") as f:
                model = f.read().strip()
        except Exception:
            pass
        out.append({"name": os.path.basename(d), "dir": d,
                    "waiting": max(0, lin - pos), "model": model})
    return out


def local_dispatch(text):
    """CPU_RAM_ROUTE_V1: send task to least loaded local CPU worker.

    Returns {ok, worker, waiting} or {ok:False, err}. If there is no local capacity
    (local_capacity()==0) it does NOT send (so as not to choke the CPU).
    """
    if local_capacity() <= 0:
        return {"ok": False, "err": "lokalni CPU pun (capacity=0)"}
    ws = local_workers()
    if not ws:
        return {"ok": False, "err": "nema lokalnih CPU radnika"}
    ws.sort(key=lambda w: (w["waiting"], w["name"]))
    w = ws[0]
    try:
        with open(os.path.join(w["dir"], "inbox"), "a") as f:
            f.write((text or "").strip() + "\n")
    except Exception as e:
        return {"ok": False, "err": str(e)[:120]}
    return {"ok": True, "worker": w["name"], "waiting": w["waiting"] + 1}


def overloaded(fresh=False, scope="all"):
    """CONTROL_PLANE_V1: whether the system is overloaded (control layer + worker).

    scope:
      "all"     -> localnode + remote1 + Vast (default; global protection)
      "control" -> control layer only (localnode + remote1)
      "vast"    -> worker only (Vast GPU/VRAM/RAM)
    Thresholds (control layer is preserved, worker is utilized):
      localnode: pressure>0.6 OR RAM>75% OR CPU>70%
      remote1 : load1 > 0.7*nproc
      Vast   : GPU util>90% OR VRAM>92% OR RAM>90%
    fresh=True skips cache (ttl=0). Returns {"over": bool, "why": [reasons]}.
    """
    scope = str(scope or "all").lower()
    s = snapshot(ttl=(0 if fresh else DEFAULT_TTL))
    why = []
    want_control = scope in ("all", "control", "localnode", "remote1")
    want_vast = scope in ("all", "vast")
    if want_control:
        c = s.get("localnode") or {}
        try:
            p = float(s.get("pressure") or 0.0)
            if p > CP_PRESSURE:
                why.append("localnode pressure %.2f>%.2f" % (p, CP_PRESSURE))
            rp = float(c.get("ram_pct") or 0.0)
            if rp > CP_RAM_PCT:
                why.append("localnode RAM %.1f%%>%.0f%%" % (rp, CP_RAM_PCT))
            cp = float(c.get("cpu_pct") or 0.0)
            if cp > CP_CPU_PCT:
                why.append("localnode CPU %.1f%%>%.0f%%" % (cp, CP_CPU_PCT))
        except Exception:
            pass
        o = s.get("remote1") or {}
        try:
            if o.get("ok"):
                nproc = float(o.get("nproc") or 0) or 1.0
                l1 = float(o.get("load1") or 0.0)
                lim = remote1_LOAD_FRAC * nproc
                if l1 > lim:
                    why.append("remote1 load %.2f>%.2f (%.0f%%)" % (l1, lim, remote1_LOAD_FRAC * 100))
        except Exception:
            pass
    if want_vast:
        g = s.get("vast_gpu") or {}
        try:
            if g.get("ok"):
                vp = float(g.get("vram_pct") or 0.0)
                gu = float(g.get("gpu_util") or 0.0)
                gr = float(g.get("ram_pct") or 0.0) if g.get("ram_ok") else 0.0
                if vp > WORKER_VRAM_PCT:
                    why.append("vast VRAM %.1f%%>%.0f%%" % (vp, WORKER_VRAM_PCT))
                if gu > WORKER_GPU_PCT:
                    why.append("vast GPU util %.1f%%>%.0f%%" % (gu, WORKER_GPU_PCT))
                if gr > WORKER_RAM_PCT:
                    why.append("vast RAM %.1f%%>%.0f%%" % (gr, WORKER_RAM_PCT))
        except Exception:
            pass
    return {"over": bool(why), "why": why, "scope": scope}


def guard_wait(max_wait=10):
    """OVERLOAD_GUARD_V1: if overloaded, wait (sleep) up to max_wait seconds.

    Returns True if it is ok in the end (not overloaded), False if still overloaded.
    """
    max_wait = max(0.0, float(max_wait or 0))
    t0 = time.time()
    st = overloaded(fresh=True)
    if not st["over"]:
        return True
    while (time.time() - t0) < max_wait:
        time.sleep(min(1.0, max_wait))
        st = overloaded(fresh=True)
        if not st["over"]:
            return True
    return False


def cap_workers(n, wait=0, hard=None):
    """OVERLOAD_GUARD_V1: allowed number of parallel workers.

    If the system is overloaded -> min(n, hard, GAMA_OVERLOAD_WORKERS default 2).
    wait>0 -> first guard_wait(wait). Returns (allowed: int, info: dict).
    """
    hard = int(OVERLOAD_HARD_WORKERS if hard is None else hard)
    try:
        n = max(1, int(n or 1))
    except Exception:
        n = 1
    if wait:
        guard_wait(wait)
    st = overloaded()
    if st["over"]:
        return min(n, max(1, hard)), st
    return n, st


def pressure():
    """0..1 how busy localnode is (load/cores, cpu_pct, ram_pct - max)."""
    return float(snapshot().get("pressure") or 0.0)


if __name__ == "__main__":
    import json
    print("CONTROL_PLANE_V1  (localnode+remote1=kontrola, Vast=radnik)")
    print("pragovi: CP pressure>%.2f RAM>%.0f%% CPU>%.0f%% | remote1 load>%.2f*nproc | Vast GPU>%.0f%% VRAM>%.0f%% RAM>%.0f%%"
          % (CP_PRESSURE, CP_RAM_PCT, CP_CPU_PCT, remote1_LOAD_FRAC, WORKER_GPU_PCT, WORKER_VRAM_PCT, WORKER_RAM_PCT))
    t0 = time.time()
    snap = snapshot(ttl=0)
    print("snapshot (%dms):" % int((time.time() - t0) * 1000))
    print(json.dumps(snap, indent=2, ensure_ascii=False))
    print("local_capacity:", local_capacity())
    print("hotness:")
    for h in hotness():
        print("  ", json.dumps(h, ensure_ascii=False))
    print("local_workers:", json.dumps(local_workers(), ensure_ascii=False))
    print("pick_bulk:", json.dumps(pick_bulk(), ensure_ascii=False))
    print("pressure:", pressure())
    print("CONTROL_PLANE_V1 overloaded(all):", json.dumps(overloaded(), ensure_ascii=False))
    print("CONTROL_PLANE_V1 overloaded(control):", json.dumps(overloaded(scope="control"), ensure_ascii=False))
    print("CONTROL_PLANE_V1 overloaded(vast):", json.dumps(overloaded(scope="vast"), ensure_ascii=False))
    print("CONTROL_PLANE_V1 cap_workers(16):", json.dumps(cap_workers(16), ensure_ascii=False))
