"""Extracted from gama_harness (gama_tts_save); live harness context resolved at call time."""


def tts_save(harness, text):
    h = harness
    DATA_DIR = h.DATA_DIR
    _voice_tts = h._voice_tts
    log = h.log
    os = h.os
    requests = h.requests
    time = h.time
    # VOICE_FIRST_V1: gamacode-voice neural (bs-BA) first; piper/edge as fallback.
    _v = _voice_tts(text)
    if _v.get("ok"):
        return _v
    # PIPER_TTS_LOCAL_V1: offline TTS first; cloud :8096/edge only as fallback.
    try:
        import subprocess as _sp
        _voice = os.path.expanduser(os.environ.get("GAMA_PIPER_VOICE", "~/.gamacode-tts/voices/sr_RS-serbski_institut-medium.onnx"))
        _cfg = _voice + ".json"
        _bin = os.path.expanduser(os.environ.get("GAMA_PIPER_BIN", "~/.gamacode-tts/bin/python"))
        _wav = os.path.join(DATA_DIR, "out", "say_%d_%d.wav" % (int(time.time() * 1000), os.getpid()))
        _mp3 = _wav[:-4] + ".mp3"
        os.makedirs(os.path.dirname(_wav), exist_ok=True)
        _r = _sp.run([_bin, "-m", "piper", "-m", _voice, "-c", _cfg, "-f", _wav],
                     input=str(text), text=True, timeout=60,
                     stdout=_sp.DEVNULL, stderr=_sp.DEVNULL)
        if _r.returncode == 0 and os.path.exists(_wav) and os.path.getsize(_wav) > 0:
            _f = _sp.run(["ffmpeg", "-y", "-loglevel", "error", "-i", _wav, "-c:a", "libmp3lame", "-q:a", "5", _mp3],
                         timeout=60, stdout=_sp.DEVNULL, stderr=_sp.DEVNULL)
            _outp = _mp3 if _f.returncode == 0 and os.path.exists(_mp3) and os.path.getsize(_mp3) > 0 else _wav
            try: os.remove(_wav if _outp == _mp3 else _mp3)
            except Exception: pass
            return {"ok": True, "path": _outp, "file": _outp, "bytes": os.path.getsize(_outp),
                    "via": "piper-offline", "file_marker": "[FILE: %s]" % _outp,
                    "say": "Voice message (offline).\n[FILE: %s]" % _outp}
    except Exception as _pe:
        try: log("PIPER_TTS_LOCAL_V1 skip: %s" % str(_pe)[:120])
        except Exception: pass
    if requests is None:
        return {"ok": False, "err": "requests is not installed"}
    try:
        r = requests.post("http://127.0.0.1:8096/tts",
                          data={"text": str(text), "voice": "bs-BA-GoranNeural"}, timeout=90)
        if r.ok and r.content:
            p = os.path.join(DATA_DIR, "out", "say_%d_%d.mp3" % (int(time.time() * 1000), os.getpid()))
            try:
                os.makedirs(os.path.dirname(p), exist_ok=True)
            except Exception:
                pass
            with open(p, "wb") as f:
                f.write(r.content)
            return {"ok": True, "path": p, "file": p, "bytes": len(r.content),
                    "file_marker": "[FILE: %s]" % p, "say": "Voice message.\n[FILE: %s]" % p}
        try:
            import subprocess as _sp
            _po = os.path.join(DATA_DIR, "out", "say_%d_%d.mp3" % (int(time.time() * 1000), os.getpid()))
            os.makedirs(os.path.dirname(_po), exist_ok=True)
            _sp.run(["edge-tts", "--voice", "bs-BA-GoranNeural", "--text", str(text), "--write-media", _po],
                    timeout=90, stdout=_sp.DEVNULL, stderr=_sp.DEVNULL)
            if os.path.exists(_po) and os.path.getsize(_po) > 0:
                return {"ok": True, "path": _po, "file": _po, "bytes": os.path.getsize(_po),
                        "file_marker": "[FILE: %s]" % _po, "say": "Voice message.\n[FILE: %s]" % _po}
        except Exception as _ee:
            pass
        return {"ok": False, "err": "tts http %s" % r.status_code}
    except Exception as e:
        return {"ok": False, "err": "tts: %s" % e}


