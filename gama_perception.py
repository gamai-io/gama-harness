#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gama_perception.py — FUZIJA PERCEPCIJE za jedan HC cvor (GAMA_PERCEPTION_V1).

Jedan poziv `observe(node)` spoji:
  - UIA stablo        (HC 'uiatree'  -> name/class/x/y/w/h)
  - OCR boxovi        (HC 'som' / 'ocr' / 'ocr_fast' -> text/x/y/w/h)
  - Set-of-Mark slika (HC 'som' / 'shot_fast' -> jpeg b64)
  - (opciono) VLM opis(HC 'see <prompt>' / 'vision <prompt>')

Transport (JSON-line):
  - LOKALNI cvor  -> TCP 127.0.0.1:7100  ({"cmd":...})
  - UDALJENI cvor -> remote1 most  http://127.0.0.1:7200/fleet  {"cmd","to","tok"}

Token se cita iz ~/.gamacode/harness.json (key "hc_tok").

Samostalan modul: stdlib + (opciono) requests.  Nista drugo ne dira.

Upotreba:
    from gama_perception import observe, find
    o = observe("localnode")                 # svi elementi + shot_b64 (+ms)
    o = observe("nodeb", want_vlm=True)   # + VLM opis ekrana
    f = find("localnode", "Calculator")      # centar najboljeg poklapanja

CLI self-test:
    python3 gama_perception.py
"""
import base64
import json
import os
import socket
import sys
import time

# ---------------------------------------------------------------------------
# Konfiguracija (harness.json + env override)
# ---------------------------------------------------------------------------
HARNESS_JSON = os.path.expanduser(os.environ.get("GAMA_HARNESS_JSON", "~/.gamacode/harness.json"))
FLEET_URL = os.environ.get("GAMA_FLEET_URL", "http://127.0.0.1:7200/fleet")
HC_HOST = os.environ.get("GAMA_HC_HOST", "127.0.0.1")
HC_PORT = int(os.environ.get("GAMA_HC_PORT", "7100"))
LOCAL_NODES = {x.strip().lower() for x in
               os.environ.get("GAMA_HC_LOCAL", "local,self,here,localnode").split(",") if x.strip()}

IOU_THR = float(os.environ.get("GAMA_PERCEPTION_IOU", "0.5"))
MAX_ELEMENTS = int(os.environ.get("GAMA_PERCEPTION_MAX", "600"))

try:
    import requests as _requests
except Exception:
    _requests = None


def _load_cfg():
    """Ucitaj hc_tok / hc_host / hc_port / fleet_most iz harness.json (defanzivno)."""
    global HC_HOST, HC_PORT, FLEET_URL
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import gama_secrets as _gs
        _gs.ensure_loaded()
    except Exception:
        pass
    cfg = {}
    try:
        with open(HARNESS_JSON, "r", encoding="utf-8-sig") as f:
            cfg = json.load(f) or {}
    except Exception:
        cfg = {}
    tok = os.environ.get("GAMA_HC_TOKEN") or os.environ.get("HARNESS_HC_TOKEN") or cfg.get("hc_tok") or ""
    HC_HOST = os.environ.get("GAMA_HC_HOST") or str(cfg.get("hc_host") or HC_HOST)
    try:
        HC_PORT = int(os.environ.get("GAMA_HC_PORT") or cfg.get("hc_port") or HC_PORT)
    except Exception:
        pass
    FLEET_URL = os.environ.get("GAMA_FLEET_URL") or str(cfg.get("fleet_most") or FLEET_URL)
    return str(tok).strip()


HC_TOK = _load_cfg()


# ---------------------------------------------------------------------------
# Transport
# ---------------------------------------------------------------------------
def _tcp_hc_to(host, port, cmd, timeout=40, ctimeout=8):
    """JSON-line command to HC daemon (any host:port)."""
    payload = {"cmd": cmd}
    if HC_TOK:
        payload["tok"] = HC_TOK
    s = socket.create_connection((host, port), timeout=min(ctimeout, int(timeout)))
    try:
        s.settimeout(int(timeout))
        try:
            s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        except Exception:
            pass
        s.sendall((json.dumps(payload, ensure_ascii=False) + "\n").encode("utf-8"))
        data = b""
        while b"\n" not in data:
            chunk = s.recv(65536)
            if not chunk:
                break
            data += chunk
    finally:
        try:
            s.close()
        except Exception:
            pass
    line = data.split(b"\n", 1)[0].strip()
    if not line:
        raise ConnectionError("prazan odgovor HC")
    return json.loads(line.decode("utf-8", "replace"))


def _tcp_hc(cmd, timeout=40):
    """JSON-line command to local HC daemon (127.0.0.1:7100)."""
    return _tcp_hc_to(HC_HOST, HC_PORT, cmd, timeout=timeout)


_NODE_IP = {}
_DIRECT_BAD = {}


def _node_ip(node):
    n = (node or "").strip().lower()
    if not n or n in LOCAL_NODES:
        return ""
    if n in _NODE_IP:
        return _NODE_IP[n]
    ip = ""
    try:
        import gama_fleet as _gf
        e = (_gf.FLEET or {}).get(n) or {}
        ip = str(e.get("ts") or "").strip()
    except Exception:
        ip = ""
    if not ip:
        try:
            _hf = os.path.join(os.path.dirname(HARNESS_JSON), "hosts.json")
            d = json.load(open(_hf, encoding="utf-8")) or {}
            ip = str((d.get(n) or {}).get("host") or "").strip()
        except Exception:
            ip = ""
    _NODE_IP[n] = ip
    return ip


def _post_json(url, body, timeout):
    if _requests is not None:
        r = _requests.post(url, json=body, timeout=timeout)
        r.raise_for_status()
        return r.json()
    import urllib.request
    req = urllib.request.Request(
        url, data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def _fleet_hc(node, cmd, timeout=40):
    """HC command via remote1 bridge :7200/fleet for a remote node."""
    body = {"cmd": cmd, "to": node, "tok": HC_TOK}
    j = _post_json(FLEET_URL, body, timeout)
    if not isinstance(j, dict):
        return {"ok": False, "err": "most: nevalidan odgovor"}
    res = (j.get("results") or j.get("rezultati") or {}).get(node)
    if res is None:
        if j.get("cmd") is not None:
            res = j
        else:
            return {"ok": False, "err": "most: nema rezultata za '%s'" % node,
                    "fails": j.get("fails")}
    return res if isinstance(res, dict) else {"ok": True, "value": res}


def _is_local(node):
    n = (node or "").strip().lower()
    if not n or n in LOCAL_NODES:
        return True
    try:
        return n == socket.gethostname().lower()
    except Exception:
        return False


def _hc(node, cmd, timeout=40):
    """Send HC command to node: local -> TCP, remote -> fleet bridge.

    NEVER send TCP for a remote node (wrong screen).  If local TCP fails,
    we try the fleet bridge for the same node.
    """
    errs = []
    if _is_local(node):
        try:
            r = _tcp_hc(cmd, timeout)
            if isinstance(r, dict) and r:
                return r
            errs.append("tcp: prazan odgovor")
        except Exception as e:
            errs.append("tcp: %s" % str(e)[:140])
        try:
            r = _fleet_hc(node, cmd, timeout)
            if isinstance(r, dict) and r:
                return r
            errs.append("fleet: prazan odgovor")
        except Exception as e:
            errs.append("fleet: %s" % str(e)[:140])
    else:
        if str(os.environ.get("GAMA_DIRECT_TCP", "1")).lower() not in ("0", "false", "off", "no") \
                and _DIRECT_BAD.get(node, 0) < time.time():
            _ip = _node_ip(node)
            if _ip:
                try:
                    _port = int(os.environ.get("GAMA_HC_DIRECT_PORT", "7100"))
                    r = _tcp_hc_to(_ip, _port, cmd, timeout=timeout, ctimeout=1.5)
                    if isinstance(r, dict) and r:
                        return r
                    errs.append("direct: prazan odgovor")
                except Exception as e:
                    _DIRECT_BAD[node] = time.time() + (600 if "refus" in str(e).lower() else 45)
                    errs.append("direct: %s" % str(e)[:100])
        try:
            r = _fleet_hc(node, cmd, timeout)
            if isinstance(r, dict) and r:
                return r
            errs.append("fleet: prazan odgovor")
        except Exception as e:
            errs.append("fleet: %s" % str(e)[:140])
    return {"ok": False, "err": "HC nedostupan (%s): %s" % (node, "; ".join(errs))}


# ---------------------------------------------------------------------------
# Parsiranje / normalizacija
# ---------------------------------------------------------------------------
def _toint(v):
    try:
        return int(float(v))
    except Exception:
        return 0


def _el(text, cls, x, y, w, h, source):
    return {"text": str(text or "").strip(),
            "class": str(cls or "").strip(),
            "x": _toint(x), "y": _toint(y), "w": _toint(w), "h": _toint(h),
            "source": source}


def _parse_rect(rect):
    if isinstance(rect, (list, tuple)) and len(rect) >= 4:
        return _toint(rect[0]), _toint(rect[1]), _toint(rect[2]), _toint(rect[3])
    if isinstance(rect, str):
        parts = rect.replace(" ", "").split(",")
        if len(parts) >= 4:
            return _toint(parts[0]), _toint(parts[1]), _toint(parts[2]), _toint(parts[3])
    return 0, 0, 0, 0


def _uia_item(e, source="uia"):
    """Normalize a single UIA record (various daemons: name/type/class, x/y/w/h or rect)."""
    if not isinstance(e, dict):
        return None
    nm = e.get("name") or e.get("text") or e.get("title")
    cl = e.get("type") or e.get("class") or e.get("control_type") or e.get("role")
    x, y, w, h = e.get("x"), e.get("y"), e.get("w"), e.get("h")
    if x is None and e.get("rect") is not None:
        x, y, w, h = _parse_rect(e.get("rect"))
    if x is None and e.get("left") is not None:
        x, y, w, h = e.get("left"), e.get("top"), e.get("width"), e.get("height")
    if nm is None and cl is None:
        return None
    return _el(nm, cl, x, y, w, h, source)


def _walk_tree(node, out, source="uia"):
    if isinstance(node, dict):
        it = _uia_item(node, source)
        if it is not None:
            out.append(it)
        for k in ("children", "items", "nodes", "elements"):
            for ch in (node.get(k) or []):
                _walk_tree(ch, out, source)
    elif isinstance(node, list):
        for ch in node:
            _walk_tree(ch, out, source)


def _parse_uia(res):
    """Extract elements from 'uiatree' response (all daemon variants)."""
    els = []
    if not isinstance(res, dict):
        return els
    flat = res.get("elements") if isinstance(res.get("elements"), list) else None
    if flat is None and isinstance(res.get("items"), list):
        flat = res.get("items")
    if flat is not None:
        for e in flat:
            it = _uia_item(e)
            if it is not None:
                els.append(it)
    else:
        # 2) ugnezdeno stablo
        root = res.get("root")
        if root is not None:
            _walk_tree(root, els)
    # 3) Linux (wmctrl+xdotool): 'kontrole' = "<wid> <ime>", 'windows' = "<id> <desk> <host> <naslov>"
    if not els:
        kont = res.get("kontrole")
        if isinstance(kont, str):
            for ln in kont.splitlines():
                ln = ln.strip()
                if not ln:
                    continue
                parts = ln.split(None, 1)
                nm = parts[1] if len(parts) > 1 else ""
                if nm:
                    els.append(_el(nm, "Window", 0, 0, 0, 0, "uia"))
        win = res.get("windows")
        if isinstance(win, str):
            for ln in win.splitlines():
                ln = ln.strip()
                if not ln:
                    continue
                parts = ln.split(None, 3)
                nm = parts[3] if len(parts) >= 4 else ""
                if nm:
                    els.append(_el(nm, "Window", 0, 0, 0, 0, "uia"))
    if not els:
        tree = res.get("tree")
        if isinstance(tree, list):
            for it in tree:
                if isinstance(it, str):
                    nm = it.split("|", 1)[0].strip()
                    cls = it.split("|", 1)[1].strip() if "|" in it else ""
                    if nm:
                        els.append(_el(nm, cls or "Window", 0, 0, 0, 0, "uia"))
                elif isinstance(it, dict):
                    x = _uia_item(it)
                    if x is not None:
                        els.append(x)
    return els


def _alnum(t):
    import re as _re
    return _re.sub(r"[^0-9a-z]+", "", (t or "").lower())


def _parse_ocr(res):
    """Extract boxes from 'som'/'ocr'/'ocr_fast' (tesseract OR OmniParser label/bbox)."""
    els = []
    if not isinstance(res, dict):
        return els
    for key in ("elements", "boxes", "items"):
        arr = res.get(key)
        if isinstance(arr, list) and arr:
            for b in arr:
                if not isinstance(b, dict):
                    continue
                t = b.get("text") or b.get("name") or b.get("label")
                bb = b.get("bbox")
                if isinstance(bb, (list, tuple)) and len(bb) >= 4:
                    x, y = _toint(bb[0]), _toint(bb[1])
                    w, h = _toint(bb[2]) - x, _toint(bb[3]) - y
                else:
                    x, y, w, h = b.get("x"), b.get("y"), b.get("w"), b.get("h")
                    if b.get("cx") is not None and b.get("cy") is not None:
                        x, y = _toint(b["cx"]), _toint(b["cy"])
                if not t:
                    if b.get("id") is None:
                        continue
                    t = "#%s" % b.get("id")
                if str(t).startswith("icon_"):
                    continue
                if not (_toint(w) > 0 and _toint(h) > 0):
                    continue
                els.append(_el(t, b.get("class") or b.get("type") or "",
                               x, y, w, h, "ocr"))
            break
    return els


def _parse_size(res):
    """Return (w, h, raw)."""
    if not isinstance(res, dict):
        return 0, 0, ""
    raw = res.get("size") or ""
    if isinstance(raw, str) and raw.strip():
        # podrzani formati: "1600x1000", "1536 864", "1600,1000"
        a = raw.lower().replace("x", " ").replace(",", " ").split()
        if len(a) >= 2 and _toint(a[0]) and _toint(a[1]):
            return _toint(a[0]), _toint(a[1]), raw
    # shot_fast carries w/h (scaled) - use as fallback
    if res.get("w") and res.get("h"):
        return _toint(res.get("w")), _toint(res.get("h")), "%sx%s" % (res.get("w"), res.get("h"))
    return 0, 0, str(raw)


def _enrich_from_visible(node, els, timeout=40):
    """Linux 'uiatree' (wmctrl) has no coordinates -> fill in from HC 'visible'.

    Joins by window title; Windows/daemons without 'visible' are simply skipped.
    """
    if not any(e["source"] == "uia" and e["w"] <= 0 for e in els):
        return els
    res = _hc(node, "visible", timeout)
    raw = res.get("visible") if isinstance(res, dict) else None
    wins = []
    if isinstance(raw, list):
        for w in raw:
            if isinstance(w, dict):
                wins.append((str(w.get("title") or ""), _toint(w.get("x")), _toint(w.get("y")),
                             _toint(w.get("w")), _toint(w.get("h"))))
    elif isinstance(raw, str):
        # Linux wmctrl -lG: <wid> <desk> <x> <y> <w> <h> <host> <title...>
        for ln in raw.splitlines():
            p = ln.split(None, 7)
            if len(p) >= 8:
                wins.append((p[7], _toint(p[2]), _toint(p[3]), _toint(p[4]), _toint(p[5])))
    if not wins:
        return els
    for e in els:
        if e["source"] != "uia" or e["w"] > 0 or not e["text"]:
            continue
        et = e["text"].lower()
        for wt, x, y, w, h in wins:
            wl = wt.lower()
            if not wl:
                continue
            if et == wl or et in wl or wl in et:
                e["x"], e["y"], e["w"], e["h"] = x, y, w, h
                break
    return els


def _normtext(t):
    return "".join((t or "").lower().split())


def _iou(a, b):
    ax, ay, aw, ah = a["x"], a["y"], a["w"], a["h"]
    bx, by, bw, bh = b["x"], b["y"], b["w"], b["h"]
    if aw <= 0 or ah <= 0 or bw <= 0 or bh <= 0:
        return 0.0
    x1, y1 = max(ax, bx), max(ay, by)
    x2, y2 = min(ax + aw, bx + bw), min(ay + ah, by + bh)
    iw, ih = max(0, x2 - x1), max(0, y2 - y1)
    inter = iw * ih
    if inter <= 0:
        return 0.0
    return inter / float(aw * ah + bw * bh - inter)


def _dedup(els, thr=IOU_THR):
    """Remove obvious duplicates (same text + overlap or same coordinates)."""
    out = []
    for e in els:
        dup = False
        et = _normtext(e["text"])
        for u in out:
            if not et:
                break
            if et == _normtext(u["text"]):
                if _iou(e, u) >= thr:
                    dup = True
                    break
                if (e["x"], e["y"], e["w"], e["h"]) == (u["x"], u["y"], u["w"], u["h"]):
                    dup = True
                    break
        if not dup:
            out.append(e)
    return out


def _merge(uia, ocr, thr=IOU_THR):
    """Spoji UIA + OCR elemente uz IoU dedup (OCR duplikat preskocen)."""
    out = list(uia)
    for o in ocr:
        dup = False
        for u in out:
            if _iou(o, u) >= thr:
                dup = True
                break
            if _normtext(o["text"]) and _normtext(o["text"]) == _normtext(u["text"]):
                if (u["w"] > 0 and u["h"] > 0 and
                        u["x"] <= o["x"] + o["w"] / 2 <= u["x"] + u["w"] and
                        u["y"] <= o["y"] + o["h"] / 2 <= u["y"] + u["h"]):
                    dup = True
                    break
        if not dup:
            out.append(o)
    return out[:MAX_ELEMENTS]


# ---------------------------------------------------------------------------
# VLM
# ---------------------------------------------------------------------------
def _vlm(node, prompt, timeout=90):
    """Optional VLM screen description via HC 'see' (fallback 'vision')."""
    for c in ("see " + prompt, "vision " + prompt):
        r = _hc(node, c, timeout)
        if isinstance(r, dict):
            v = r.get("vision") or r.get("answer") or r.get("text") or r.get("raw")
            if v:
                return v
    return None


# ---------------------------------------------------------------------------
# API
# ---------------------------------------------------------------------------
def observe(node, want_vlm=False, vlm_prompt=None, timeout=40):
    """Perception fusion for HC node.

    Return: {"node","size":{w,h,raw},"elements":[{text,class,x,y,w,h,source}],
            "shot_b64"?, "vlm"?, "ms"}
    """
    t0 = time.time()
    elements = []
    shot = None
    raw_size = ""

    # 1) rezolucija
    size_res = _hc(node, "size", timeout)
    w, h, raw_size = _parse_size(size_res)

    uia = _parse_uia(_hc(node, "uiatree", timeout))
    uia = _enrich_from_visible(node, uia, timeout)

    som = _hc(node, "som", timeout)
    ocr = _parse_ocr(som)
    shot = None
    if isinstance(som, dict):
        shot = som.get("img_b64") or som.get("jpg_b64") or som.get("png_b64")
    if not ocr:
        ocr = _parse_ocr(_hc(node, "ocr", timeout))
    if not shot:
        for _cmd_shot in ("shot_fast", "shot", "screenshot"):
            sf = _hc(node, _cmd_shot, timeout)
            if isinstance(sf, dict) and sf.get("ok"):
                shot = sf.get("img_b64") or sf.get("jpg_b64") or sf.get("png_b64")
                if not shot and sf.get("path") and os.path.isfile(sf["path"]):
                    try:
                        import base64 as _b64_sc
                        with open(sf["path"], "rb") as _img_f:
                            shot = _b64_sc.b64encode(_img_f.read()).decode()
                        from PIL import Image as _PIL_Im
                        with _PIL_Im.open(sf["path"]) as _im_obj:
                            w, h = _im_obj.size
                            raw_size = "%sx%s" % (w, h)
                    except Exception:
                        pass
                if not (w and h):
                    w, h, raw_size = _parse_size(sf)
                if shot:
                    break

    elements = _dedup(_merge(uia, ocr))

    out = {"node": node,
           "size": {"w": w, "h": h, "raw": raw_size or ("%sx%s" % (w, h) if w else "")},
           "elements": elements,
           "ms": int((time.time() - t0) * 1000)}
    if shot:
        out["shot_b64"] = shot
    if want_vlm:
        out["vlm"] = _vlm(node, vlm_prompt or "Kratko opisi sta je na ekranu (jedna recenica).",
                          timeout=max(timeout, 90))
    return out


def find(node, text, timeout=40, elements=None):
    """Best element by text; return center (x,y) + element.

    If 'elements' is passed, do not run a new observe (faster).
    """
    els = elements if elements is not None else observe(node, timeout=timeout).get("elements", [])
    t = _normtext(text)
    best, best_score = None, 0.0
    for e in els:
        et = _normtext(e.get("text"))
        if not et:
            continue
        if et == t:
            score = 1.0
        elif _alnum(et) and _alnum(et) == _alnum(t):
            score = 0.95
        elif t and t in et:
            score = 0.8 + min(0.19, len(t) / float(len(et) + 1) * 0.2)
        elif et in t:
            score = 0.6
        else:
            continue
        # medju jednakim rezultatima preferiraj veci vidljivi element
        area = e.get("w", 0) * e.get("h", 0)
        if score > best_score or (score == best_score and best is not None and
                                  area > best.get("w", 0) * best.get("h", 0)):
            best, best_score = e, score
    if best is None:
        return {"ok": False, "err": "nije nadjeno: %r" % text, "node": node}
    cx = best["x"] + best["w"] // 2
    cy = best["y"] + best["h"] // 2
    return {"ok": True, "node": node, "text": best["text"], "class": best["class"],
            "x": cx, "y": cy, "w": best["w"], "h": best["h"],
            "source": best["source"], "score": round(best_score, 3), "element": best}


# ---------------------------------------------------------------------------
# Self-test
# ---------------------------------------------------------------------------
def _selftest():
    print("== gama_perception self-test ==")
    print("harness.json: %s  (hc_tok %s)" % (HARNESS_JSON, "OK" if HC_TOK else "NEMA"))
    print("lokalni cvorovi: %s  -> TCP %s:%s ; udaljeni -> %s" %
          (sorted(LOCAL_NODES), HC_HOST, HC_PORT, FLEET_URL))
    node = os.environ.get("GAMA_PERCEPTION_TEST_NODE", "localnode")
    try:
        o = observe(node, want_vlm=False)
    except Exception as e:
        print("HC nedostupan (observe bacio izuzetak): %s" % e)
        return 0

    if not o or (not o.get("elements") and not o.get("shot_b64")):
        print("HC nedostupan ili prazna percepcija za '%s'." % node)
        print("  node=%s size=%s" % (o.get("node"), o.get("size")))
        return 0

    print("observe('%s'): size=%s elements=%d shot=%s ms=%s" %
          (node, o["size"].get("raw"), len(o["elements"]),
           ("da %d B" % (len(o.get("shot_b64", "")) * 3 // 4)) if o.get("shot_b64") else "ne",
           o.get("ms")))
    print("  prvih 15 elemenata:")
    for e in o["elements"][:15]:
        print("   [%-3s] %-14s x=%-5d y=%-5d w=%-4d h=%-4d  %r" %
              (e["source"], (e["class"] or "")[:14], e["x"], e["y"], e["w"], e["h"],
               e["text"][:48]))

    def _pick(pred):
        best = None
        for e in o["elements"]:
            if e["text"] and (e["w"] or e["h"]) and pred(e):
                if best is None or len(e["text"]) > len(best):
                    best = e["text"]
        return best
    cand = _pick(lambda e: e["source"] == "ocr" and len(e["text"]) >= 3) or _pick(lambda e: True)
    if cand:
        f = find(node, cand, elements=o["elements"])
        print("find('%s', %r) -> %s" % (node, cand[:40], json.dumps(f, ensure_ascii=False)[:400]))
    else:
        print("find: nema kandidata (nema tekstualnih elemenata) - preskacem.")
    # demonstracija: nadji UIA prozor po naslovu (koordinate iz 'visible')
    wcand = _pick(lambda e: e["source"] == "uia" and len(e["text"]) >= 4 and (e["x"] or e["y"]))
    if wcand:
        f2 = find(node, wcand, elements=o["elements"])
        print("find('%s', %r) -> centar=(%s,%s) source=%s" %
              (node, wcand[:40], f2.get("x"), f2.get("y"), f2.get("source")))
    print("self-test OK")
    return 0


if __name__ == "__main__":
    try:
        rc = _selftest()
    except Exception as e:
        print("self-test greska (nefatalno): %s" % e)
        rc = 0
    sys.exit(rc)
