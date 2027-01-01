"""Extracted from gama_harness (try_fast_send_file) into gama_core.fastpath.try_fast_send_file; live harness context resolved at call time."""


def try_fast_send_file(harness, text):
    """SEND_FILE_FP_V1 (2026-10-31): 'send/show <file> here/in chat' -> [FILE: path] without model/vision."""
    h = harness
    _GAMA_OUT_DIR = h._GAMA_OUT_DIR
    _re = h._re
    os = h.os
    try:
        t = str(text or "")
        tl = t.lower()
        if not any(k in tl for k in ("posalji", "pošalji", "poslji", "prikazi", "prikaži", "ovdje", "u chat", "attach", "prilo")):
            return None
        if any(k in tl for k in ("sta je na", "šta je na", "opisi", "opiši", "procitaj", "pročitaj", "ocr", "prepoznaj", "analiziraj")):
            return None
        m = _re.search(r"((?:/[\w.\-]+)+\.(?:png|jpe?g|webp|gif|pdf|xlsx?|docx?|pptx?|zip|tar|gz|mp3|ogg|wav|m4a|opus|mp4|webm|mov|mkv|txt|md|json|csv))", t, _re.I)
        if not m:
            return None
        rp = os.path.realpath(m.group(1))
        allow = [os.path.realpath(d) for d in ("/tmp", "/tmp/out", _GAMA_OUT_DIR, os.path.expanduser("~/gama_docs"), "workspace/out")]
        if not any(rp == a or rp.startswith(a + os.sep) for a in allow):
            return None
        if not os.path.exists(rp) or os.path.isdir(rp):
            return None
        return {"ok": True, "say": "Evo: [FILE: %s]" % rp, "via": "send_file_fp", "file": rp}
    except Exception:
        return None

