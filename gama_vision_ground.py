#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gama_vision_ground.py — VISION GROUNDING za naše HC "oči" (VISION_GROUND_V2).

Cilj (UI-TARS / OmniParser obrazac): iz slike ekrana napraviti NUMERISANE
klikabilne elemente {i, label, bbox, cx, cy}. Klik se onda radi po BROJU, ne po
pikselu -> tačnost se skida s modela.

Provajderi (auto):
  1. omniparser  — GPU servis (OmniParser v3, YOLO ikone + Florence-2 opisi),
                   PRVI kad je GAMA_OMNIPARSER_URL postavljen (najtačniji za UI)
  2. qwen-vl     — vision model preko GAMA motora; tvrdi timeout 15 s (env)
  3. ocr         — tesseract (riječi + koordinate) — uvijek dostupan fallback

V2 (2026-11-12): auto nikad ne visi ~200 s; qwen-vl 15 s pa OCR; omniparser
se preskače kad env nije postavljen; rezultat uvijek nosi "provider" i "tried".

Upotreba:
  python3 gama_vision_ground.py <slika.png> [--provider auto|omniparser|qwen-vl|ocr] [--json]
  python3 gama_vision_ground.py <slika.png> --click 3   -> vraća [cx,cy] za 3. element
"""
import sys, os, json, re, base64, argparse, urllib.request

MOTOR = os.environ.get("GAMA_MOTOR", "http://127.0.0.1:8000")
VLM_URL = os.environ.get("GAMA_VLM_URL", "http://127.0.0.1:18090/v1/chat/completions")
VLM = os.environ.get("GAMA_VLM", "lumi-vl")
OMNI = os.environ.get("GAMA_OMNIPARSER_URL", "").rstrip("/")

def _omni():
    """Dynamicno citanje env-a (testovi i runtime promjena bez reloada)."""
    return os.environ.get("GAMA_OMNIPARSER_URL", "").rstrip("/")


def _env_timeout(name, default):
    try:
        v = float(os.environ.get(name, "") or default)
    except Exception:
        v = float(default)
    return max(1.0, v)


# qwen-vl: kratak, tvrd timeout da auto nikad ne blokira (VISION_TIMEOUT_V2)
QWEN_TIMEOUT = _env_timeout("GAMA_VISION_QWEN_TIMEOUT", 15)
OMNI_TIMEOUT = _env_timeout("GAMA_VISION_OMNI_TIMEOUT", 15)
OCR_TIMEOUT = _env_timeout("GAMA_VISION_OCR_TIMEOUT", 20)


def _b64(path):
    return base64.b64encode(open(path, "rb").read()).decode()


def _post(url, body, timeout=120):
    req = urllib.request.Request(url, data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    return json.loads(urllib.request.urlopen(req, timeout=timeout).read().decode("utf-8", "replace"))


def _err(e):
    """Kratka, JSON-serijalizabilna oznaka greške (timeout / HTTP / ...)."""
    try:
        import socket
        if isinstance(e, socket.timeout):
            return "timeout"
    except Exception:
        pass
    name = type(e).__name__
    if name in ("timeout", "TimeoutError"):
        return "timeout"
    s = str(e).strip().replace("\n", " ")
    return (name + ": " + s)[:120] if s else name


# ---------------- provideri ----------------
def via_omniparser(img_b64):
    j = _post(_omni() + "/parse", {"image": img_b64}, timeout=OMNI_TIMEOUT)
    els = []
    for k, e in enumerate(j.get("elements") or j.get("parsed_content_list") or [], 1):
        b = e.get("bbox") or e.get("box") or [0, 0, 0, 0]
        els.append({"i": k, "label": (e.get("label") or e.get("content") or e.get("text") or "")[:80],
                    "bbox": b, "cx": (b[0] + b[2]) / 2, "cy": (b[1] + b[3]) / 2})
    return els


def via_qwen_vl(img_b64, w, h):
    sysp = ("Ti si UI grounding model. Sa slike ekrana vrati SAMO JSON niz interaktivnih elemenata "
            "(dugmad, polja, linkovi, ikone): [{\"label\":\"tekst\",\"bbox\":[x,y,w,h]}]. "
            "Koordinati su u pikselima slike veličine %dx%d. Bez teksta prije/poslije." % (w, h))
    txt = ""
    # 1) OpenAI-kompatibilan VLM endpoint (LUMI-VL na Crusoe L40S :18090) — primarni
    try:
        body = {"model": VLM, "max_tokens": 200, "temperature": 0.1, "messages": [
            {"role": "system", "content": sysp},
            {"role": "user", "content": [
                {"type": "text", "text": "Vrati elemente kao JSON niz."},
                {"type": "image_url", "image_url": {"url": "data:image/png;base64," + img_b64}}]}]}
        j = _post(VLM_URL, body, timeout=QWEN_TIMEOUT)
        txt = (j.get("choices", [{}])[0].get("message", {}) or {}).get("content", "")
    except Exception:
        txt = ""
    # 2) fallback: GAMA motor /v1/vision
    if not txt:
        try:
            j = _post(MOTOR + "/v1/vision", {"images": [img_b64], "prompt": sysp}, timeout=QWEN_TIMEOUT)
            txt = j.get("description") or ""
        except Exception:
            txt = ""
    arr = []
    try:
        m = re.search(r"\[\s*\{.*\}\s*\]", txt or "", re.S)
        if m:
            arr = json.loads(m.group(0))
    except Exception:
        arr = []
    if not arr and txt:
        # LUMI_VL_CUA_PARSE_V1: podrzi CUA objekt format {"button":{"label":"...","bbox":[x1,y1,x2,y2]},...}
        for m2 in re.finditer(r'\{[^{}]*"label"\s*:\s*"([^"]+)"[^{}]*"bbox"\s*:\s*\[\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\][^{}]*\}', txt):
            arr.append({"label": m2.group(1), "bbox": [int(m2.group(2)), int(m2.group(3)), int(m2.group(4)), int(m2.group(5))]})
    els = []
    for k, e in enumerate(arr, 1):
        b = e.get("bbox") or e.get("box") or [0, 0, 0, 0]
        if len(b) < 4:
            continue
        els.append({"i": k, "label": str(e.get("label") or e.get("text") or "")[:80],
                    "bbox": b, "cx": (b[0] + b[2]) / 2, "cy": (b[1] + b[3]) / 2})
    return els


def via_ocr(path):
    import subprocess, csv, io
    els = []
    try:
        out = subprocess.run(["tesseract", path, "stdout", "-l", "bos+eng", "tsv"],
                             capture_output=True, timeout=OCR_TIMEOUT).stdout.decode("utf-8", "replace")
        rd = csv.DictReader(io.StringIO(out), delimiter="\t")
        k = 0
        for row in rd:
            t = (row.get("text") or "").strip()
            if len(t) < 2:
                continue
            try:
                x, y, w, h = int(row["left"]), int(row["top"]), int(row["width"]), int(row["height"])
            except Exception:
                continue
            k += 1
            els.append({"i": k, "label": t[:80], "bbox": [x, y, w, h], "cx": x + w / 2, "cy": y + h / 2})
    except Exception as e:
        return [], _err(e)
    return els, ""


def _auto_providers():
    """auto: omniparser (GPU, najtačniji) -> qwen-vl(15s) -> OCR.
    OmniParser ide PRVI samo kad je GAMA_OMNIPARSER_URL podešen; inače qwen-vl -> OCR.
    (dokaz 2026-11-12: omniparser locira pravi 'Pošalji', OCR ga maši ili lažno pogodi)"""
    provs = ["omniparser", "qwen-vl", "ocr"] if _omni() else ["qwen-vl", "ocr"]
    return provs


LUMI_VL = os.environ.get("GAMA_LUMI_VL_URL") or os.environ.get("GAMA_VLM_URL") or "http://127.0.0.1:8102/v1/chat/completions"


def via_lumi_vl_target(img_b64, w, h, target):
    """LUMI_VL_TARGET_V1 (2026-11-21): jedan element po opisu preko lumi-vl.

    lumi-vl vraca {"point_2d":[x,y]} u 0-1000 mrezi kad je slika veca od 1000 px;
    ovdje se prevodi u piksele. Dokaz: 'Spremi' -> 558,614 => 857,530 px (1536x864).
    """
    body = {"model": os.environ.get("GAMA_LUMI_VL_MODEL", "lumi-vl"),
            "max_tokens": 64, "temperature": 0,
            "messages": [{"role": "user", "content": [
                {"type": "text", "text": ('Lokacija elementa "%s" na slici. '
                                          'Vrati samo JSON {"point_2d":[x,y]} u mrezi 0-1000.' % str(target))},
                {"type": "image_url", "image_url": {"url": "data:image/png;base64," + img_b64}}]}]}
    j = _post(LUMI_VL, body, timeout=_env_timeout("GAMA_LUMI_VL_TIMEOUT", 30))
    try:
        txt = ((j.get("choices") or [{}])[0].get("message") or {}).get("content", "")
    except Exception:
        return []
    nums = []
    try:
        _obj = json.loads(str(txt))
        if isinstance(_obj, dict):
            for _k in ("point_2d", "point", "center", "bbox_2d", "bbox"):
                _v = _obj.get(_k)
                if isinstance(_v, (list, tuple)) and len(_v) >= 2:
                    nums = [float(_v[0]), float(_v[1])]
                    break
    except Exception:
        nums = []
    if not nums:
        _m = re.search(r"\[\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)", str(txt))
        if _m:
            nums = [float(_m.group(1)), float(_m.group(2))]
    if len(nums) < 2:
        return []
    x, y = nums[0], nums[1]
    if x <= 1000 and y <= 1000 and (w > 1000 or h > 1000):
        x, y = x * w / 1000.0, y * h / 1000.0
    x = max(0.0, min(w - 1.0, x))
    y = max(0.0, min(h - 1.0, y))
    return [{"i": 1, "label": str(target), "bbox": [int(x), int(y), 0, 0],
             "cx": round(x, 1), "cy": round(y, 1), "raw": str(txt)[:120]}]


def ground(path, provider="auto", target=""):
    img_b64 = _b64(path)
    # dimenzije slike
    w = h = 0
    try:
        from PIL import Image
        w, h = Image.open(path).size
    except Exception:
        pass
    if target:
        tried, errors = ["lumi-vl"], {}
        try:
            els = via_lumi_vl_target(img_b64, w, h, target)
            if els:
                return {"ok": True, "provider": "lumi-vl", "w": w, "h": h, "count": len(els),
                        "elements": els, "tried": tried, "errors": errors, "target": target}
        except Exception as e:
            errors["lumi-vl"] = _err(e)
        return {"ok": False, "provider": None, "tried": tried, "errors": errors,
                "err": "lumi-vl nije vratio koordinate", "w": w, "h": h, "target": target}
    provs = [provider] if provider != "auto" else _auto_providers()
    tried, errors = [], {}
    for p in provs:
        if p == "omniparser" and not _omni():
            # env check: nije podešen -> ne zovi ga
            continue
        tried.append(p)
        try:
            if p == "omniparser":
                els = via_omniparser(img_b64)
            elif p == "qwen-vl":
                els = via_qwen_vl(img_b64, w, h)
            elif p == "ocr":
                els, err = via_ocr(path)
                if err:
                    errors[p] = err
            else:
                continue
            if els:
                return {"ok": True, "provider": p, "w": w, "h": h, "count": len(els),
                        "elements": els, "tried": tried, "errors": errors}
        except Exception as e:
            errors[p] = _err(e)
            continue
    return {"ok": False, "provider": None, "tried": tried, "errors": errors,
            "err": "nijedan grounding provajder nije vratio elemente", "w": w, "h": h}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("image")
    ap.add_argument("--provider", default="auto")
    ap.add_argument("--click", type=int, default=0)
    ap.add_argument("--target", default="")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    r = ground(a.image, a.provider, target=a.target)
    if a.target and a.json:
        print(json.dumps(r, ensure_ascii=False)[:4000])
        return
    if a.target and not a.json:
        if r.get("ok"):
            e = r["elements"][0]
            print("%s -> (%d, %d) provider=%s" % (a.target, round(e["cx"]), round(e["cy"]), r.get("provider")))
        else:
            print("nije nadjeno: %s" % r.get("err"))
        return
    if a.click and r.get("ok"):
        for e in r["elements"]:
            if e["i"] == a.click:
                print(json.dumps({"ok": True, "click": a.click, "label": e["label"],
                                  "xy": [round(e["cx"]), round(e["cy"])]}, ensure_ascii=False))
                return
        print(json.dumps({"ok": False, "err": "nema elementa #%d" % a.click}, ensure_ascii=False))
        return
    if a.json:
        print(json.dumps(r, ensure_ascii=False)[:12000])
    else:
        print("provider=%s ok=%s count=%s (%dx%d)" % (r.get("provider"), r.get("ok"), r.get("count"), r.get("w", 0), r.get("h", 0)))
        for e in (r.get("elements") or [])[:20]:
            print("  %2d %-40s @(%d,%d)" % (e["i"], e["label"][:40], e["cx"], e["cy"]))


if __name__ == "__main__":
    main()
