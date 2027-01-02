# -*- coding: utf-8 -*-
"""TOOL_ARTIFACT_V1: offload large tool outputs to redacted, content-addressed files.

Stdlib only. Full (redacted) text is stored under
  <out>/tool_artifacts/<sha256(sid)[:16]>/<sha256(redacted)[:16]>.txt
with 0700 dirs / 0600 files, atomic write and bounded-file rotation. The model
sees a short marker:
  [artifact: <path> sha256:<16> bytes:<N> preview:<head>]

Env:
  GAMA_TOOL_ARTIFACTS        1/0 (default 0 = off, old output unchanged)
  GAMA_TOOL_ARTIFACT_MIN     min chars to offload (default 4000)
  GAMA_TOOL_ARTIFACT_MAX_BYTES per-file write cap (default 2 MB)
  GAMA_TOOL_ARTIFACT_MAX_FILES / _MAX_AGE_S / ..._MAX_TOTAL_BYTES rotation
"""
import hashlib
import json
import os
import re
import threading
import time

DEFAULT_MIN = 4000
DEFAULT_MAX_BYTES = 2 * 1024 * 1024
DEFAULT_MAX_FILES = 200
DEFAULT_MAX_AGE_S = 7 * 86400
DEFAULT_MAX_TOTAL_BYTES = 200 * 1024 * 1024
PREVIEW_LEN = 200

_LOCK = threading.Lock()
_FALLBACK_SECRET_RE = re.compile(
    r"(hf_[A-Za-z0-9]{20,}|pypi-[A-Za-z0-9_\-]{20,}|glpat-[A-Za-z0-9_\-]{16,}|"
    r"sk-[A-Za-z0-9_\-]{12,}|oc_sk_[A-Za-z0-9_\-]{8,}|ghp_[A-Za-z0-9]{20,}|"
    r"github_pat_[A-Za-z0-9_]{20,}|xox[baprs]-[A-Za-z0-9\-]{10,}|AKIA[0-9A-Z]{16})"
)

__all__ = ["offload", "maybe_offload", "visible", "marker", "enabled",
           "rotate_dir", "rotate_artifacts_dir", "is_enabled"]


def enabled(harness=None):
    try:
        v = str(os.environ.get("GAMA_TOOL_ARTIFACTS", "0")).strip().lower()
        return v not in ("", "0", "false", "off", "no")
    except Exception:
        return False


is_enabled = enabled


def _env_int(names, default):
    for name in names:
        try:
            raw = os.environ.get(name)
            if raw is None or str(raw).strip() == "":
                continue
            v = int(float(str(raw).strip()))
            if v > 0:
                return v
        except Exception:
            continue
    return default


def _env_float(names, default):
    for name in names:
        try:
            raw = os.environ.get(name)
            if raw is None or str(raw).strip() == "":
                continue
            v = float(str(raw).strip())
            if v > 0:
                return v
        except Exception:
            continue
    return default


def _min_chars():
    return _env_int(("GAMA_TOOL_ARTIFACT_MIN",), DEFAULT_MIN)


def _max_bytes():
    return _env_int(("GAMA_TOOL_ARTIFACT_MAX_BYTES",), DEFAULT_MAX_BYTES)


def _out_dir(harness=None):
    """Data root out/tool_artifacts; honors GAMA_OUT_DIR, harness DATA_DIR/_data_root."""
    try:
        gd = str(os.environ.get("GAMA_OUT_DIR") or "").strip()
        if gd:
            return os.path.join(os.path.expanduser(gd), "tool_artifacts")
    except Exception:
        pass
    root = ""
    if harness is not None:
        try:
            fn = getattr(harness, "_data_root", None)
            if callable(fn):
                r = fn()
                if r:
                    root = str(r)
        except Exception:
            root = ""
        if not root:
            try:
                r = getattr(harness, "DATA_DIR", None)
                if r:
                    root = str(r)
            except Exception:
                root = ""
    if not root:
        try:
            root = str(os.environ.get("GAMA_DATA_DIR") or "").strip()
        except Exception:
            root = ""
    if not root:
        try:
            root = os.getcwd()
        except Exception:
            root = "."
    return os.path.join(root, "out", "tool_artifacts")


def _resolve_sid(harness, sid):
    if sid is None or str(sid) == "":
        s = ""
        if harness is not None:
            try:
                fn = getattr(harness, "_cur_sid_now", None)
                if callable(fn):
                    s = str(fn() or "")
            except Exception:
                s = ""
        if not s:
            try:
                s = str(os.environ.get("GAMA_SID") or "").strip()
            except Exception:
                s = ""
        sid = s or "default"
    return str(sid)


def _redact(harness, text):
    s = text if isinstance(text, str) else str(text or "")
    fn = None
    if harness is not None:
        try:
            fn = getattr(harness, "_redact_secrets", None)
        except Exception:
            fn = None
    if callable(fn):
        try:
            r = fn(s)
            if isinstance(r, str):
                return r
        except Exception:
            pass
    try:
        import gama_redact as _red
        rfn = getattr(_red, "_redact_secrets", None)
        if callable(rfn):
            r = rfn(s)
            if isinstance(r, str):
                return r
    except Exception:
        pass
    try:
        return _FALLBACK_SECRET_RE.sub("[REDACTED]", s)
    except Exception:
        return s


def _preview(text, limit=PREVIEW_LEN):
    try:
        p = " ".join(str(text or "").split())
    except Exception:
        p = ""
    return p[:max(0, int(limit))]


def visible(rec_or_path, sha256=None, nbytes=None, preview=None, **kw):
    """Build the visible marker string. Accepts a record dict or explicit args."""
    if isinstance(rec_or_path, (tuple, list)) and len(rec_or_path) >= 3:
        parts = list(rec_or_path)
        rec_or_path = parts[0]
        if len(parts) > 1 and sha256 is None:
            sha256 = parts[1]
        if len(parts) > 2 and nbytes is None:
            nbytes = parts[2]
        if len(parts) > 3 and preview is None:
            preview = parts[3]
    if isinstance(rec_or_path, dict):
        rec = rec_or_path
        path = (rec.get("path") or rec.get("artifact_path")
                or rec.get("_artifact_path") or kw.get("path") or "")
        if sha256 is None:
            sha256 = rec.get("sha256") or rec.get("_sha256") or rec.get("sha256_short") or ""
        if nbytes is None:
            nbytes = rec.get("bytes") if rec.get("bytes") is not None else rec.get("_bytes")
        if preview is None:
            preview = rec.get("preview")
    else:
        path = rec_or_path
        if sha256 is None:
            sha256 = kw.get("sha") or ""
        if nbytes is None:
            nbytes = kw.get("bytes") or 0
        if preview is None:
            preview = kw.get("head") or ""
    path = str(path or "")
    sha_s = str(sha256 or "")[:16]
    try:
        nb = int(nbytes or 0)
    except Exception:
        nb = 0
    if preview is None and path:
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as f:
                preview = f.read(PREVIEW_LEN)
        except Exception:
            preview = ""
    return "[artifact: %s sha256:%s bytes:%d preview:%s]" % (
        path, sha_s, nb, _preview(preview))


marker = visible


def _atomic_write(path, data):
    parent = os.path.dirname(path)
    os.makedirs(parent, exist_ok=True)
    try:
        os.chmod(parent, 0o700)
    except Exception:
        pass
    if os.path.exists(path):
        try:
            os.chmod(path, 0o600)
        except Exception:
            pass
        return True
    tmp = "%s.%d.%d.tmp" % (path, os.getpid(), threading.get_ident())
    try:
        with open(tmp, "wb") as f:
            f.write(data)
        try:
            os.chmod(tmp, 0o600)
        except Exception:
            pass
        os.replace(tmp, path)
        try:
            os.chmod(path, 0o600)
        except Exception:
            pass
        return True
    except Exception:
        try:
            if os.path.exists(tmp):
                os.unlink(tmp)
        except Exception:
            pass
        return False


def _resolve_rotate_args(a, b=None):
    if b is not None:
        return b
    return a


def rotate_dir(a, b=None, harness=None):
    """Rotate *.txt in an artifact directory by age/max files/total bytes."""
    d = _resolve_rotate_args(a, b)
    try:
        d = str(d)
        if not d or not os.path.isdir(d):
            return
        max_files = _env_int(("GAMA_TOOL_ARTIFACT_MAX_FILES", "GAMA_TOOL_ARTIFACTS_MAX_FILES"),
                             DEFAULT_MAX_FILES)
        max_age = _env_float(("GAMA_TOOL_ARTIFACT_MAX_AGE_S", "GAMA_TOOL_ARTIFACTS_MAX_AGE_S"),
                             DEFAULT_MAX_AGE_S)
        max_bytes = _env_int((
            "GAMA_TOOL_ARTIFACT_MAX_TOTAL_BYTES",
            "GAMA_TOOL_ARTIFACT_TOTAL_BYTES",
            "GAMA_TOOL_ARTIFACT_DIR_MAX_BYTES",
            "GAMA_TOOL_ARTIFACTS_MAX_BYTES",
        ), DEFAULT_MAX_TOTAL_BYTES)
        now = time.time()
        ents = []
        for de in os.scandir(d):
            try:
                if not de.is_file() or not de.name.endswith(".txt"):
                    continue
                st = de.stat()
                ents.append((st.st_mtime, st.st_size, de.path))
            except Exception:
                continue
        ents.sort(key=lambda x: (x[0], x[2]))
        for item in list(ents):
            mt, sz, pth = item
            if max_age > 0 and (now - mt) > max_age:
                try:
                    os.unlink(pth)
                except Exception:
                    pass
                try:
                    ents.remove(item)
                except Exception:
                    pass
        while max_files > 0 and len(ents) > max_files:
            _mt, _sz, pth = ents.pop(0)
            try:
                os.unlink(pth)
            except Exception:
                pass
        total = sum(x[1] for x in ents)
        while max_bytes > 0 and total > max_bytes and ents:
            _mt, sz, pth = ents.pop(0)
            try:
                os.unlink(pth)
            except Exception:
                pass
            total -= sz
    except Exception:
        pass


rotate_artifacts_dir = rotate_dir


def _as_text(obj):
    if isinstance(obj, str):
        return obj
    if isinstance(obj, (bytes, bytearray)):
        try:
            return bytes(obj).decode("utf-8", "replace")
        except Exception:
            return str(obj)
    if isinstance(obj, (dict, list, tuple)):
        try:
            return json.dumps(obj, ensure_ascii=False, default=str)
        except Exception:
            return str(obj)
    return str(obj)


def offload(harness_or_text, text=None, sid=None, min_chars=None, force=False, **kw):
    """Offload large text to artifact storage.

    Flexible call styles:
      offload(text) / offload(text, sid="...") / offload(harness, text, sid="...")
    Returns original text when disabled/below threshold or write fails; otherwise a
    dict with marker, path, _artifact_path, sha256, _sha256, bytes.
    """
    if text is None:
        harness = kw.pop("harness", None)
        raw = harness_or_text
    else:
        harness = harness_or_text
        raw = text
    if not force and not enabled(harness):
        return raw
    original = _as_text(raw)
    thr = _min_chars() if min_chars is None else min_chars
    try:
        thr = int(thr)
    except Exception:
        thr = DEFAULT_MIN
    if not force and len(original) <= thr:
        return raw
    try:
        redacted = _redact(harness, original)
        original_bytes = len(redacted.encode("utf-8", "replace"))
        content_bytes = redacted.encode("utf-8", "replace")
        max_b = _max_bytes()
        truncated_saved = False
        if len(content_bytes) > max_b:
            omitted = len(content_bytes) - max_b
            tail = ("\n[... truncated at %d bytes; %d bytes not saved ...]" % (max_b, omitted)).encode("utf-8")
            if len(tail) >= max_b:
                content_bytes = content_bytes[:max_b]
            else:
                content_bytes = content_bytes[:max_b - len(tail)] + tail
            truncated_saved = True
        # Hash and advertised size MUST describe the exact stored artifact bytes.
        full_sha = hashlib.sha256(content_bytes).hexdigest()
        sha_short = full_sha[:16]
        nbytes = len(content_bytes)
        sid_str = _resolve_sid(harness, sid)
        sid_hash = hashlib.sha256(sid_str.encode("utf-8", "replace")).hexdigest()[:16]
        base_dir = _out_dir(harness)
        sdir = os.path.join(base_dir, sid_hash)
        path = os.path.join(sdir, "%s.txt" % sha_short)
        ok = False
        with _LOCK:
            ok = _atomic_write(path, content_bytes)
            if ok:
                rotate_dir(sdir)
        if not ok:
            return raw
        prev = _preview(content_bytes.decode("utf-8", "replace"))
        rec = {
            "ok": True,
            "offloaded": True,
            "path": path,
            "artifact_path": path,
            "_artifact_path": path,
            "sha256": sha_short,
            "_sha256": sha_short,
            "sha256_full": full_sha,
            "bytes": nbytes,
            "_bytes": nbytes,
            "original_bytes": original_bytes,
            "truncated_saved": truncated_saved,
            "preview": prev,
            "sid": sid_str,
        }
        rec["marker"] = visible(rec)
        rec["visible"] = rec["marker"]
        return rec
    except Exception:
        return raw


maybe_offload = offload
