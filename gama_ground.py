#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gama_ground.py — VISION/CUA GROUNDING FALLBACK (S15 prototype, GAMA_GROUND_V1).

Namjena: kada `gama_perception.find()` (cisti tekst-match nad UIA+OCR) NE nadje
element (ikona bez teksta, canvas, Protected View, custom paint, los OCR), ovaj
modul pita VLM da vrati KOORDINATE (point/bbox) ili BROJ Set-of-Mark markice.

Ne dira produkciju: zove gama_perception.observe() (postojeca fuzija) i VLM
preko OpenAI-kompatibilnog endpointa. Rezultat je {"ok","x","y",...} spreman za
HC `tap x y`.

Model backend (fallback lanac, vidi _providers()):
  - primarno  : lumi-vl  Brev ivory, Qwen3.5-VL-8B + Stage-2 LoRA (8-bit)
                Vraca NORMALIZOVANE koordinate 0-1000 (ne piksele!). ~5 s / 2MP.
  - rezerva 1 : vast qwen2.5vl:7b  (NON-thinking, native grounding, apsolutni px)
  - rezerva 2 : gemini-3.8-flash   (harness vision provider #1, cloud)

KOORDINATE: slika iz `som`/`shot_fast` je iste rezolucije kao ekran (1600x1000
za kontabo). lumi-vl UVIJEK vraca normalizovano 0-1000 (provider flag "norm" ->
skalira se u piksele bez obzira na sirinu slike); Qwen2.5-VL vraca apsolutne
piksele, a <=1000 tretiramo kao normalizovano samo ako je slika >1000 px.
Parser podrzava oba.

CLI:
  python3 gama_ground.py point <node> "<upit>"          # VLM point grounding
  python3 gama_ground.py som   <node> "<upit>"          # Set-of-Mark ID grounding
  python3 gama_ground.py test  <node>                   # uporedni test vs find()
"""
import base64
import json
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gama_perception as P  # noqa: E402

# --- konfiguracija VLM backend-a -------------------------------------------
VAST_VLM = os.environ.get("GAMA_GROUND_VLM_URL", "http://127.0.0.1:11434/v1")
VAST_MODEL = os.environ.get("GAMA_GROUND_MODEL", "qwen2.5vl:7b")
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/openai"
GROUND_TO = float(os.environ.get("GAMA_GROUND_TIMEOUT", "90"))

# lumi-vl (Brev ivory): Qwen3.5-VL-8B + Stage-2 LoRA, OpenAI-compat (:8102).
# VAZNO: vraca NORMALIZOVANE koordinate 0-1000 i ima threading lock ->
# max 1 paralelan zahtjev (drugi cekaju). Zato: 1 pokusaj, bez hammer-retry.
LUMI_URL = os.environ.get("GAMA_GROUND_LUMI_URL", "http://127.0.0.1:8103/v1").rstrip("/")
LUMI_MODEL = os.environ.get("GAMA_GROUND_LUMI_MODEL", "lumi-vl")
LUMI_TO = float(os.environ.get("GAMA_GROUND_LUMI_TIMEOUT", "60"))
# filtar/redoslijed: npr. "vast,gemini" iskljucuje lumi; prazno = svi
GROUND_ORDER = [x.strip() for x in os.environ.get("GAMA_GROUND_PROVIDERS", "").split(",") if x.strip()]


def _providers():
    """Lista dictova {name,base,model,key,norm,to,max_tokens}; redoslijed = fallback."""
    out = [
        {"name": "lumi-vl", "base": LUMI_URL, "model": LUMI_MODEL, "key": "",
         "norm": True, "to": LUMI_TO, "max_tokens": 96},
        {"name": "lumi-vl-gw", "base": os.environ.get("GAMA_GROUND_LUMI_GW", "http://127.0.0.1:18090/v1").rstrip("/"), "model": LUMI_MODEL, "key": "", "norm": True, "to": LUMI_TO, "max_tokens": 96},
    ]
    try:
        cfg = json.load(open(P.HARNESS_JSON, encoding="utf-8-sig")) or {}
        for p in (cfg.get("vision") or []):
            base = str(p.get("base") or "").rstrip("/")
            if base and "generativelanguage" in base:
                out.append({"name": "gemini", "base": base,
                            "model": p.get("model") or "gemini-3.8-flash",
                            "key": p.get("key") or "", "norm": False,
                            "to": GROUND_TO, "max_tokens": 256})
    except Exception:
        pass
    if GROUND_ORDER:
        out = [pv for pv in out if pv["name"] in GROUND_ORDER]
        out.sort(key=lambda pv: GROUND_ORDER.index(pv["name"]))
    return out


def _vlm(prompt, b64, timeout=GROUND_TO, prompt_norm=None):
    """Pozovi VLM (image+text) -> (content, provider_dict) ili baci gresku.

    prompt_norm: varijanta prompta za providere koji traze normalizovane 0-1000
    koordinate (lumi-vl); provider bez "norm" dobija `prompt` (apsolutni px).
    """
    import requests
    b64 = b64.strip()
    if b64.startswith("data:"):
        url = b64
    else:
        url = "data:image/jpeg;base64," + b64
    last = None
    for pv in _providers():
        msgs = [{"role": "user", "content": [
            {"type": "text", "text": (prompt_norm if (pv["norm"] and prompt_norm) else prompt)},
            {"type": "image_url", "image_url": {"url": url}}]}]
        h = {"Content-Type": "application/json"}
        if pv["key"]:
            h["Authorization"] = "Bearer " + pv["key"]
        body = {"model": pv["model"], "messages": msgs, "temperature": 0,
                "max_tokens": pv.get("max_tokens") or 256}
        try:
            r = requests.post(pv["base"] + "/chat/completions", json=body, headers=h,
                              timeout=min(timeout, pv.get("to") or timeout))
            r.raise_for_status()
            j = r.json() or {}
            c = ((j.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
            if c.strip():
                return c, pv
            # thinking model (qwen3-vl): content prazan -> nije pouzdano
            last = "%s: prazan content (thinking model?)" % pv["name"]
        except Exception as e:
            last = "%s: %s" % (pv["name"], str(e)[:140])
    raise RuntimeError("VLM greska: %s" % last)


def _parse_point(txt, w, h, normalized=False):
    """Izvuci [x,y] iz VLM odgovora. Vrati (x,y,raw_json) ili None.

    Prihvata: {"point":[x,y]}, {"point_2d":[x,y]}, {"bbox":[x1,y1,x2,y2]},
    {"x":..,"y":..}, {"tool":"tap","args":{"x":..,"y":..}}, [x,y], (x, y), "x,y".
    normalized=True -> koordinate su UVIJEK 0-1000 (lumi-vl) i skaliraju se u
    piksele; inace se <=1000 skalira samo kad je slika veca od 1000 px.
    """
    t = (txt or "").strip()
    t = re.sub(r"^```(json)?|```$", "", t, flags=re.M).strip()
    pt = None
    try:
        j = json.loads(t)
        if isinstance(j, dict):
            pt = j.get("point") or j.get("point_2d") or j.get("bbox")
            if pt is None:
                a = j.get("args") if isinstance(j.get("args"), dict) else j
                if "x" in a and "y" in a:
                    pt = [a["x"], a["y"]]
        elif isinstance(j, (list, tuple)):
            pt = j
    except Exception:
        m = re.search(r"(\d{1,4})\s*,\s*(\d{1,4})", t)
        if m:
            pt = [m.group(1), m.group(2)]
    if not pt:
        return None
    try:
        vals = [float(v) for v in pt]
    except Exception:
        return None
    if len(vals) >= 4:              # bbox -> centar
        x = (vals[0] + vals[2]) / 2.0
        y = (vals[1] + vals[3]) / 2.0
    else:
        x, y = vals[0], vals[1]
    # normalizovano 0-1000 -> pikseli
    if normalized or (w > 1000 and x <= 1000 and y <= 1000):
        x, y = x / 1000.0 * w, y / 1000.0 * h
    return int(round(x)), int(round(y)), t[:200]


def _shrink(b64, w, h, max_pixels):
    """Smanji sliku na <= max_pixels (za brzi grounding). Vrati (b64, iw, ih)."""
    try:
        import base64 as _b, io as _i
        from PIL import Image as _I
        if not (w and h and w * h > max_pixels):
            return b64, w, h
        raw = _b.b64decode(b64)
        im = _I.open(_i.BytesIO(raw)).convert("RGB")
        k = (max_pixels / float(w * h)) ** 0.5
        nw, nh = max(64, int(w * k)), max(64, int(h * k))
        im = im.resize((nw, nh))
        out = _i.BytesIO()
        im.save(out, format="JPEG", quality=88)
        return _b.b64encode(out.getvalue()).decode(), nw, nh
    except Exception:
        return b64, w, h


def ground(node, query, timeout=GROUND_TO, max_pixels=None):
    """VLM point grounding: vrati centar elementa po PRIRODNOM opisu (bez teksta).

    {"ok":True,"x","y","raw","via","ms"} ili {"ok":False,"err"}.
    """
    t0 = time.time()
    o = P.observe(node, timeout=40)
    b64 = o.get("shot_b64")
    w = (o.get("size") or {}).get("w") or 1600
    h = (o.get("size") or {}).get("h") or 1000
    if not b64:
        return {"ok": False, "err": "nema snimka za %s" % node}
    prompt = ("You are a precise GUI grounding model. The screenshot is %dx%d pixels. "
              "Find the UI element matching this description: %r. "
              "Return ONLY compact JSON: {\"point\":[x,y]} with ABSOLUTE pixel "
              "coordinates of the element CENTER. No prose." % (w, h, query))
    prompt_norm = ("You are a precise GUI grounding agent. Coordinates are normalized "
                   "to a 0-1000 grid: x=0 is the LEFT edge, 1000 the RIGHT edge; "
                   "y=0 the TOP edge, 1000 the BOTTOM edge. "
                   "Find the UI element matching: %r. "
                   "Return ONLY compact JSON: "
                   "{\"tool\":\"tap\",\"args\":{\"x\":<0-1000>,\"y\":<0-1000>}}. No prose." % query)
    iw, ih = w, h
    if max_pixels:
        b64, iw, ih = _shrink(b64, w, h, int(max_pixels))
    try:
        c, pv = _vlm(prompt, b64, timeout, prompt_norm=prompt_norm)
        pr = _parse_point(c, w, h, normalized=pv["norm"])
    except Exception as e:
        return {"ok": False, "err": str(e)[:200], "node": node, "ms": int((time.time() - t0) * 1000)}
    if not pr:
        return {"ok": False, "err": "parser: nema koordinata u %r" % (c or "")[:120],
                "node": node, "ms": int((time.time() - t0) * 1000)}
    x, y, raw = pr
    return {"ok": True, "node": node, "x": x, "y": y, "score": None, "source": "vlm",
            "raw": raw, "via": pv["name"], "ms": int((time.time() - t0) * 1000)}


def ground_som(node, query, elements=None, shot_b64=None, size=None, timeout=GROUND_TO):
    """Set-of-Mark ID grounding: numerisi postojece boxove, VLM vrati BROJ.

    Koristi boxove koje perception vec ima (UIA+OCR) -> nulti trosak detekcije.
    Ako se proslijede i `elements` i `shot_b64` (iz istog observe()), NEMA novog
    snimanja -> samo 1 VLM poziv.
    {"ok":True,"x","y","id","text",...}.
    """
    t0 = time.time()
    els = elements
    b64 = shot_b64
    w = (size or {}).get("w") or 0
    h = (size or {}).get("h") or 0
    if els is None or not b64:
        o = P.observe(node, timeout=40)
        if els is None:
            els = o.get("elements") or []
        if not b64:
            b64 = o.get("shot_b64")
        if not w:
            w = (o.get("size") or {}).get("w") or 1600
            h = (o.get("size") or {}).get("h") or 1000
    cand = [e for e in els if (e.get("w") or 0) > 0 and (e.get("h") or 0) > 0]
    if not cand:
        return {"ok": False, "err": "nema boxova za SoM", "node": node}
    if not w:
        w, h = 1600, 1000
    listing = "\n".join(
        "%d: x=%d y=%d w=%d h=%d class=%s text=%r" %
        (i + 1, e["x"], e["y"], e.get("w", 0), e.get("h", 0), e.get("class", ""), e.get("text", "")[:40])
        for i, e in enumerate(cand))
    prompt = ("Below is a numbered list of UI elements on the screenshot. "
              "Return ONLY the NUMBER of the element that best matches: %r.\n"
              "Answer with a single integer.\n\n%s" % (query, listing))
    try:
        c, pv = _vlm(prompt, b64, timeout)
    except Exception as e:
        return {"ok": False, "err": str(e)[:200], "node": node}
    m = re.search(r"\d+", c or "")
    if not m:
        return {"ok": False, "err": "SoM: nema broja u %r" % (c or "")[:80], "node": node}
    idx = int(m.group(0)) - 1
    if not (0 <= idx < len(cand)):
        return {"ok": False, "err": "SoM: broj %d van opsega (1-%d)" % (idx + 1, len(cand)), "node": node}
    e = cand[idx]
    return {"ok": True, "node": node, "x": e["x"] + e["w"] // 2, "y": e["y"] + e["h"] // 2,
            "id": idx + 1, "text": e.get("text"), "class": e.get("class"),
            "source": "som-id", "via": pv["name"], "ms": int((time.time() - t0) * 1000)}


def _text_match_ok(q, t):
    """Da li tekst izabranog SoM elementa ima smisla za upit (blokira VLM halucinaciju ID-a)."""
    import difflib
    q = (q or "").lower().strip()
    t = (t or "").lower().strip()
    if not t or t.startswith("#"):
        return True
    if not q:
        return False
    if q in t or t in q:
        return True
    return difflib.SequenceMatcher(None, q, t).ratio() >= 0.45


def find_or_ground(node, text, elements=None, shot_b64=None, size=None,
                   min_score=0.8, allow_point=True, timeout=GROUND_TO):
    """Drop-in zamjena za perception.find(): tekst-match pa grounding fallback.

    Redoslijed (najjeftinije prvo):
      1) P.find(text)  — UIA+OCR tekst-match; prihvati samo score>=min_score
         (jer score 0.6 = 'element-tekst je podstring upita' = smece/FP).
      2) ground_som()  — isti boxovi + VLM bira ID (tacno, ~1 VLM poziv).
      3) ground()      — grubi VLM point (samo ako nema boxova i allow_point).
    Vrati isti oblik kao P.find (ok,x,y,source,...).
    """
    els = elements
    if els is None:
        o = P.observe(node, timeout=40)
        els = o.get("elements") or []
        shot_b64 = shot_b64 or o.get("shot_b64")
        size = size or o.get("size")
    f = P.find(node, text, elements=els)
    if f.get("ok") and (f.get("score") or 0) >= min_score:
        f["via"] = "text"
        return f
    # 2) SoM-ID
    s = ground_som(node, text, elements=els, shot_b64=shot_b64, size=size, timeout=timeout)
    if s.get("ok") and _text_match_ok(text, s.get("text")):
        return {"ok": True, "node": node, "x": s["x"], "y": s["y"], "source": "som-id",
                "text": s.get("text"), "class": s.get("class"), "score": None,
                "via": "som-id", "id": s.get("id"), "fallback_from": f.get("score")}
    if s.get("ok"):
        s = {"ok": False, "err": "som-id odbijen (tekst %r ne odgovara upitu)" % (s.get("text"),)}
    # 3) grubi point
    if allow_point:
        g = ground(node, text, timeout=timeout)
        if g.get("ok"):
            g["via"] = "vlm-point"
            return g
    return {"ok": False, "node": node, "err": "ni tekst ni grounding: %s" % s.get("err"),
            "text_score": f.get("score")}


def test(node="contabo"):
    """Uporedni test: tekst-match (find) vs VLM grounding na istim upitima."""
    print("== gama_ground test (%s) ==" % node)
    queries = [
        ("application menu / start button, top-left corner", None),
        ("file manager window title bar", "Desktop - Thunar"),
        ("desktop", "Desktop"),
        ("xfce panel / taskbar", "xfce4-panel"),
    ]
    for natural, textq in queries:
        print("\n- upit:", natural, ("  [text-match: %r]" % textq) if textq else "")
        if textq:
            f = P.find(node, textq)
            print("  find(%r) -> %s" % (textq, {k: f.get(k) for k in ("ok", "x", "y", "source", "score")}))
        g = ground(node, natural)
        print("  ground    -> %s" % {k: g.get(k) for k in ("ok", "x", "y", "ms", "err")})
    print("\n- SoM-ID:", ground_som(node, "the panel/taskbar element"))
    return 0


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "test"
    node = sys.argv[2] if len(sys.argv) > 2 else "contabo"
    try:
        if cmd == "point":
            print(json.dumps(ground(node, sys.argv[3]), ensure_ascii=False))
        elif cmd == "som":
            print(json.dumps(ground_som(node, sys.argv[3]), ensure_ascii=False))
        else:
            rc = test(node)
            sys.exit(rc)
    except Exception as e:
        print("greska: %s" % e)
        sys.exit(1)
