#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gama_fleetview.py — FLEET GRID (VNC gate ekvivalent).

Uzme screenshot sa svakog HC cvora preko TCP :7100 i napravi thumbnail
(PNG ili JPEG) u /tmp/gama_thumbs. Cvorovi primaju JSON liniju
{"cmd":"screenshot_b64","tok":"<HC token>"} i vracaju
{"ok":true,"b64":"<base64 PNG/JPEG>"}; stariji salju {"cmd":"screenshot"}.

HC token se cita iz GAMA_HC_TOKEN (env) ili iz /etc/gama-harness.env.
Bez tokena oracle/linux3/vastvm/lab vracaju err "token".

Upotreba:
  python3 gama_fleetview.py grid [--nodes a,b] [--json]
  python3 gama_fleetview.py list [--json]

Sigurnost: prima PNG (89 50 4E 47) ili JPEG (FF D8 FF), ime fajla samo
^[a-z0-9-]+$, maksimalna velicina slike 5 MB, atomski upis (tmp + os.replace).
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import re
import socket
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

NODES = {}

HC_PORT = 7100
OUTDIR = "/tmp/gama_thumbs"
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
JPEG_MAGIC = b"\xff\xd8\xff"
MAX_BYTES = 5 * 1024 * 1024
MAX_RAW = 16 * 1024 * 1024
NAME_RE = re.compile(r"^[a-z0-9-]+$")
SAFE_FILE_RE = re.compile(r"^/tmp/[^\x00\n\r]+$")
HC_ENV_PATH = os.environ.get("GAMA_HARNESS_ENV", "/etc/gama-harness.env")

_TOKEN = {"value": None, "ts": 0.0, "ttl": 30.0}


def safe_name(node):
    """Vrati sanitizovano ime cvora ili None ako nije dozvoljeno."""
    if not isinstance(node, str):
        return None
    name = node.strip().lower()
    if not name or not NAME_RE.match(name):
        return None
    return name


def _hc_token():
    """HC token: env GAMA_HC_TOKEN, pa /etc/gama-harness.env (kes 30 s)."""
    now = time.time()
    if _TOKEN["value"] is not None and (now - _TOKEN["ts"]) < _TOKEN["ttl"]:
        return _TOKEN["value"]
    tok = str(os.environ.get("GAMA_HC_TOKEN") or "").strip()
    if not tok:
        try:
            with open(HC_ENV_PATH, encoding="utf-8", errors="replace") as fh:
                for line in fh:
                    line = line.strip()
                    if not line or line.startswith("#") or "=" not in line:
                        continue
                    key, val = line.split("=", 1)
                    if key.strip() == "GAMA_HC_TOKEN":
                        tok = val.strip().strip('"').strip("'")
                        break
        except OSError:
            tok = ""
    _TOKEN["value"] = tok
    _TOKEN["ts"] = now
    return tok


def _recv_line(sock, limit=MAX_RAW, deadline=None):
    buf = bytearray()
    while b"\n" not in buf and len(buf) < limit:
        # GRID_WALLCLOCK_V1 (2026-11-22): per-recv timeout se resetovao na svaki chunk,
        # pa je spor cvor (linux3) drzao grid 16 s. Sada vazi UKUPNI rok za odgovor.
        if deadline is not None:
            _rem = deadline - time.monotonic()
            if _rem <= 0:
                raise socket.timeout("hc deadline")
            try:
                sock.settimeout(min(_rem, 3.0))
            except OSError:
                pass
        chunk = sock.recv(65536)
        if not chunk:
            break
        buf.extend(chunk)
    return bytes(buf).split(b"\n", 1)[0].strip()


def _hc_query(ip, payload, timeout=8.0):
    """Posalji jednu JSON liniju na HC :7100 (uz token) i vrati parsiran odgovor."""
    body = dict(payload or {})
    tok = _hc_token()
    if tok and "tok" not in body:
        body["tok"] = tok
    _deadline = time.monotonic() + max(0.2, float(timeout or 0.2))
    with socket.create_connection((ip, HC_PORT), timeout=timeout) as sock:
        sock.settimeout(timeout)
        sock.sendall(json.dumps(body).encode("utf-8") + b"\n")
        line = _recv_line(sock, deadline=_deadline)
    if not line:
        return {}
    return json.loads(line.decode("utf-8", "replace"))

def _fleet_query(node, payload, timeout=6.0):
    """GRID_BRIDGE_V1 (2026-11-22): kad direktan HC :7100 ne radi (Windows cvorovi),
    pitaj fleet most :7200 koji zna kaskadu."""
    try:
        import urllib.request as _ur
    except Exception:
        return {}
    body = dict(payload or {})
    body["to"] = str(node)
    tok = _hc_token()
    if tok and "tok" not in body:
        body["tok"] = tok
    base = str(os.environ.get("GAMA_FLEET") or "http://127.0.0.1:7200/fleet")
    try:
        req = _ur.Request(base, data=json.dumps(body).encode("utf-8"),
                          headers={"Content-Type": "application/json"})
        with _ur.urlopen(req, timeout=float(timeout or 6.0)) as resp:
            d = json.loads(resp.read().decode("utf-8", "replace"))
    except Exception:
        return {}
    if not isinstance(d, dict):
        return {}
    res = d.get("results") if isinstance(d.get("results"), dict) else {}
    if isinstance(res.get(node), dict):
        return res[node]
    if isinstance(d.get("result"), dict):
        return d["result"]
    return d if d.get("ok") else {}


def _extract_b64(resp):
    """HC vraca b64 ili png_b64 (zavisi od verzije daemona)."""
    if not isinstance(resp, dict):
        return None
    return resp.get("b64") or resp.get("png_b64") or resp.get("jpg_b64") or None


def _safe_local_path(path):
    """Dozvoli citanje samo /tmp fajlova sa bezazlenim imenom."""
    if not isinstance(path, str) or not SAFE_FILE_RE.match(path):
        raise ValueError("nedozvoljena putanja")
    real = os.path.realpath(path)
    if not (real == "/tmp" or real.startswith("/tmp/")):
        raise ValueError("nedozvoljena putanja")
    return real


def _image_ext(data):
    """Vrati 'png'/'jpg' po magic brojevima ili None."""
    if data.startswith(PNG_MAGIC):
        return "png"
    if data.startswith(JPEG_MAGIC):
        return "jpg"
    return None


def _decode_image(b64):
    """Base64 -> (bytes, ext). Prihvata PNG i JPEG, cap 5 MB."""
    if isinstance(b64, str) and b64.startswith("data:"):
        b64 = b64.split(",", 1)[-1]
    data = base64.b64decode(b64)
    if not data:
        raise ValueError("prazna slika")
    if len(data) > MAX_BYTES:
        raise ValueError("slika prevelika: %d > %d" % (len(data), MAX_BYTES))
    ext = _image_ext(data)
    if ext is None:
        hint = "webp" if data[:4] == b"RIFF" else "?"
        raise ValueError("nije PNG/JPEG (%s)" % hint)
    return data, ext


def thumb(node, outdir=OUTDIR, timeout=3):
    """Screenshot jednog cvora -> PNG/JPEG fajl. Nikad ne baca izuzetak."""
    t0 = time.time()
    res = {"ok": False, "node": node, "file": None, "bytes": 0, "ms": 0}

    name = safe_name(node)
    if name is None:
        res["err"] = "nedozvoljeno ime cvora"
        res["ms"] = int((time.time() - t0) * 1000)
        return res
    res["node"] = name

    ip = NODES.get(name)
    if not ip:
        res["err"] = "nepoznat cvor"
        res["ms"] = int((time.time() - t0) * 1000)
        return res

    b64 = None
    err = None
    got_response = False
    # SHOT_FAST_FIRST_V1 (2026-11-22): linux3 PNG je 1,9 MB / 10,6 s;
    # shot_fast vrati JPEG 196 KB / 1,2 s — uvijek probaj prvo njega.
    for _cmd in ("shot_fast", "screenshot_b64"):
        try:
            resp = _hc_query(ip, {"cmd": _cmd}, timeout)
            got_response = True
            b64 = _extract_b64(resp)
            if b64:
                err = None
                break
            err = (resp or {}).get("err") or err or "nema b64"
        except (OSError, ValueError) as exc:
            err = "%s: %s" % (type(exc).__name__, exc)

    if b64 is None:
        # GRID_BRIDGE_V1: direktan HC nije dao sliku -> probaj fleet most (kaskada)
        for _bcmd in ("shot_fast", "screenshot_b64"):
            try:
                _br = _fleet_query(name, {"cmd": _bcmd}, timeout)
            except Exception:
                continue
            if isinstance(_br, dict) and _br.get("ok"):
                _b64b = _extract_b64(_br)
                if _b64b:
                    b64 = _b64b
                    err = None
                    got_response = True
                    break
                err = _br.get("err") or err

    if b64 is None and got_response:
        try:
            resp = _hc_query(ip, {"cmd": "screenshot"}, timeout)
            b64 = _extract_b64(resp)
            if b64 is None and isinstance(resp, dict) and resp.get("file"):
                # neki daemoni vrate samo putanju do PNG/JPEG-a na svojoj masini
                try:
                    with open(_safe_local_path(resp["file"]), "rb") as fh:
                        data = fh.read(MAX_BYTES + 1)
                    if not data:
                        raise ValueError("prazan fajl")
                    if len(data) > MAX_BYTES:
                        raise ValueError("slika prevelika")
                    if _image_ext(data) is None:
                        raise ValueError("nije PNG/JPEG")
                    b64 = base64.b64encode(data).decode("ascii")
                except (OSError, ValueError) as exc:
                    err = "file: %s" % exc
            if b64 is not None:
                err = None
            else:
                err = (resp or {}).get("err") or err or "nema b64"
        except (OSError, ValueError) as exc:
            err = "%s: %s" % (type(exc).__name__, exc)

    if b64 is None:
        res["err"] = err or "nema slike"
        res["ms"] = int((time.time() - t0) * 1000)
        return res

    try:
        data, ext = _decode_image(b64)
    except (ValueError, TypeError) as exc:
        res["err"] = "decode: %s" % exc
        res["ms"] = int((time.time() - t0) * 1000)
        return res

    tmp = None
    try:
        out = Path(outdir)
        out.mkdir(parents=True, exist_ok=True)
        path = out / (name + "." + ext)
        tmp = out / (".%s.%s.tmp.%d" % (name, ext, os.getpid()))
        with open(tmp, "wb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(str(tmp), str(path))
        for _other in ("png", "jpg"):
            if _other != ext:
                try:
                    os.unlink(str(out / (name + "." + _other)))
                except OSError:
                    pass
    except OSError as exc:
        if tmp is not None:
            try:
                os.unlink(str(tmp))
            except OSError:
                pass
        res["err"] = "upis: %s" % exc
        res["ms"] = int((time.time() - t0) * 1000)
        return res

    res["ok"] = True
    res["file"] = str(path)
    res["bytes"] = len(data)
    res["ms"] = int((time.time() - t0) * 1000)
    return res


_REFRESH_LOCK = threading.Lock()
_REFRESH_LAST = {"ts": 0.0}


def _thumb_path(node, outdir=OUTDIR):
    """Vrati (Path, stat) NAJNOVIJEG thumba za cvor ili (None, None).
    THUMB_NEWEST_V1 (2026-11-22): png-first je skrivao svjeziji shot_fast JPEG."""
    best_p, best_st = None, None
    try:
        for _ext in ("png", "jpg"):
            _p = Path(outdir) / (str(node) + "." + _ext)
            if _p.is_file():
                _st = _p.stat()
                if best_st is None or _st.st_mtime > best_st.st_mtime:
                    best_p, best_st = _p, _st
    except OSError:
        pass
    return best_p, best_st


def _bg_refresh(names, outdir, timeout):
    """GRID_FAST_V1: osvjezi thumbove u pozadini (throttle 20 s)."""
    try:
        _now = time.time()
        with _REFRESH_LOCK:
            if _now - float(_REFRESH_LAST.get("ts") or 0.0) < 20.0:
                return
            _REFRESH_LAST["ts"] = _now
        _args = (list(names), outdir, timeout)

        def _run_refresh():
            try:
                grid(nodes=_args[0], outdir=_args[1], timeout=_args[2], _force=True)
            except BaseException:
                pass

        threading.Thread(target=_run_refresh, daemon=True, name="fleet-grid-refresh").start()
    except Exception:
        pass


def grid(nodes=None, outdir=OUTDIR, timeout=3, max_age=90.0, _force=False):
    """Fleet thumbovi. GRID_FAST_V1: postojeci thumb se vraca odmah (<10 ms),
    a osvjezava se u pozadini; mreza se ceka samo kad snimka jos nema."""
    names = list(NODES.keys()) if nodes is None else list(nodes)
    _nto = {"dispecer": 6.0, "server": 6.0, "kuca": 6.0, "linux3": 6.0}
    results = []
    todo = []
    old = []
    if _force:
        todo = list(names)
    else:
        _now = time.time()
        for _n in names:
            _p, _st = _thumb_path(_n, outdir)
            if _p is not None:
                _age = max(0.0, _now - _st.st_mtime)
                _row = {"ok": True, "node": _n, "file": str(_p),
                        "bytes": int(_st.st_size), "ms": 0, "age_s": round(_age, 1)}
                if _age > max_age:
                    _row["stale"] = True
                    old.append(_n)
                results.append(_row)
            else:
                todo.append(_n)
    if todo:
        workers = min(8, max(1, len(todo)))
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = [pool.submit(thumb, n, outdir, _nto.get(n, timeout)) for n in todo]
            for _f in futures:
                results.append(_f.result())
    if old:
        _bg_refresh(old, outdir, timeout)
    # GRID_STALE_FALLBACK_V1: ako cvor nije odgovorio, pokazi zadnji thumb (stale)
    for r in results:
        if r.get("ok"):
            continue
        _p, _st = _thumb_path(r.get("node"), outdir)
        if _p is not None:
            try:
                r["ok"] = True
                r["stale"] = True
                r["err"] = "stale: zadnji uspjesan snimak"
                r["file"] = str(_p)
                r["bytes"] = int(_st.st_size)
            except OSError:
                pass
    online = sum(1 for r in results if r.get("ok"))
    return {"ok": online > 0, "nodes": results, "online": online, "total": len(results)}


def list_thumbs(outdir=OUTDIR):
    """Lista postojecih thumbova: [{node,file,bytes,mtime}] (najnoviji po cvoru)."""
    root = Path(outdir)
    if not root.is_dir():
        return []
    best = {}
    for pattern in ("*.png", "*.jpg"):
        for p in root.glob(pattern):
            try:
                st = p.stat()
            except OSError:
                continue
            cur = best.get(p.stem)
            if cur is None or st.st_mtime > cur[1].st_mtime:
                best[p.stem] = (p, st)
    return [{"node": k, "file": str(v[0]), "bytes": v[1].st_size, "mtime": v[1].st_mtime}
            for k, v in sorted(best.items())]


def _parse_nodes(value):
    if not value:
        return None
    return [x.strip() for x in value.split(",") if x.strip()]


def main(argv=None):
    ap = argparse.ArgumentParser(prog="gama_fleetview")
    sub = ap.add_subparsers(dest="cmd", required=True)

    g = sub.add_parser("grid", help="screenshot svih (ili izabranih) cvorova")
    g.add_argument("--nodes", default="", help="a,b,c (default: svi)")
    g.add_argument("--outdir", default=OUTDIR)
    g.add_argument("--timeout", type=float, default=8)
    g.add_argument("--json", action="store_true")

    l = sub.add_parser("list", help="lista postojecih thumbova")
    l.add_argument("--outdir", default=OUTDIR)
    l.add_argument("--json", action="store_true")

    a = ap.parse_args(argv)

    if a.cmd == "grid":
        r = grid(_parse_nodes(a.nodes), outdir=a.outdir, timeout=a.timeout)
        if a.json:
            print(json.dumps(r, ensure_ascii=False))
        else:
            for n in r["nodes"]:
                tail = "" if n["ok"] else "  " + str(n.get("err") or "")
                print("%-14s %-4s %8d %s%s" % (n["node"], "OK" if n["ok"] else "FAIL",
                                               n["bytes"], n["file"] or "", tail))
            print("online %d/%d" % (r["online"], r["total"]))
        return 0 if r["ok"] else 1

    thumbs = list_thumbs(a.outdir)
    if a.json:
        print(json.dumps(thumbs, ensure_ascii=False))
    else:
        for t in thumbs:
            print("%-14s %8d %s" % (t["node"], t["bytes"], t["file"]))
        print("ukupno %d" % len(thumbs))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
