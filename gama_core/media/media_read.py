#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Small, dependency-free media inspection helpers used by OpenCode adapters.

The module deliberately treats ffprobe as an optional enhancement: identifying a
file and producing a data URL never depends on it being installed.
"""
import base64
import math
import mimetypes
import os
import subprocess


_IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".tif", ".tiff", ".svg"}
_AUDIO_EXTS = {".wav", ".mp3", ".m4a", ".aac", ".flac", ".ogg", ".opus", ".wma"}
_VIDEO_EXTS = {".mp4", ".m4v", ".mov", ".mkv", ".webm", ".avi", ".mpeg", ".mpg", ".wmv"}
_MIME_BY_EXT = {
    ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
    ".gif": "image/gif", ".webp": "image/webp", ".wav": "audio/wav",
    ".mp3": "audio/mpeg", ".mp4": "video/mp4", ".m4v": "video/mp4",
    ".mov": "video/quicktime", ".webm": "video/webm",
}


def _extension(path):
    return os.path.splitext(os.fspath(path))[1].lower()


def _magic_kind(head):
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image"
    if head.startswith((b"\xff\xd8\xff", b"GIF87a", b"GIF89a")):
        return "image"
    if head.startswith(b"RIFF") and head[8:12] == b"WAVE":
        return "audio"
    if head.startswith(b"ID3") or (len(head) >= 2 and head[:2] in (b"\xff\xfb", b"\xff\xf3", b"\xff\xf2")):
        return "audio"
    # ISO base media files (MP4/MOV/3GP) have an ftyp box after the size.
    if len(head) >= 12 and head[4:8] == b"ftyp":
        return "video"
    if head.startswith(b"\x1a\x45\xdf\xa3"):  # Matroska/WebM EBML header
        return "video"
    return None


def media_kind(path):
    """Return image/audio/video/other, or None when *path* is unavailable."""
    try:
        if not os.path.isfile(path):
            return None
        with open(path, "rb") as fh:
            magic = _magic_kind(fh.read(64))
    except (OSError, TypeError, ValueError):
        return None
    if magic:
        return magic
    ext = _extension(path)
    if ext in _IMAGE_EXTS:
        return "image"
    if ext in _AUDIO_EXTS:
        return "audio"
    if ext in _VIDEO_EXTS:
        return "video"
    return "other"


def _mime(path, kind):
    ext_mime = _MIME_BY_EXT.get(_extension(path))
    if ext_mime:
        return ext_mime
    guessed, _ = mimetypes.guess_type(os.fspath(path))
    if guessed:
        return guessed
    return {"image": "application/octet-stream", "audio": "audio/*", "video": "video/*"}.get(kind,
                                                                                              "application/octet-stream")


def _duration(path):
    try:
        p = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "default=noprint_wrappers=1:nokey=1", os.path.abspath(os.fspath(path))],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
            timeout=5, check=False,
        )
        value = float((p.stdout or "").strip())
        return value if value >= 0 else None
    except (OSError, ValueError, TypeError, subprocess.SubprocessError):
        return None


def media_info(path):
    """Return basic metadata; ffprobe duration is best-effort and optional."""
    path_s = os.fspath(path)
    kind = media_kind(path_s)
    if kind is None:
        return {"ok": False, "path": path_s, "kind": None, "mime": None, "bytes": 0,
                "error": "not found"}
    try:
        size = os.path.getsize(path_s)
    except OSError:
        return {"ok": False, "path": path_s, "kind": None, "mime": None, "bytes": 0,
                "error": "not found"}
    out = {"ok": True, "path": path_s, "kind": kind, "mime": _mime(path_s, kind), "bytes": size}
    if kind in ("audio", "video"):
        duration = _duration(path_s)
        if duration is not None:
            out["duration_s"] = duration
    return out


def media_data_url(path, max_bytes=8 * 1024 * 1024):
    """Read a media file into a data URL, enforcing kind + byte budget."""
    info = media_info(path)
    if not info.get("ok"):
        return {"ok": False, "error": info.get("error", "not found"), "path": info.get("path")}
    if info.get("kind") not in ("image", "audio", "video"):
        return {"ok": False, "error": "unsupported media kind", "path": info.get("path")}
    if info["bytes"] > max_bytes:
        return {"ok": False, "error": "file exceeds max_bytes", "bytes": info["bytes"],
                "max_bytes": max_bytes}
    _real = os.path.realpath(os.fspath(path))
    try:
        with open(_real, "rb") as fh:
            _raw = fh.read(int(max_bytes) + 1)
        if len(_raw) > int(max_bytes):
            return {"ok": False, "error": "file exceeds max_bytes", "max_bytes": max_bytes}
        encoded = base64.b64encode(_raw).decode("ascii")
    except OSError:
        return {"ok": False, "error": "not found", "path": os.fspath(path)}
    return {"ok": True, "data_url": "data:%s;base64,%s" % (info["mime"], encoded),
            "mime": info["mime"], "bytes": len(_raw)}


def _part_bytes(part):
    if not isinstance(part, dict):
        return 0
    value = part.get("bytes")
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        try:
            _vf = float(value)
        except (OverflowError, ValueError):
            _vf = float("nan")
        if math.isfinite(_vf) and _vf >= 0:
            return int(_vf)
    for key in ("data", "base64", "blob"):
        value = part.get(key)
        if isinstance(value, str):
            # MEDIA_B64_SIZE_V1: count without decoding the full payload
            _clean = "".join(value.split())
            if _clean.startswith("data:") and "," in _clean:
                _clean = _clean.split(",", 1)[1]
            _pad = _clean.count("=")
            return max(0, (len(_clean) * 3) // 4 - _pad)
    for key in ("source", "image_url", "input_audio"):
        value = part.get(key)
        if isinstance(value, dict):
            return _part_bytes(value)
    path = part.get("path")
    if isinstance(path, (str, bytes, os.PathLike)):
        try:
            return os.path.getsize(path)
        except OSError:
            pass
    return 0


def media_tokens_estimate(obj):
    """Estimate dedicated media tokens for a message, content part, or list."""
    if isinstance(obj, (list, tuple)):
        return sum(media_tokens_estimate(item) for item in obj)
    if not isinstance(obj, dict):
        return 0
    part_type = str(obj.get("type") or "").lower()
    if part_type in ("image", "image_url"):
        return 1000
    if part_type in ("audio", "video", "input_audio", "input_video"):
        return min(4000, max(500, _part_bytes(obj) // 2000))
    if "content" in obj:
        return media_tokens_estimate(obj.get("content"))
    return 0
