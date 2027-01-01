# -*- coding: utf-8 -*-
"""Extracted _chat_prepare_attachments (ATTACH_CHAT_V2); harness globals resolved at call time."""


def prepare_attachments(harness, body, sid, text, header_model=""):
    """ATTACH_CHAT_V2 shared helper (2026-12-29): prepare files[]/images[] for /chat and /chat_stream.

    Returns (text, att_meta, inline_items, media_n, err) where err is None or (http_code, payload).
    Callers own _mm_images_set/_mm_images_clear and _MEDIA_REQ_V propagation into worker threads.
    """
    CONFIG = harness.CONFIG
    _describe_image_file = harness._describe_image_file
    _media_attach_block = harness._media_attach_block
    _media_resolve = harness._media_resolve
    _mm_extract_images = harness._mm_extract_images
    _mm_images_clear = harness._mm_images_clear
    _mm_images_set = harness._mm_images_set
    _mm_vision_fallback_from_body = harness._mm_vision_fallback_from_body
    _mm_vision_ok = harness._mm_vision_ok
    _model_canonical = harness._model_canonical
    _truncate = harness._truncate
    log = harness.log
    os = harness.os
    try:
        _mm_images_clear()  # no stale multimodal TLS from an earlier keep-alive request
    except Exception:
        pass
    _att_meta = []
    _att_unresolved = []
    _mm_items = []
    try:
        if "images" in (body or {}):
            _mmv, _mmc = _mm_extract_images(body)
            if _mmc != 200:
                log("MULTIMODAL_VALIDATE_V1: %d -> odbijeno %s" % (
                    _mmc, "; ".join(_mmv.get("errors") or [])[:200]), "warn")
                return text, _att_meta, [], 0, (_mmc, {
                    "ok": False, "multimodal": True,
                    "errors": _mmv.get("errors") or [],
                    "limits": {"max_images": int(os.environ.get("GAMA_MM_MAX_IMAGES", "4")),
                               "max_bytes": int(os.environ.get("GAMA_MM_MAX_BYTES", str(8 * 1024 * 1024)))}})
            _mm_items = _mmv.get("items") or []
            try:
                _mm_images_set(_mm_items)
            except Exception:
                pass
    except Exception as _mme:
        log("MULTIMODAL_VALIDATE_V1 skip: %s" % str(_mme)[:120], "warn")
    _mm_eff_model = ""
    try:
        _mm_req0 = str(header_model or (body or {}).get("model") or "").strip()
        if _mm_req0.lower() == "auto":
            _mm_req0 = ""
        _mm_eff_model = str(_mm_req0 or os.environ.get("HARNESS_MODEL", "") or _model_canonical() or CONFIG.get("model") or "")
    except Exception:
        _mm_eff_model = ""
    _mm_vision = False
    try:
        _mm_vision = bool(_mm_items) and _mm_vision_ok(_mm_eff_model)
    except Exception:
        _mm_vision = False
    _mm_described_paths = set()
    if _mm_items and not _mm_vision:
        try:
            text, _mmvias = _mm_vision_fallback_from_body(_mm_items, "Opiši detaljno šta vidiš na slici.", text)
            _mm_failed_paths = []
            for _it in _mm_items:
                try:
                    _ip = str(_it.get("path") or "")
                    if _ip:
                        _mm_described_paths.add(os.path.realpath(_ip))
                        if not _mmvias:
                            _mm_failed_paths.append(_ip)
                except Exception:
                    pass
            _mm_images_clear()
            if not _mmvias and _mm_failed_paths:
                text = (str(text or "") + "\n\n[SLIKE]\n" + "\n".join(
                    "- Slika %s nije mogla biti automatski opisana (vizuelni servis trenutno nije dostupan); "
                    "putanja: %s" % (os.path.basename(_x), _x) for _x in _mm_failed_paths)).strip()
            log("MULTIMODAL_FALLBACK_V1: model=%s bez vision -> opis u prompt (via=%s)" % (
                _mm_eff_model[:60], ",".join(_mmvias)[:80]))
        except Exception as _mmfe:
            log("MULTIMODAL_FALLBACK_V1 greska: %s" % str(_mmfe)[:140], "warn")
    elif _mm_items and _mm_vision:
        log("MULTIMODAL_INLINE_V1: model=%s vision items=%d" % (_mm_eff_model[:60], len(_mm_items)))
    _attached_files = body.get("files") or []
    if not isinstance(_attached_files, list):
        _attached_files = []
    if _attached_files:
        try:
            import mimetypes
            _doc_files = []
            for _afn in _attached_files:
                _raw = str(_afn)
                _afp = _media_resolve(sid, _raw)
                if not _afp:
                    _base0 = os.path.basename(_raw)
                    log("MEDIA_RESOLVE_V1: fajl nije nadjen za sid=%s: %s" % (str(sid)[:24], _base0), "warn")
                    _att_unresolved.append(_base0)
                    continue
                _afn = os.path.basename(_afp)
                _areal = os.path.realpath(_afp)
                _ext = os.path.splitext(_afn)[1].lower()
                _mime = mimetypes.guess_type(_afp)[0] or ""
                _is_aud = _mime.startswith("audio/") or _ext in (".mp3", ".wav", ".m4a", ".ogg", ".flac")
                _is_img = _mime.startswith("image/") or _ext in (".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp")
                _att_meta.append({"filename": _afn, "path": _afp, "is_image": bool(_is_img),
                                  "is_audio": bool(_is_aud), "mime": _mime})
                if _is_aud:
                    try:
                        import gama_multimedia as _GM
                        _txt_aud = _GM.transcribe(_afp)
                        if _txt_aud and not _txt_aud.startswith("["):
                            text = (text + "\n\n[Glasovna poruka: \"%s\"]" % _txt_aud).strip()
                            log("MULTIMEDIA_CHAT_V1: transcribed %s -> %s" % (_afn, _truncate(_txt_aud, 80)))
                    except Exception as _aude:
                        log("MULTIMEDIA_CHAT_V1 audio greska: %s" % str(_aude)[:120], "warn")
                elif _is_img:
                    if _areal in _mm_described_paths or _mm_vision:
                        continue  # already handled by images[] path (described block or inline)
                    try:
                        _txt_img, _vim = _describe_image_file(_afp, (text or "Opiši detaljno šta vidiš na slici.")[:300])
                        if not _txt_img:
                            import gama_multimedia as _GM2
                            _txt_img = _GM2.analyze_image(_afp, text)
                            _vim = "local-vl"
                        if _txt_img and not _txt_img.startswith("["):
                            text = (text + "\n\n[Sadržaj slike: \"%s\"]" % _txt_img).strip()
                            text += ("\n\n[SLIKA: gornji opis je stvarni sadrzaj slike koji je procitao "
                                     "vizuelni model. Odgovori na osnovu njega i NIKAD ne reci da slika "
                                     "nije stigla.]")
                            log("MULTIMEDIA_CHAT_V1: analyzed %s via %s -> %s" % (_afn, _vim, _truncate(_txt_img, 80)))
                        else:
                            text = (text + "\n\n[Slika %s: vizuelni opis nije uspio; putanja je %s.]" % (_afn, _afp)).strip()
                    except Exception as _imgde:
                        log("MULTIMEDIA_CHAT_V1 image greska: %s" % str(_imgde)[:120], "warn")
                else:
                    _doc_files.append(_afn)
            if _doc_files:
                try:
                    text = _media_attach_block(text, sid, _doc_files)
                except Exception as _mdae:
                    log("MEDIA_ATTACH_V2 greska: %s" % str(_mdae)[:120], "warn")
        except Exception as _mme:
            log("MULTIMEDIA_CHAT_V1 greska: %s" % str(_mme)[:140], "warn")
    if _mm_items:
        try:
            _known = {os.path.realpath(str(m.get("path") or "")) for m in _att_meta}
            for _it in _mm_items:
                _ip = str(_it.get("path") or "")
                if not _ip:
                    continue
                _irp = os.path.realpath(_ip)
                if _irp in _known:
                    continue
                _att_meta.append({"filename": os.path.basename(_ip), "path": _ip,
                                  "is_image": True, "is_audio": False, "mime": str(_it.get("mime") or "")})
        except Exception:
            pass
    if _att_unresolved:
        text = (str(text or "") + "\n\n[PRILOZI]\n" + "\n".join(
            "- Prilog %s nije nadjen (upload nije zavrsen)." % _x for _x in _att_unresolved)).strip()
    if not str(text or "").strip() and _att_meta:
        text = ("Opiši priloženu sliku." if any(m.get("is_image") for m in _att_meta)
                else "Pročitaj i analiziraj priloženi fajl.")
    _inline_items = list(_mm_items) if (_mm_items and _mm_vision) else []
    _media_n = len(_attached_files) + len(_mm_items)
    return text, _att_meta, _inline_items, _media_n, None
