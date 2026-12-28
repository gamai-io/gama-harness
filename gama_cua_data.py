"""GAMA CUA dataset loop: automatic collection of training samples from operation.

Successful click via UIA/OCR/SoM = automatic label (exact bbox) -> training sample.
Miss = failures.jsonl (for human-labeling / analysis).

CLI:
  python3 gama_cua_data.py stats
  python3 gama_cua_data.py convert [--out /path/train.arrow] [--include-failures]
"""
import base64
import hashlib
import json
import os
import sys
import time

ROOT = os.path.expanduser(os.environ.get("GAMA_CUA_DATA", "~/.gamacode/gama_cua_data"))
IMG = os.path.join(ROOT, "images")
SAMPLES = os.path.join(ROOT, "samples.jsonl")
FAILURES = os.path.join(ROOT, "failures.jsonl")


def _ensure():
    os.makedirs(IMG, exist_ok=True)


def _phash(raw):
    """image dhash (32x18) -> short hex; captures identical screens with minor differences."""
    try:
        import io
        from PIL import Image
        im = Image.open(io.BytesIO(raw)).convert("L").resize((33, 32))
        px = list(im.getdata())
        bits = []
        for row in range(32):
            base = row * 33
            for col in range(32):
                bits.append(1 if px[base + col] > px[base + col + 1] else 0)
        h = 0
        for b in bits:
            h = (h << 1) | b
        return "%016x" % (h & ((1 << 64) - 1))
    except Exception:
        return ""


def _write_img(b64):
    _ensure()
    raw = base64.b64decode(b64)
    sha = hashlib.sha256(raw).hexdigest()[:24]
    p = os.path.join(IMG, sha + ".png")
    if not os.path.exists(p):
        with open(p, "wb") as f:
            f.write(raw)
    return p, sha


_SEEN = None


def _seen():
    global _SEEN
    if _SEEN is None:
        _SEEN = set()
        for r in _lines(SAMPLES) + _lines(FAILURES):
            _SEEN.add((r.get("sha"), (r.get("instruction") or "").lower()))
    return _SEEN


def _append(path, rec):
    _ensure()
    with open(path, "a") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def from_click(node, instruction, shot_b64, size, loc, verified, source=None):
    """Zapisi jedan pokusaj klika. Uspjeh -> samples.jsonl (auto-label), inace failures."""
    try:
        if not shot_b64:
            return None
        w = int((size or {}).get("w") or 0)
        h = int((size or {}).get("h") or 0)
        if not (w and h):
            return None
        path, sha = _write_img(shot_b64)
        x, y = int(loc.get("x") or 0), int(loc.get("y") or 0)
        bw, bh = int(loc.get("w") or 0), int(loc.get("h") or 0)
        bbox = None
        if bw > 0 and bh > 0:
            bbox = [max(0, x - bw // 2), max(0, y - bh // 2),
                    min(w, x + bw // 2), min(h, y + bh // 2)]
        src = source or loc.get("source") or ""
        raw_img = base64.b64decode(shot_b64)
        ph = _phash(raw_img)
        key = (ph or sha, (instruction or "").lower())
        if key in _seen():
            return None
        _seen().add(key)
        rec = {"ts": int(time.time()), "node": node, "instruction": instruction,
               "image": path, "sha": sha, "phash": ph, "size": [w, h],
               "point": [x, y], "bbox_px": bbox, "source": src,
               "verified": bool(verified), "score": loc.get("score")}
        ok = bool(verified) and bbox and src in ("uia", "ocr", "som-id", "omni")
        if ok:
            rec["normalized_bbox"] = [round(bbox[0] / w, 4), round(bbox[1] / h, 4),
                                      round(bbox[2] / w, 4), round(bbox[3] / h, 4)]
            _append(SAMPLES, rec)
        else:
            _append(FAILURES, rec)
        return ok
    except Exception as e:
        print("CUA_DATA_ERR", repr(e)[:160], flush=True)
        return None


def _lines(path):
    if not os.path.exists(path):
        return []
    out = []
    with open(path) as f:
        for ln in f:
            ln = ln.strip()
            if ln:
                try:
                    out.append(json.loads(ln))
                except Exception:
                    pass
    return out


def stats():
    s, f = _lines(SAMPLES), _lines(FAILURES)
    by_src = {}
    for r in s:
        by_src[r.get("source")] = by_src.get(r.get("source"), 0) + 1
    by_node = {}
    for r in s:
        by_node[r.get("node")] = by_node.get(r.get("node"), 0) + 1
    return {"ok": True, "samples": len(s), "failures": len(f),
            "by_source": by_src, "by_node": by_node, "root": ROOT}


def convert(out, include_failures=False, repeat=1, nodes=None):
    import pyarrow as pa
    rows = _lines(SAMPLES)
    if nodes:
        rows = [r for r in rows if (r.get("node") or "") in nodes]
    if include_failures:
        rows += [r for r in _lines(FAILURES) if r.get("bbox_px")]
    imgs, prompts, nbb, boxes = [], [], [], []
    seen = set()
    for r in rows:
        key = (r.get("sha"), r.get("instruction"))
        if key in seen:
            continue
        seen.add(key)
        try:
            b = open(r["image"], "rb").read()
        except Exception:
            continue
        nb = r.get("normalized_bbox")
        if not nb and r.get("bbox_px"):
            w, h = r["size"]
            bb = r["bbox_px"]
            nb = [bb[0] / w, bb[1] / h, bb[2] / w, bb[3] / h]
        if not nb:
            continue
        imgs.append({"bytes": b, "path": None})
        prompts.append(str(r.get("instruction") or ""))
        nbb.append([float(v) for v in nb])
        boxes.append([int(v) for v in r["bbox_px"]])
    if repeat > 1:
        imgs = imgs * repeat
        prompts = prompts * repeat
        nbb = nbb * repeat
        boxes = boxes * repeat
    bins = [x["bytes"] for x in imgs]
    st = pa.StructArray.from_arrays(
        [pa.array(bins, type=pa.binary()), pa.array([None] * len(bins), type=pa.string())],
        names=["bytes", "path"])
    offsets = pa.array(list(range(len(bins) + 1)), type=pa.int32())
    tab = pa.table({
        "images": pa.ListArray.from_arrays(offsets, st),
        "prompt": pa.array(prompts, type=pa.string()),
        "normalized_bbox": pa.array(nbb, type=pa.list_(pa.float32(), 4)),
        "bbox": pa.array(boxes, type=pa.list_(pa.int32(), 4)),
    })
    with pa.OSFile(out, "wb") as sink:
        with pa.ipc.new_stream(sink, tab.schema) as w:
            w.write_table(tab)
    return {"ok": True, "out": out, "rows": tab.num_rows}


if __name__ == "__main__":
    a = sys.argv[1:]
    if not a or a[0] == "stats":
        print(json.dumps(stats(), ensure_ascii=False))
    elif a[0] == "convert":
        out = "~/.gamacode/gama_cua_data/train.arrow"
        inc = "--include-failures" in a
        rep = int(a[a.index("--repeat") + 1]) if "--repeat" in a else 1
        nodes = a[a.index("--nodes") + 1].split(",") if "--nodes" in a else None
        if "--out" in a:
            out = a[a.index("--out") + 1]
        print(json.dumps(convert(out, inc, rep, nodes), ensure_ascii=False))
    else:
        print(json.dumps({"ok": False, "err": "stats|convert"}))