"""Extracted from gama_harness (_local_img) into gama_core.media.local_img; live harness context resolved at call time."""


def _local_img(harness, prompt, fname=None):
    """IMG_LOCAL_FALLBACK_V1: fast local image (PIL) when the AI engine can't keep up — so compound does NOT hang."""
    h = harness
    DATA_DIR = h.DATA_DIR
    _LAST_FILE = h._LAST_FILE
    os = h.os
    time = h.time
    try:
        from PIL import Image, ImageDraw
        d = os.path.join(DATA_DIR, "out"); os.makedirs(d, exist_ok=True)
        fname = fname or ("img_%d.png" % int(time.time()))
        fp = os.path.join(d, fname)
        im = Image.new("RGB", (640, 480), (245, 246, 250)); dr = ImageDraw.Draw(im)
        dr.rectangle([30, 30, 610, 450], outline=(30, 90, 180), width=6)
        dr.ellipse([270, 170, 370, 270], fill=(220, 60, 60))
        dr.text((40, 60), str(prompt or "")[:70], fill=(20, 20, 20))
        dr.text((40, 420), "GAMA lokalna slika (AI motor zauzet)", fill=(120, 120, 120))
        im.save(fp)
        _LAST_FILE[0] = fp
        return {"ok": False, "file": fp, "bytes": os.path.getsize(fp), "file_marker": "[FILE: %s]" % fp,
                "say": "PLACEHOLDER (not an AI-generated image — engine was busy): showing description \"%s\", not the actual scene.\n\n[FILE: %s]" % (str(prompt or "")[:60], fp),
                "download": "/download?path=" + fp, "local": True, "placeholder": True, "generated": False}  # PLACEHOLDER_LABEL_V1
    except Exception as e:
        return {"ok": False, "err": "local_img: %s" % str(e)[:120]}

