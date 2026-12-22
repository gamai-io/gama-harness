#!/usr/bin/env python3
"""CLICK_TARGET_V1 (2026-11-21) — klik po LABELI, ne po pikselu.

Tok: screenshot cvor -> lumi-vl grounding (0-1000 mreza) -> provjera isjecka OCR-om
-> tek onda klik. Default je DRY-RUN (bez klika); za klik treba --confirm.
Dispecer (korisnikov ekran) trazi i --allow-dispecer.

Primjeri:
  python3 gama_click_target.py kuca "Spremi"
  python3 gama_click_target.py dispecer "Recycle Bin" --confirm --allow-dispecer
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gama_vision_ground as G  # noqa: E402

GAMA = os.environ.get("GAMA_BIN", "gama")


def shot(node):
    p = subprocess.run([GAMA, "hc", "shot", node], capture_output=True, text=True, timeout=150)
    for line in reversed((p.stdout or "").strip().splitlines()):
        try:
            j = json.loads(line)
            if j.get("file"):
                return j["file"]
        except Exception:
            continue
    return None


def crop_verify(path, x, y, target):
    """Provjeri da u isjecku oko tacke ima rijeci iz targeta (OCR)."""
    try:
        from PIL import Image
        im = Image.open(path).convert("RGB")
        W, H = im.size
        bw, bh = 300, 160
        box = (max(0, int(x - bw / 2)), max(0, int(y - bh / 2)),
               min(W, int(x + bw / 2)), min(H, int(y + bh / 2)))
        crop = im.crop(box)
        fd, tmp = tempfile.mkstemp(suffix=".png")
        os.close(fd)
        crop.save(tmp)
        try:
            p = subprocess.run(["tesseract", tmp, "stdout", "-l", "hrv+eng"],
                               capture_output=True, text=True, timeout=90)
            txt = (p.stdout or "").strip()
        finally:
            try:
                os.unlink(tmp)
            except Exception:
                pass
        words = [w for w in str(target).lower().replace("-", " ").split() if len(w) > 2]
        hit = [w for w in words if w in txt.lower()]
        return {"ok": bool(words) and len(hit) >= max(1, len(words) // 2),
                "text": txt[:160], "box": list(box), "hit_words": hit}
    except Exception as e:
        return {"ok": False, "err": str(e)[:120]}


def _norm(s):
    import unicodedata
    s = unicodedata.normalize("NFD", str(s))
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return "".join(c for c in s.lower() if c.isalnum() or c.isspace()).strip()


def ocr_find(path, target):
    """Nadji labelu direktno u tesseract TSV (tacno za tekstualne kontrole)."""
    tgt = [w for w in _norm(target).split() if w]
    if not tgt:
        return None
    try:
        p = subprocess.run(["tesseract", path, "stdout", "-l", "hrv+eng", "--psm", "11", "tsv"],
                           capture_output=True, text=True, timeout=120)
    except Exception:
        return None
    lines = {}
    for line in (p.stdout or "").splitlines()[1:]:
        f = line.split("\t")
        if len(f) < 12:
            continue
        try:
            conf = float(f[10])
        except Exception:
            continue
        txt = f[11].strip()
        if not txt or conf < 30:
            continue
        key = (f[1], f[2], f[3], f[4])
        lines.setdefault(key, []).append((_norm(txt), int(f[6]), int(f[7]), int(f[8]), int(f[9]), conf))
    best = None
    for key, ws in lines.items():
        toks = [w[0] for w in ws]
        for i in range(len(toks)):
            j = i
            matched = []
            for t in tgt:
                while j < len(toks) and toks[j] != t:
                    j += 1
                if j >= len(toks):
                    break
                matched.append(ws[j])
                j += 1
            if len(matched) != len(tgt):
                continue
            x1 = min(m[1] for m in matched); y1 = min(m[2] for m in matched)
            x2 = max(m[1] + m[3] for m in matched); y2 = max(m[2] + m[4] for m in matched)
            c = sum(m[5] for m in matched) / len(matched)
            line_txt = " ".join(toks)
            import difflib as _df
            sim = _df.SequenceMatcher(None, line_txt, " ".join(tgt)).ratio()
            cand = (round(sim, 3) * 100 + c / 100.0,
                    [(x1 + x2) // 2, (y1 + y2) // 2], [x1, y1, x2 - x1, y2 - y1])
            if best is None or cand[0] > best[0]:
                best = cand
            break
    if not best:
        return None
    return {"xy": best[1], "bbox": best[2], "conf": round(best[0], 1)}


def uia_find(node, target):
    """UIA_FIRST_V1: nadji kontrolu po imenu u uiatree (tacne koordinate)."""
    try:
        p = subprocess.run([GAMA, "hc", node, "uiatree"], capture_output=True, text=True, timeout=120)
        j = None
        for line in reversed((p.stdout or "").strip().splitlines()):
            try:
                d = json.loads(line)
                if isinstance(d, dict) and d.get("elements") is not None:
                    j = d
                    break
            except Exception:
                continue
        if not j:
            return None
        tgt = _norm(target)
        if not tgt:
            return None
        best = None
        for e in (j.get("elements") or []):
            name = _norm(e.get("name") or "")
            if not name:
                continue
            if name == tgt:
                score = 100
            elif tgt in name:
                score = 80
            elif name in tgt and len(name) >= 3:
                score = 60
            else:
                continue
            if str(e.get("type") or "").lower() == "button":
                score += 10
            if best is None or score > best[0]:
                best = (score, e)
        if not best:
            return None
        e = best[1]
        x, y = int(e.get("x") or 0), int(e.get("y") or 0)
        w, h = int(e.get("w") or 0), int(e.get("h") or 0)
        return {"xy": [x + w // 2, y + h // 2], "bbox": [x, y, w, h],
                "name": e.get("name"), "type": e.get("type"), "score": best[0]}
    except Exception:
        return None


OMNI = (os.environ.get("GAMA_OMNIPARSER_URL") or "http://127.0.0.1:18190").rstrip("/")


def _crop_text(path, bbox, pad=8):
    try:
        from PIL import Image
        im = Image.open(path).convert("RGB")
        x1, y1, x2, y2 = bbox
        box = (max(0, x1 - pad), max(0, y1 - pad), min(im.width, x2 + pad), min(im.height, y2 + pad))
        fd, tmp = tempfile.mkstemp(suffix=".png"); os.close(fd)
        c = im.crop(box)
        c = c.resize((max(1, c.width * 3), max(1, c.height * 3)))
        c.save(tmp)
        try:
            p = subprocess.run(["tesseract", tmp, "stdout", "-l", "hrv+eng", "--psm", "7"],
                               capture_output=True, text=True, timeout=60)
            return (p.stdout or "").strip()
        finally:
            try:
                os.unlink(tmp)
            except Exception:
                pass
    except Exception:
        return ""


def omni_parse(path):
    import base64
    import urllib.request
    b = base64.b64encode(open(path, "rb").read()).decode()
    req = urllib.request.Request(OMNI + "/parse", data=json.dumps({"image": b}).encode(),
                                 headers={"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(req, timeout=int(os.environ.get("GAMA_OMNI_TIMEOUT", "60"))))


def omni_find(path, target):
    """OMNIPARSER_V1: tekstualni boxovi + ikona iznad/ispod + crop-OCR razrjesavanje."""
    try:
        d = omni_parse(path)
    except Exception:
        return None
    if not isinstance(d, dict) or not d.get("ok"):
        return None
    import difflib
    tgt = _norm(target)
    if not tgt:
        return None
    els = d.get("elements") or []
    cands = []
    for e in els:
        lab_raw = str(e.get("label") or "")
        if lab_raw.startswith("icon_"):
            continue  # bez captiona, generican label
        if e.get("type") not in ("text", "icon"):
            continue
        lab = _norm(lab_raw)
        if not lab:
            continue
        sc = difflib.SequenceMatcher(None, lab, tgt).ratio()
        if e.get("type") == "text":
            sc += 0.02  # tekstualna labela ima prednost na izjednaceno
        if sc >= 0.72:
            cands.append((sc, e))
    if not cands:
        return None
    cands.sort(key=lambda x: (-x[0], int(x[1]["bbox"][1]), int(x[1]["bbox"][0])))
    top_sc = cands[0][0]
    group = [c for c in cands if c[0] >= top_sc - 0.15]
    chosen = cands[0][1]
    ambiguous = False
    # klasteruj bliske kandidate (tekst ispod ikone = isti element)
    alts = []
    for sc, e in group:
        b = e["bbox"]
        xy = [(b[0] + b[2]) // 2, (b[1] + b[3]) // 2]
        if any(abs(xy[0] - a["_x"]) < 100 and abs(xy[1] - a["_y"]) < 100 for a in alts):
            continue
        alts.append({"label": e.get("label"), "xy": xy, "_x": xy[0], "_y": xy[1],
                     "score": round(sc, 3)})
    ambiguous = len(alts) > 1
    x1, y1, x2, y2 = chosen["bbox"]
    cx, cy = (x1 + x2) // 2, (y1 + y2) // 2
    _crop_sim = None
    if chosen.get("type") == "text":
        _ct = _norm(_crop_text(path, chosen["bbox"]))
        _crop_sim = round(difflib.SequenceMatcher(None, _ct, tgt).ratio(), 3) if _ct else 0.0
    best_icon = None
    for ic in els:
        if ic.get("type") != "icon":
            continue
        ix1, iy1, ix2, iy2 = ic["bbox"]
        icx, icy = (ix1 + ix2) // 2, (iy1 + iy2) // 2
        if abs(icx - cx) <= 90 and abs(icy - cy) <= 220:
            dist = abs(icy - cy)
            if best_icon is None or dist < best_icon[0]:
                best_icon = (dist, ic)
    if best_icon:
        ib = best_icon[1]["bbox"]
        return {"xy": [(ib[0] + ib[2]) // 2, (ib[1] + ib[3]) // 2], "bbox": ib,
                "label": chosen.get("label"), "score": round(top_sc, 3), "icon": True,
                "match_type": "icon", "crop_sim": _crop_sim,
                "ambiguous": ambiguous, "alternatives": [{k: v for k, v in a.items() if not k.startswith("_")} for a in alts[:3]]}
    return {"xy": [cx, cy], "bbox": chosen["bbox"], "label": chosen.get("label"),
            "score": round(top_sc, 3), "icon": False,
            "match_type": "text", "crop_sim": _crop_sim,
            "ambiguous": ambiguous, "alternatives": [{k: v for k, v in a.items() if not k.startswith("_")} for a in alts[:3]]}


def do_click(node, x, y):
    p = subprocess.run([GAMA, "hc", "click", node, str(x), str(y)],
                       capture_output=True, text=True, timeout=90)
    raw = (p.stdout or "").strip()
    ok = False
    try:
        for ln in reversed(raw.splitlines()):
            j = json.loads(ln)
            if isinstance(j, dict):
                ok = bool(j.get("ok"))
                break
    except Exception:
        ok = False
    return ok, raw[:300]


def run(node, target, confirm=False, allow_dispecer=False):
    if not node or not target:
        return {"ok": False, "err": "node i target su obavezni"}
    if node == "dispecer" and confirm and not allow_dispecer:
        return {"ok": False, "err": "dispecer: potreban allow_dispecer=true za klik"}
    path = shot(node)
    if not path or not os.path.exists(path):
        return {"ok": False, "err": "nema screenshota", "node": node}
    hit = uia_find(node, target)
    if hit:
        x, y = hit["xy"]
        out = {"ok": True, "node": node, "target": target, "xy": [x, y],
               "provider": "uia", "uia_name": hit["name"], "uia_type": hit["type"],
               "bbox": hit["bbox"], "verified": {"ok": True, "via": "uia"},
               "clicked": False, "shot": path}
        if confirm:
            p = subprocess.run([GAMA, "hc", "click", node, str(x), str(y)],
                               capture_output=True, text=True, timeout=90)
            raw = (p.stdout or "").strip()
            ok_click = False
            try:
                for _ln in reversed(raw.splitlines()):
                    _j = json.loads(_ln)
                    if isinstance(_j, dict):
                        ok_click = bool(_j.get("ok"))
                        break
            except Exception:
                ok_click = False
            out["clicked"] = ok_click
            out["click_result"] = raw[:300]
            if not ok_click:
                out["ok"] = False
                out["err"] = "klik nije izvrsen na cvoru: %s" % raw[:160]
        return out
    hit = omni_find(path, target)
    if hit:
        x, y = hit["xy"]
        out = {"ok": True, "node": node, "target": target, "xy": [x, y],
               "provider": "omniparser", "omni_label": hit["label"], "omni_score": hit["score"],
               "bbox": hit["bbox"], "clicked": False, "shot": path,
               "ambiguous": bool(hit.get("ambiguous")),
               "match_type": hit.get("match_type"), "crop_sim": hit.get("crop_sim"),
               "alternatives": hit.get("alternatives") or []}
        _okv = (not hit.get("ambiguous")) and (
            hit.get("match_type") == "icon" or float(hit.get("crop_sim") or 0) >= 0.6)
        out["verified"] = {"ok": _okv, "via": "omniparser",
                           "crop_sim": hit.get("crop_sim"), "match_type": hit.get("match_type")}
        if confirm and hit.get("ambiguous"):
            out["ok"] = False
            out["err"] = "klik odbijen: labela je visestruka (vidi alternatives)"
            return out
        if confirm and not _okv:
            out["ok"] = False
            out["err"] = "klik odbijen: isjecak ne potvrdjuje labelu (crop_sim=%s)" % hit.get("crop_sim")
            return out
        if confirm:
            ok_click, raw = do_click(node, x, y)
            out["clicked"] = ok_click
            out["click_result"] = raw
            if not ok_click:
                out["ok"] = False
                out["err"] = "klik nije izvrsen na cvoru: %s" % raw[:160]
                return out
        return out
    hit = ocr_find(path, target)
    if hit:
        x, y = hit["xy"]
        out = {"ok": True, "node": node, "target": target, "xy": [x, y],
               "provider": "ocr_tsv", "ocr_conf": hit["conf"], "bbox": hit["bbox"],
               "verified": {"ok": True, "via": "ocr_tsv"}, "clicked": False, "shot": path}
        if confirm:
            ok_click, raw = do_click(node, x, y)
            out["clicked"] = ok_click
            out["click_result"] = raw
            if not ok_click:
                out["ok"] = False
                out["err"] = "klik nije izvrsen na cvoru: %s" % raw[:160]
                return out
        return out
    g = G.ground(path, target=target)
    if not g.get("ok"):
        return {"ok": False, "err": g.get("err") or "grounding nije nasao", "node": node,
                "shot": path, "tried": g.get("tried")}
    e = (g.get("elements") or [{}])[0]
    x, y = int(round(e.get("cx", 0))), int(round(e.get("cy", 0)))
    ver = crop_verify(path, x, y, target)
    out = {"ok": True, "node": node, "target": target, "xy": [x, y],
           "provider": g.get("provider"), "verified": ver, "clicked": False, "shot": path}
    if confirm and ver.get("ok"):
        ok_click, raw = do_click(node, x, y)
        out["clicked"] = ok_click
        out["click_result"] = raw
        if not ok_click:
            out["ok"] = False
            out["err"] = "klik nije izvrsen na cvoru: %s" % raw[:160]
            return out
    elif confirm:
        out["ok"] = False
        out["err"] = "klik odbijen: isjecak ne potvrdjuje label"
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("node")
    ap.add_argument("target")
    ap.add_argument("--confirm", action="store_true")
    ap.add_argument("--allow-dispecer", action="store_true")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    r = run(a.node, a.target, a.confirm, a.allow_dispecer)
    if a.json:
        print(json.dumps(r, ensure_ascii=False))
    else:
        if r.get("ok"):
            print("%s @%s -> (%d, %d) verified=%s clicked=%s" % (
                a.target, a.node, r["xy"][0], r["xy"][1],
                r["verified"].get("ok"), r["clicked"]))
        else:
            print("FAIL: %s" % r.get("err"))


if __name__ == "__main__":
    main()
