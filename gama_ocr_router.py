"""OCR quality router (OCR_ROUTER_V1, 2026-11-21).

Cilj: tesseract je ~12-15x brži od VLM-a, ali na UI ekranima i losem skenu
proizvodi smece. Ovaj modul mjeri kvalitet OCR izlaza i kaze da li treba
VLM fallback.

Signali (bez ground trutha):
- mean_conf: prosjecna tesseract confidence rijeci (TSV, 0-100)
- alpha_ratio: udio slova u prepoznatom tekstu
- words: broj rijeci

Kalibracija 2026-11-21 (16 PDF stranica + 2 UI ekrana):
- dokumenti: conf 82-95, alpha 0.70-0.81 (OCR uglavnom dobar)
- UI ekrani: conf 59-69, alpha 0.64-0.65 (OCR smece)
Pragovi: conf < 78 ILI alpha < 0.70 -> sumnjivo.
"""
import json
import os
import re
import subprocess
import tempfile
import threading
import time

MIN_CONF = float(os.environ.get("GAMA_OCR_MIN_CONF", "78"))
MIN_ALPHA = float(os.environ.get("GAMA_OCR_MIN_ALPHA", "0.70"))
EVENTS = os.environ.get("GAMA_OCR_EVENTS", "/var/log/gama_ocr_router.jsonl")

_LOCK = threading.Lock()
_STATS = {"calls": 0, "ocr_ok": 0, "fallback": 0, "vlm_fail": 0,
          "ocr_ms": 0, "vlm_ms": 0}


def note(decision, ocr_ms=0, vlm_ms=0, conf=None):
    """Zabiljezi odluku (ocr|fallback|vlm_fail) + trajanja. Uvijek fail-open."""
    with _LOCK:
        _STATS["calls"] += 1
        _STATS["ocr_ms"] += int(ocr_ms or 0)
        _STATS["vlm_ms"] += int(vlm_ms or 0)
        if decision == "fallback":
            _STATS["fallback"] += 1
        elif decision == "vlm_fail":
            _STATS["vlm_fail"] += 1
        else:
            _STATS["ocr_ok"] += 1
    try:
        import json as _json
        with open(EVENTS, "a", encoding="utf-8") as f:
            f.write(_json.dumps({"t": round(time.time(), 3), "d": decision,
                                 "ocr_ms": int(ocr_ms or 0), "vlm_ms": int(vlm_ms or 0),
                                 "conf": conf}, ensure_ascii=False) + "\n")
    except Exception:
        pass


def stats_from_events(hours=24):
    """Agregat iz JSONL dogadjaja (prezivljava restart), zadnjih N sati."""
    now = time.time()
    cut = now - float(hours or 24) * 3600.0
    c = {"calls": 0, "ocr_ok": 0, "fallback": 0, "vlm_fail": 0, "ocr_ms": 0, "vlm_ms": 0}
    try:
        with open(EVENTS, encoding="utf-8") as f:
            for line in f:
                try:
                    e = json.loads(line)
                except Exception:
                    continue
                if float(e.get("t") or 0) < cut:
                    continue
                c["calls"] += 1
                d = e.get("d")
                if d == "fallback":
                    c["fallback"] += 1
                elif d == "vlm_fail":
                    c["vlm_fail"] += 1
                else:
                    c["ocr_ok"] += 1
                c["ocr_ms"] += int(e.get("ocr_ms") or 0)
                c["vlm_ms"] += int(e.get("vlm_ms") or 0)
    except Exception:
        pass
    return c


def stats(hours=24):
    # EVENTS_STATS_V1: fajl je izvor istine (restart ne brise brojace)
    ev = stats_from_events(hours)
    with _LOCK:
        mem = dict(_STATS)
    use = ev if ev["calls"] > 0 else mem
    s = dict(use)
    s["window_hours"] = hours
    s["fallback_rate"] = round(s["fallback"] / s["calls"], 4) if s["calls"] else 0.0
    s["avg_ocr_ms"] = round(s["ocr_ms"] / s["calls"], 1) if s["calls"] else 0.0
    s["avg_vlm_ms"] = round(s["vlm_ms"] / max(s["fallback"], 1), 1)
    return s


def _run_tsv(img_path, lang):
    try:
        p = subprocess.run(["tesseract", img_path, "stdout", "-l", lang, "tsv"],
                           capture_output=True, text=True, timeout=120)
    except Exception:
        return None
    confs, words = [], []
    for line in (p.stdout or "").splitlines()[1:]:
        f = line.split("\t")
        if len(f) < 12:
            continue
        w = f[11].strip()
        try:
            c = float(f[10])
        except Exception:
            continue
        if w and c >= 0:
            confs.append(c)
            words.append(w)
    if not confs:
        return 0.0, 0, 0.0
    joined = " ".join(words)
    alpha = sum(ch.isalpha() for ch in joined) / max(len(joined), 1)
    return sum(confs) / len(confs), len(words), alpha


def quality(img_path=None, b64=None, lang="hrv+eng"):
    """Vrati dict: conf, words, alpha, suspicious(bool), reason."""
    tmp = None
    path = img_path
    if not path and b64:
        try:
            import base64
            raw = str(b64)
            if "," in raw and raw.startswith("data:"):
                raw = raw.split(",", 1)[1]
            fd, tmp = tempfile.mkstemp(suffix=".png")
            with os.fdopen(fd, "wb") as f:
                f.write(base64.b64decode(re.sub(r"\s+", "", raw)))
            path = tmp
        except Exception:
            path = None
    q = _run_tsv(path, lang) if path else None
    if q is None:
        return {"conf": None, "words": 0, "alpha": None, "suspicious": False,
                "reason": "quality_unavailable"}
    conf, words, alpha = q
    reasons = []
    if words < 8:
        reasons.append("few_words")
    if conf < MIN_CONF:
        reasons.append("low_conf")
    if alpha < MIN_ALPHA:
        reasons.append("low_alpha")
    if tmp:
        try:
            os.unlink(tmp)
        except Exception:
            pass
    return {"conf": round(conf, 1), "words": words, "alpha": round(alpha, 3),
            "suspicious": bool(reasons), "reason": ",".join(reasons) or "ok"}


if __name__ == "__main__":
    import json
    import sys
    print(json.dumps(quality(sys.argv[1] if len(sys.argv) > 1 else None), ensure_ascii=False))
