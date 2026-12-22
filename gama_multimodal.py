"""MULTIMODAL_INLINE_V1 (2026-12-04): slika ide INLINE u agent turn (kao opencode).

Prije: `/chat` je slike rjesavao samo kroz VLM helpere (opis -> tekst). Ovaj modul:
1) validira `images: [...]` iz /chat body (root preko `_fs_ok`, tip png/jpg/webp, <=8 MB, max 4)
2) za model KOJI VIDI sliku -> OpenAI `image_url` blok u ZADNJOJ user poruci koju model vidi
3) za model BEZ vision podrske -> NE salje sliku modelu, nego pozove vision/ocr alat i
   ubaci tekstualni opis u prompt (log: MULTIMODAL_FALLBACK_V1)

Modul sam ne importuje gama_harness (bez ciklusa); sve zavisno se injektuje iz harnessa.
"""
import base64
import hashlib
import os
import re

MAX_IMAGES = int(os.environ.get("GAMA_MM_MAX_IMAGES", "4"))
MAX_BYTES = int(os.environ.get("GAMA_MM_MAX_BYTES", str(8 * 1024 * 1024)))
MAX_INLINE_PX = int(os.environ.get("GAMA_MM_INLINE_MAX_BYTES", str(1500 * 1024)))  # inline cap poslije resize
MAX_TOTAL_B64 = int(os.environ.get("GAMA_MM_INLINE_TOTAL_BYTES", str(6 * 1024 * 1024)))

# Tip je odredjen SADRZAJEM (magic bytes), ne ekstenzijom (ekstenzija se moze lagati).
_MAGIC = (
    (b"\x89PNG\r\n\x1a\n", "image/png"),
    (b"\xff\xd8\xff", "image/jpeg"),
    (b"RIFF", "image/webp"),      # RIFF....WEBP -> dodatna provjera nize
)
_EXT_MIME = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp"}

# Modeli koji prihvataju `image_url` blokove (OpenAI-vision API). Best-effort lista;
# sve sto nije na listi -> fallback na vision/ocr alat (sigurno ponasanje).
_VISION_RE = re.compile(
    r"(?i)(qwen[-_.]?v[l0-9]|qwen[23](?:\.\d+)?-vl|gemini|gpt-4o|gpt-4\.1|gpt-5|o3|o4|claude-3|claude-(4|sonnet|opus|haiku)"
    r"|llava|pixtral|internvl|glm-4(?:\.\d+)?v|minicpm|llama-?3\.2-vision|llama-?4|step-1v|molmo|phi-3-vision"
    r"|phi-4-multimodal|mistral.*(vision|pixtral)|grok.*vision|deepseek-vl|gama-vl|lumi-vl)")


def _noop(msg, level="info"):
    pass


def _to_bytes(data):
    """'data:image/...;base64,...' -> bytes; ostalo None (data URL ide normalizovano)."""
    try:
        s = str(data or "").strip()
        if not s.startswith("data:"):
            return None
        _, _b64 = s.split(",", 1)
        return base64.b64decode(_b64, validate=False)
    except Exception:
        return None


def _sniff_mime(raw):
    if not raw:
        return ""
    for magic, mime in _MAGIC:
        if raw.startswith(magic):
            if mime == "image/webp" and raw[8:12] != b"WEBP":
                return ""
            return mime
    return ""


def _sha16(raw):
    return hashlib.sha256(raw or b"").hexdigest()[:16]


def _persist_data_url(raw, mime):
    """DATA_URL_PERSIST_V1: data-url -> temp fajl (isti sha = isti fajl) za vision/ocr alat."""
    try:
        import tempfile
        ext = {"image/png": ".png", "image/jpeg": ".jpg", "image/webp": ".webp"}.get(mime or "", ".png")
        p = os.path.join(tempfile.gettempdir(), "gama_mm_img_%s%s" % (_sha16(raw), ext))
        if not os.path.isfile(p):
            with open(p, "wb") as f:
                f.write(raw)
        return p
    except Exception:
        return ""


def normalize_images(images, fs_ok=None, upload_dirs=None, max_images=None, max_bytes=None,
                     side_effects=None):
    """MULTIMODAL_VALIDATE_V1: vrati ({items:[...], errors:[...]}, http_code).

    items: {src, path, mime, sha, bytes, inline:bool}
      - path  = realpath (za fallback vision/ocr alat)
      - inline= True ako smije ici kao image_url (path pod dozvoljenim rootom)
    http_code: 200 ok, 400 previse slika / prazno, 403 putanja nedozvoljena,
               413 prevelika, 415 nepodrzan tip
    """
    _maxn = int(max_images or MAX_IMAGES)
    _maxb = int(max_bytes or MAX_BYTES)
    if images is None:
        return {"items": [], "errors": []}, 200
    if not isinstance(images, (list, tuple)):
        return {"items": [], "errors": ["images mora biti lista"]}, 400
    if len(images) > _maxn:
        return {"items": [], "errors": ["previse slika: %d (max %d)" % (len(images), _maxn)]}, 400
    items, errors = [], []
    _code = 200
    _rank = {200: 0, 400: 1, 415: 2, 403: 3, 413: 4}
    for _i, spec in enumerate(images):
        try:
            raw, path, inline = None, "", False
            if isinstance(spec, dict):  # OpenAI stil: {"url": "..."} / {"path": "..."}
                spec = spec.get("url") or spec.get("path") or spec.get("data") or ""
            s = str(spec or "").strip()
            if s.startswith("data:"):
                raw = _to_bytes(s)
                if raw is None:
                    errors.append("#%d: neispravan data-url" % _i)
                    _code = max(_code, 415, key=lambda c: _rank[c])
                    continue
                inline = True
            elif s:
                p = os.path.realpath(os.path.expanduser(s))
                if fs_ok is not None:
                    ok = fs_ok(p)
                else:  # bez fs_ok: samo upload direktoriji
                    ok = bool(any(p == os.path.realpath(d) or p.startswith(os.path.realpath(d).rstrip("/") + os.sep)
                                  for d in (upload_dirs or [])))
                if not ok:
                    errors.append("#%d: putanja nije dozvoljena" % _i)
                    _code = max(_code, 403, key=lambda c: _rank[c])
                    continue
                if not os.path.isfile(p):
                    errors.append("#%d: fajl ne postoji" % _i)
                    _code = max(_code, 403, key=lambda c: _rank[c])
                    continue
                _sz0 = os.path.getsize(p)
                if _sz0 > _maxb:
                    errors.append("#%d: prevelika slika %d B (max %d)" % (_i, _sz0, _maxb))
                    _code = max(_code, 413, key=lambda c: _rank[c])
                    continue
                with open(p, "rb") as _f:
                    raw = _f.read(_maxb + 1)
                if len(raw) > _maxb:
                    errors.append("#%d: prevelika slika (max %d B)" % (_i, _maxb))
                    _code = max(_code, 413, key=lambda c: _rank[c])
                    continue
                path = p
            else:
                errors.append("#%d: prazan unos" % _i)
                _code = max(_code, 400, key=lambda c: _rank[c])
                continue
            mime = _sniff_mime(raw)
            if not mime:
                # MAGIC vs ekstenzija: ekstenzija moze da kaze .png a sadrzaj nije slika
                errors.append("#%d: nepodrzan tip (samo png/jpg/webp)" % _i)
                _code = max(_code, 415, key=lambda c: _rank[c])
                continue
            if not inline and path:  # ekstenzija je u suprotnosti sa sadrzajem -> odbij
                _em = _EXT_MIME.get(os.path.splitext(path)[1].lower(), "")
                if _em and _em != mime:
                    errors.append("#%d: sadrzaj (%s) ne odgovara ekstenziji (%s)" % (_i, mime, _em))
                    _code = max(_code, 415, key=lambda c: _rank[c])
                    continue
            items.append({"src": ("data-url" if inline else s[:300]),
                          "path": (path or _persist_data_url(raw, mime) if inline else path),
                          "mime": mime, "sha": _sha16(raw), "bytes": len(raw),
                          "inline": inline,
                          # INLINE_ELIGIBLE_V1: slika se smije poslati modelu kao image_url
                          # (data-url uvijek; fajl samo ako je pod dozvoljenim rootom)
                          "usable": bool(inline or (path and (ok is True or ok))),})
        except Exception as e:
            errors.append("#%d: %s" % (_i, str(e)[:120]))
            _code = max(_code, 415, key=lambda c: _rank[c])
    if side_effects is not None:
        try:  # MULTIMODAL_LEDGER_V1: sid + sha + tip + velicina (BEZ sadrzaja/base64)
            side_effects.extend([{"sha": it["sha"], "mime": it["mime"], "bytes": it["bytes"],
                                  "inline": it["inline"]} for it in items])
        except Exception:
            pass
    return {"items": items, "errors": errors}, _code


def model_supports_vision(model):
    """MODEL_VISION_CAP_V1: True samo za poznate vision modele (default: ne salji sliku)."""
    m = str(model or "")
    if not m:
        return False
    # 'provider/model' -> provjeri oba dijela
    _short = m.split("/", 1)[1] if "/" in m else m
    return bool(_VISION_RE.search(_short))


def _is_vision_model(model):
    try:
        return model_supports_vision(model)
    except Exception:
        return False


def _image_part_from_path(path, shrink_b64=None):
    with open(path, "rb") as f:
        raw = f.read()
    b64 = base64.b64encode(raw).decode("ascii")
    if len(raw) > MAX_INLINE_PX and shrink_b64 is not None:
        try:  # VISION_RESIZE_V1 (postojeci _shrink_b64) -> manji inline payload
            b64 = shrink_b64(b64)
            _raw2 = base64.b64decode(b64)
            mime = _sniff_mime(_raw2) or "image/jpeg"
            if mime == "image/png" and not b64.startswith("iVBOR"):
                mime = "image/jpeg"
        except Exception:
            mime = _sniff_mime(raw) or "image/jpeg"
    else:
        mime = _sniff_mime(raw) or "image/jpeg"
    return {"type": "image_url", "image_url": {"url": "data:%s;base64,%s" % (mime, b64)}}


def attach_to_messages(messages, items, shrink_b64=None):
    """MULTIMODAL_ATTACH_V1: dodaj image_url blokove u ZADNJU user poruku.

    Vraca (messages, attached_count, total_b64_bytes). Ako ukupno prelazi MAX_TOTAL_B64,
    skracuje listu (oprez) i vraća koliko je stavljeno.
    """
    if not items:
        return messages, 0, 0
    parts, total = [], 0
    for it in items:
        try:
            _ok = it.get("usable")
            if _ok is None:  # stari zapisi: inline flag je nekad znacenje "smije"
                _ok = bool(it.get("inline") and it.get("path"))
            if not _ok:
                continue
            if not (it.get("path") and os.path.isfile(str(it["path"]))):
                continue  # image_url mora biti data-URL iz fajla (krece se u b64)
            part = _image_part_from_path(it["path"], shrink_b64)
            _n = len(part["image_url"]["url"])
            if total + _n > MAX_TOTAL_B64 and parts:
                break
            parts.append(part)
            total += _n
        except Exception:
            continue
    if not parts:
        return messages, 0, 0
    # nadji zadnju user poruku
    idx = None
    for i in range(len(messages) - 1, -1, -1):
        m = messages[i]
        if isinstance(m, dict) and str(m.get("role")) == "user":
            idx = i
            break
    if idx is None:
        messages = list(messages) + [{"role": "user", "content": [{"type": "text", "text": ""}]}]
        idx = len(messages) - 1
    m = dict(messages[idx])
    c = m.get("content")
    if isinstance(c, list):
        newc = list(parts) + list(c)
    else:
        newc = list(parts) + [{"type": "text", "text": str(c or "")}]
    m["content"] = newc
    out = list(messages)
    out[idx] = m
    return out, len(parts), total


def fallback_describe(items, describe, ocr=None, prompt=""):
    """MULTIMODAL_FALLBACK_V1: model ne vidi sliku -> vision/ocr alat -> tekstualni opis.

    describe(path, prompt) -> (text, via)
    ocr(path) -> str
    Vraca (block_text, via_list). Bez opisa vraca "" (pozivalac odlučuje).
    """
    out, vias = [], []
    for it in items:
        p = it.get("path")
        if not p:
            continue
        txt, via = "", ""
        try:
            if describe is not None:
                txt, via = describe(p, prompt or "Opiši detaljno šta vidiš na slici.")
        except Exception as e:
            via = "err:%s" % str(e)[:60]
        if (not txt or len(str(txt).strip()) < 3) and ocr is not None:
            try:
                txt = ocr(p)
                via = (via or "") + "+ocr"
            except Exception:
                txt = ""
        if txt:
            out.append(str(txt).strip())
            vias.append(via or "desc")
    return "\n".join(out), vias


def build_fallback_block(descriptions):
    if not descriptions:
        return ""
    return ("\n\n[SLIKA (tekstualni opis; model ne vidi sliku direktno):\n%s]\n"
            "[Uputa: gornji opis je stvarni sadržaj priložene slike. Odgovori na osnovu njega i "
            "NIKAD ne reci da slika nije stigla; ne pozivaj alate za opis slike.]" % str(descriptions)[:6000])
