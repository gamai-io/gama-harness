"""Extracted from gama_harness (gama_comfy_img); live harness context resolved at call time."""


def comfy_img(harness, prompt, base=None, steps=18, timeout=60):
    _h = harness
    DATA_DIR = _h.DATA_DIR
    _LAST_FILE = _h._LAST_FILE
    os = _h.os
    base = base or os.environ.get("GAMA_COMFY_URL", "http://127.0.0.1:18188")
    """COMFY_IMG_V1: AI slika preko Vast ComfyUI (GPU, SDXL) — brzo, bez motora."""
    import json as _j, uuid as _u, time as _t, urllib.request as _ur
    p = str(prompt or "").strip()
    if not p:
        return {"ok": False, "err": "no description"}
    wf = {
        "4": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": "v1-5-pruned-emaonly-fp16.safetensors"}},
        "5": {"class_type": "EmptyLatentImage", "inputs": {"width": 512, "height": 512, "batch_size": 1}},
        "6": {"class_type": "CLIPTextEncode", "inputs": {"text": p, "clip": ["4", 1]}},
        "7": {"class_type": "CLIPTextEncode", "inputs": {"text": "blurry, low quality, text, watermark", "clip": ["4", 1]}},
        "3": {"class_type": "KSampler", "inputs": {"seed": int(_t.time()) % 1000000, "steps": steps, "cfg": 7.0,
              "sampler_name": "euler", "scheduler": "normal", "denoise": 1.0, "model": ["4", 0],
              "positive": ["6", 0], "negative": ["7", 0], "latent_image": ["5", 0]}},
        "8": {"class_type": "VAEDecode", "inputs": {"samples": ["3", 0], "vae": ["4", 2]}},
        "9": {"class_type": "SaveImage", "inputs": {"filename_prefix": "gama", "images": ["8", 0]}},
    }
    try:
        cid = str(_u.uuid4())
        rq = _ur.Request(base + "/prompt", data=_j.dumps({"prompt": wf, "client_id": cid}).encode(),
                         headers={"Content-Type": "application/json"})
        pid = _j.loads(_ur.urlopen(rq, timeout=15).read())["prompt_id"]
        for _ in range(int(timeout)):
            _t.sleep(1)
            try:
                h = _j.loads(_ur.urlopen(base + "/history/" + pid, timeout=8).read())
            except Exception:
                continue
            o = (h.get(pid) or {}).get("outputs") or {}
            if "9" in o and o["9"].get("images"):
                im = o["9"]["images"][0]
                raw = _ur.urlopen(base + "/view?filename=%s&subfolder=%s&type=%s" % (
                    im["filename"], im.get("subfolder", ""), im.get("type", "output")), timeout=20).read()
                if raw[:8].startswith(b"\x89PNG") or raw[:2] == b"\xff\xd8":
                    d = os.path.join(DATA_DIR, "out"); os.makedirs(d, exist_ok=True)
                    fp = os.path.join(d, "ai_" + im["filename"])
                    open(fp, "wb").write(raw)
                    _LAST_FILE[0] = fp
                    return {"ok": True, "file": fp, "bytes": len(raw), "file_marker": "[FILE: %s]" % fp,
                            "say": "AI slika (GPU).\n\n[FILE: %s]" % fp, "download": "/download?path=" + fp, "via": "comfyui"}
    except Exception as e:
        return {"ok": False, "err": "comfy: %s" % str(e)[:120]}
    return {"ok": False, "err": "comfy: timeout"}


