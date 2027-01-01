"""Extracted from gama_harness (gama_media_video); live harness context resolved at call time."""


def media_video(harness, prompt):
    """VIDEO_COMFY_V1: AnimateDiff (ComfyUI) if it works; otherwise image+ffmpeg zoom (always works)."""
    _h = harness
    DATA_DIR = _h.DATA_DIR
    _LAST_FILE = _h._LAST_FILE
    _video_from_image = _h._video_from_image
    log = _h.log
    os = _h.os
    try:
        import socket as _sk
        _b = os.environ.get("GAMA_COMFY_URL", "http://127.0.0.1:18188")
        _h = _b.split("//", 1)[-1].split("/")[0]
        _host, _port = (_h.split(":") + ["80"])[:2]
        _s = _sk.create_connection((_host, int(_port)), timeout=2)
        _s.close()
    except Exception:
        return _video_from_image(prompt)
    import json as _j, time as _t, urllib.request as _ur
    p = str(prompt or "").strip()
    if not p:
        return {"ok": False, "err": "no description"}
    base = os.environ.get("GAMA_COMFY_URL", "http://127.0.0.1:18188")
    wf = {
        "1": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": "v1-5-pruned-emaonly-fp16.safetensors"}},
        "2": {"class_type": "CLIPTextEncode", "inputs": {"text": p, "clip": ["1", 1]}},
        "3": {"class_type": "CLIPTextEncode", "inputs": {"text": "blurry, low quality", "clip": ["1", 1]}},
        "4": {"class_type": "EmptyLatentImage", "inputs": {"width": 512, "height": 512, "batch_size": 16}},
        "5": {"class_type": "ADE_AnimateDiffLoaderGen1", "inputs": {"model": ["1", 0],
              "model_name": "animatediff_lightning_4step_comfyui.safetensors", "beta_schedule": "autoselect"}},
        "6": {"class_type": "KSampler", "inputs": {"model": ["5", 0], "seed": int(_t.time()) % 1000000,
              "steps": 4, "cfg": 1.0, "sampler_name": "euler", "scheduler": "normal",
              "positive": ["2", 0], "negative": ["3", 0], "latent_image": ["4", 0], "denoise": 1.0}},
        "7": {"class_type": "VAEDecode", "inputs": {"samples": ["6", 0], "vae": ["1", 2]}},
        "8": {"class_type": "SaveAnimatedWEBP", "inputs": {"images": ["7", 0], "filename_prefix": "gama_video",
              "fps": 8, "lossless": False, "quality": 80, "method": "default"}},
    }
    try:
        rq = _ur.Request(base + "/prompt", data=_j.dumps({"prompt": wf}).encode(),
                         headers={"Content-Type": "application/json"})
        pid = _j.loads(_ur.urlopen(rq, timeout=15).read())["prompt_id"]
        for _ in range(90):
            _t.sleep(2)
            try:
                h = _j.loads(_ur.urlopen(base + "/history/" + pid, timeout=10).read())
            except Exception:
                continue
            o = (h.get(pid) or {}).get("outputs") or {}
            if "8" in o and o["8"].get("images"):
                im = o["8"]["images"][0]
                raw = _ur.urlopen(base + "/view?filename=%s&subfolder=%s&type=%s" % (
                    im["filename"], im.get("subfolder", ""), im.get("type", "output")), timeout=30).read()
                d = os.path.join(DATA_DIR, "out"); os.makedirs(d, exist_ok=True)
                fp = os.path.join(d, "vid_" + im["filename"])
                open(fp, "wb").write(raw)
                _LAST_FILE[0] = fp
                return {"ok": True, "file": fp, "bytes": len(raw), "file_marker": "[FILE: %s]" % fp,
                        "say": "AI video (16 frames, AnimateDiff Lightning).\n\n[FILE: %s]" % fp,
                        "download": "/download?path=" + fp, "via": "comfyui"}
    except Exception as e:
        try:
            log("VIDEO_COMFY_V1 fail (%s) -> image+ffmpeg fallback" % str(e)[:80])
        except Exception:
            pass
        return _video_from_image(prompt)
    return _video_from_image(prompt)


