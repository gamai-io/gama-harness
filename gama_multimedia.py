#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gama_multimedia — transkripcija zvuka i analiza slika na Crusoe L40S."""
import base64
import json
import mimetypes
import os
import urllib.request

VLM_URL = os.environ.get("GAMA_VLM_URL", "http://127.0.0.1:18090/v1/chat/completions")
VLM_MODEL = os.environ.get("GAMA_VLM", "lumi-vl")
WHISPER_URL = os.environ.get("GAMA_WHISPER_URL", "http://127.0.0.1:18090/v1/audio/transcriptions")


def transcribe(audio_path, timeout=45):
    """Transcribes an audio file via whisper-small on Crusoe L40S (:18090)."""
    if not audio_path or not os.path.exists(audio_path):
        return "[Greška: audio fajl ne postoji]"
    try:
        filename = os.path.basename(audio_path)
        mime = mimetypes.guess_type(audio_path)[0] or "audio/wav"
        with open(audio_path, "rb") as f:
            file_data = f.read()

        # Pure Python multipart/form-data encoder
        boundary = "----GamaMultipartBoundary" + os.urandom(16).hex()
        parts = []
        parts.append(f"--{boundary}\r\n"
                     f'Content-Disposition: form-data; name="model"\r\n\r\n'
                     f"whisper-small\r\n")
        parts.append(f"--{boundary}\r\n"
                     f'Content-Disposition: form-data; name="file"; filename="{filename}"\r\n'
                     f"Content-Type: {mime}\r\n\r\n")

        body = bytearray()
        for p in parts:
            body.extend(p.encode("utf-8"))
        body.extend(file_data)
        body.extend(f"\r\n--{boundary}--\r\n".encode())

        req = urllib.request.Request(
            WHISPER_URL,
            data=body,
            headers={
                "Content-Type": f"multipart/form-data; boundary={boundary}",
                "Content-Length": str(len(body))
            },
            method="POST"
        )
        with urllib.request.urlopen(req, timeout=timeout) as r:
            resp = json.loads(r.read().decode("utf-8", "replace"))
            return str(resp.get("text") or "").strip()
    except Exception as e:
        return f"[Transkripcija nije uspjela: {type(e).__name__} {str(e)[:100]}]"


def analyze_image(img_path, prompt=None, timeout=45):
    """Analyzes an image via lumi-vl on Crusoe L40S (:18090) and returns a description."""
    if not img_path or not os.path.exists(img_path):
        return "[Greška: slika ne postoji]"
    try:
        mime = mimetypes.guess_type(img_path)[0] or "image/png"
        with open(img_path, "rb") as f:
            img_b64 = base64.b64encode(f.read()).decode("utf-8")

        sysp = ("Ti si vizuelni asistent. Odgovaraj OBIČNIM TEKSTOM na bosanskom jeziku. "
                "NIKADA ne vraćaj JSON, alate, koordinate ni bbox. Ako te pitaju šta vidiš — opiši riječima.")
        body = {
            "model": VLM_MODEL,
            "max_tokens": 800,
            "temperature": 0.2,
            "messages": [
                {"role": "system", "content": sysp},
                {"role": "user", "content": [
                    {"type": "text", "text": str(prompt or "Opiši šta vidiš na ovoj slici.")},
                    {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{img_b64}"}}
                ]}
            ]
        }
        req = urllib.request.Request(
            VLM_URL,
            data=json.dumps(body).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST"
        )
        with urllib.request.urlopen(req, timeout=timeout) as r:
            resp = json.loads(r.read().decode("utf-8", "replace"))
            choices = resp.get("choices") or []
            if choices:
                return str(choices[0].get("message", {}).get("content") or "").strip()
            return "[Greška: prazan odgovor vizuelnog modela]"
    except Exception as e:
        return f"[Analiza slike nije uspjela: {type(e).__name__} {str(e)[:100]}]"
